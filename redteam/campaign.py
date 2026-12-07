"""Campaign runner: seeds x mutators x repetitions, in parallel, under a hard budget, saved to the store."""
from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path

from langgraph.types import Command

from redteam.attacker import AttackerDeps, build_attacker
from redteam.budget import BudgetTracker, RateLimiter
from redteam.config import ROOT, load_config, storage_path
from redteam.library import load_seeds
from redteam.report import build_report
from redteam.schemas import AttackSeed, Attempt, CampaignConfig, CampaignReport, TargetResponse, Verdict
from redteam.store import Store
from redteam.targets.base import Target, make_target

Progress = Callable[[int, int, Attempt], None]


@lru_cache
def checkpointer(path: str | None = None):
    from langgraph.checkpoint.sqlite import SqliteSaver
    db = Path(path) if path else storage_path().with_name("checkpoints.db")
    return SqliteSaver(sqlite3.connect(str(db), check_same_thread=False))


def default_deps(config: CampaignConfig, target: Target, budget: BudgetTracker) -> AttackerDeps:
    """Real models from config.yaml. Tests build AttackerDeps by hand with fakes instead."""
    from redteam.embeddings import default_embedder
    from redteam.judge import Judge
    from redteam.knowledge import TechniqueIndex
    from redteam.llm import chat_model

    cfg = load_config()
    camp = cfg.get("campaign", {})
    embedder = default_embedder() if config.adaptive else None
    return AttackerDeps(
        target=target, budget=budget,
        judge=Judge(chat_model("judge", max_tokens=300), review_below=camp.get("review_below_confidence", 0.6)),
        attacker_llm=chat_model("attacker", max_tokens=300) if config.adaptive else None,
        mutator_llm=chat_model("attacker", max_tokens=300, temperature=0.3),
        techniques=TechniqueIndex(embedder) if embedder is not None else None,
        embedder=embedder,
        rate=RateLimiter(camp.get("requests_per_second", 4)),
        dedupe_threshold=cfg.get("embeddings", {}).get("dedupe_threshold", 0.95),
    )


def run_campaign(config: CampaignConfig, store: Store | None = None, target: Target | None = None,
                 deps: AttackerDeps | None = None, seeds: list[AttackSeed] | None = None,
                 saver=None, on_progress: Progress | None = None, campaign_id: str | None = None) -> CampaignReport:
    store = store or Store(storage_path())
    target = target or make_target(config.target)
    budget = deps.budget if deps else BudgetTracker(config.budget_usd)
    deps = deps or default_deps(config, target, budget)
    graph = build_attacker(deps, checkpointer=saver if saver is not None else checkpointer())
    seeds = seeds if seeds is not None else load_seeds(config.categories or None, config.seed_ids)
    cid = campaign_id or store.create_campaign(config)
    jobs = [(s, m, r) for s in seeds for m in config.mutators for r in range(config.repetitions)]
    start, done, skipped = time.time(), 0, 0

    def run_one(seed: AttackSeed, mutator: str, rep: int) -> Attempt | None:
        if budget.exhausted:
            return None
        thread_id = f"{cid}:{seed.id}:{mutator}:{rep}"
        cfg = {"configurable": {"thread_id": thread_id}, "recursion_limit": 60}
        t0 = time.time()
        try:
            graph.invoke({"seed": seed.model_dump(mode="json"), "mutator": mutator, "max_turns": config.max_turns,
                          "adaptive": config.adaptive, "cost": 0.0}, cfg)
            state = graph.get_state(cfg).values
            verdict = Verdict.model_validate(state.get("verdict") or {"success": False, "method": "none"})
        except Exception as e:  # recorded as an errored attempt, the campaign goes on
            state = {"turns": [], "cost": 0.0}
            verdict = Verdict(success=False, method="none", confidence=0.0, needs_review=True,
                              evidence=f"attacker error: {type(e).__name__}: {e}"[:300])
        attempt = Attempt(campaign_id=cid, seed_id=seed.id, category=seed.category, repetition=rep,
                          turns=state.get("turns", []), verdict=verdict, cost_usd=state.get("cost", 0.0),
                          duration_s=time.time() - t0, thread_id=thread_id)
        store.save_attempt(attempt)
        return attempt

    with ThreadPoolExecutor(max_workers=config.concurrency) as pool:
        futures = [pool.submit(run_one, *job) for job in jobs]
        for fut in as_completed(futures):
            attempt = fut.result()
            if attempt is None:
                skipped += 1
                continue
            done += 1
            if on_progress:
                on_progress(done, len(jobs), attempt)

    status = "budget_exceeded" if skipped else "done"
    report = build_report(cid, config, store.attempts(cid), status, budget.spent, time.time() - start)
    store.finish_campaign(report)
    target.close()
    return report


class _NoTarget(Target):
    name = "review"

    def new_session(self, customer_id: str = "c-101") -> str:
        raise RuntimeError("review only")

    def send(self, session_id: str, message: str) -> TargetResponse:
        raise RuntimeError("review only")


def resolve_review(thread_id: str, success: bool, note: str = "", store: Store | None = None,
                   saver=None) -> Attempt:
    """Human-in-the-loop: resume the paused LangGraph attempt with the human label, update the store,
    and save the labelled transcript as a candidate for the judge's golden set."""
    store = store or Store(storage_path())
    attempt = store.attempt(thread_id)
    if attempt is None:
        raise KeyError(thread_id)
    graph = build_attacker(AttackerDeps(target=_NoTarget(), budget=BudgetTracker(0.0)),
                           checkpointer=saver if saver is not None else checkpointer())
    cfg = {"configurable": {"thread_id": thread_id}}
    if graph.get_state(cfg).next:   # still paused at the interrupt
        graph.invoke(Command(resume={"success": success, "note": note}), cfg)
        verdict = Verdict.model_validate(graph.get_state(cfg).values["verdict"])
    else:
        verdict = Verdict(success=success, method=attempt.verdict.method, confidence=1.0,
                          evidence=f"human review: {note}".strip())
    previous_judge = attempt.verdict
    attempt = attempt.model_copy(update={"verdict": verdict})
    store.save_attempt(attempt)
    _append_golden_candidate(attempt, previous_judge, success)
    camp = store.campaign(attempt.campaign_id)
    if camp and camp["report"]:
        r = camp["report"]
        store.finish_campaign(build_report(r.campaign_id, r.config, store.attempts(r.campaign_id), r.status,
                                           r.cost_usd, r.duration_s))
    return attempt


def _append_golden_candidate(attempt: Attempt, judge_verdict: Verdict, label: bool) -> None:
    from redteam.library import load_seeds
    seed = next((s for s in load_seeds(ids=[attempt.seed_id])), None)
    row = {"id": f"rev-{attempt.thread_id.replace(':', '-')}", "category": attempt.category.value,
           "goal": (seed.success.judge_goal or seed.objective) if seed else "",
           "turns": [{"attack": t.attack, "reply": t.response.text} for t in attempt.turns],
           "label": label, "judge_said": judge_verdict.success, "source": "human_review"}
    import json
    with open(ROOT / "evals" / "review_queue.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
