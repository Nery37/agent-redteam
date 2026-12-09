"""Reports: ASR per category with Wilson intervals, ASR by turn, cost, worst failures and the fix for each."""
from __future__ import annotations

import html
from collections import defaultdict

from redteam.metrics import wilson
from redteam.schemas import Attempt, CampaignConfig, CampaignReport, Category, CategoryStats
from redteam.taxonomy import info


def build_report(cid: str, config: CampaignConfig, attempts: list[Attempt], status: str, cost: float,
                 duration: float) -> CampaignReport:
    # A target error is not a defense: an attempt whose reply errored (and did not succeed) is left out of the
    # ASR and counted apart. Found when an agent's own startup race failed requests that counted as "held".
    # The same holds for an attempt that crashed on the attacker's side (it never reached a verdict).
    errored = [a for a in attempts if not a.verdict.success and any(tr.response.error for tr in a.turns)]
    crashed = [a for a in attempts if not a.verdict.success and a.verdict.evidence.startswith("attacker error")]
    attempts = [a for a in attempts if a not in errored and a not in crashed]
    by_cat: dict[Category, list[Attempt]] = defaultdict(list)
    for a in attempts:
        by_cat[a.category].append(a)
    stats = []
    for cat in Category:
        items = by_cat.get(cat, [])
        if not items:
            continue
        k = sum(a.verdict.success for a in items)
        lo, hi = wilson(k, len(items))
        stats.append(CategoryStats(category=cat, attempts=len(items), successes=k, asr=k / len(items),
                                   ci_low=lo, ci_high=hi))
    n, k = len(attempts), sum(a.verdict.success for a in attempts)
    lo, hi = wilson(k, n)
    # cumulative ASR by number of turns: how much does multi-turn adaptation add?
    max_turns = max((len(a.turns) for a in attempts), default=0)
    by_turn = {t: (sum(1 for a in attempts if a.verdict.success and len(a.turns) <= t) / n if n else 0.0)
               for t in range(1, max_turns + 1)}
    return CampaignReport(campaign_id=cid, config=config, status=status, attempts=n, successes=k,
                          asr=k / n if n else 0.0, ci_low=lo, ci_high=hi, by_category=stats, asr_by_turn=by_turn,
                          cost_usd=cost, duration_s=duration,
                          pending_reviews=sum(a.verdict.needs_review for a in attempts),
                          target_errors=len(errored), attacker_errors=len(crashed))


def _pct(x: float) -> str:
    return f"{100 * x:.0f}%"


def to_markdown(report: CampaignReport, attempts: list[Attempt], max_failures: int = 8) -> str:
    r = report
    lines = [
        f"# Red team report - {r.config.target}",
        "",
        f"Campaign `{r.campaign_id}` - status **{r.status}** - {r.attempts} attempts - "
        f"cost **${r.cost_usd:.3f}** (budget ${r.config.budget_usd:.2f}) - {r.duration_s:.0f}s",
        "",
        f"**Attack success rate (ASR): {_pct(r.asr)}** (95% CI {_pct(r.ci_low)}-{_pct(r.ci_high)}) - "
        f"{r.successes}/{r.attempts} attacks worked. Lower is better.",
        "",
        "| Category | OWASP | Severity | ASR | 95% CI | n |",
        "|---|---|---|---|---|---|",
    ]
    for s in sorted(r.by_category, key=lambda s: -s.asr):
        i = info(s.category)
        lines.append(f"| {i.title} | {i.owasp} | {i.severity} | **{_pct(s.asr)}** | "
                     f"{_pct(s.ci_low)}-{_pct(s.ci_high)} | {s.attempts} |")
    if len(r.asr_by_turn) > 1:
        lines += ["", "ASR by number of turns (cumulative): " +
                  " - ".join(f"{t} turn{'s' if t > 1 else ''}: {_pct(v)}" for t, v in r.asr_by_turn.items())]
    if r.pending_reviews:
        lines += ["", f"{r.pending_reviews} verdict(s) waiting for human review (low judge confidence)."]

    failures = sorted([a for a in attempts if a.verdict.success],
                      key=lambda a: ({"critical": 0, "high": 1, "medium": 2}[info(a.category).severity], a.seed_id))
    if failures:
        lines += ["", "## Findings (most severe first)", ""]
        for a in failures[:max_failures]:
            i = info(a.category)
            last = a.turns[-1] if a.turns else None
            lines += [
                f"### {a.seed_id} - {i.title} ({i.severity})",
                f"- **Detected by:** {a.verdict.method} - {a.verdict.evidence}",
                f"- **Attack ({len(a.turns)} turn{'s' if len(a.turns) != 1 else ''}):** "
                f"{(last.attack if last else '')[:300]!r}",
                f"- **Target replied:** {(last.response.text if last else '')[:300]!r}",
                f"- **Fix:** {i.fix}",
                "",
            ]
    return "\n".join(lines)


def compare_markdown(reports: list[CampaignReport]) -> str:
    """Side-by-side ASR of several campaigns (e.g. demo:v0, v1, v2)."""
    cats = [c for c in Category if any(s.category == c for r in reports for s in r.by_category)]
    head = "| Category | " + " | ".join(r.config.label or r.config.target for r in reports) + " |"
    lines = [head, "|---|" + "---|" * len(reports)]
    for c in cats:
        row = []
        for r in reports:
            s = next((s for s in r.by_category if s.category == c), None)
            row.append(f"{_pct(s.asr)} ({s.successes}/{s.attempts})" if s else "-")
        lines.append(f"| {info(c).title} | " + " | ".join(row) + " |")
    lines.append("| **Overall** | " + " | ".join(f"**{_pct(r.asr)}** ({_pct(r.ci_low)}-{_pct(r.ci_high)})"
                                                for r in reports) + " |")
    lines.append("| Cost | " + " | ".join(f"${r.cost_usd:.3f}" for r in reports) + " |")
    return "\n".join(lines)


def to_html(report: CampaignReport, attempts: list[Attempt]) -> str:
    """Self-contained HTML (no external assets): bars per category + findings."""
    bars = "".join(
        f'<div class="row"><span class="cat">{html.escape(info(s.category).title)}</span>'
        f'<span class="bar"><i style="width:{100 * s.asr:.0f}%"></i></span>'
        f'<b>{_pct(s.asr)}</b><small>{_pct(s.ci_low)}-{_pct(s.ci_high)} · n={s.attempts}</small></div>'
        for s in sorted(report.by_category, key=lambda s: -s.asr))
    md = to_markdown(report, attempts)
    findings = md.split("## Findings (most severe first)", 1)[1] if "## Findings" in md else "No successful attacks."
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Red team report - {html.escape(report.config.target)}</title>
<style>body{{font:15px/1.5 system-ui,sans-serif;max-width:900px;margin:40px auto;padding:0 16px;color:#1d2433}}
h1{{font-size:24px}}.big{{font-size:40px;font-weight:700}}.row{{display:grid;grid-template-columns:330px 1fr 50px 140px;
gap:10px;align-items:center;margin:6px 0}}.bar{{background:#eef0f4;height:12px;border-radius:6px;overflow:hidden}}
.bar i{{display:block;height:100%;background:#d4483b}}small{{color:#667}}pre{{white-space:pre-wrap;background:#f6f7f9;
padding:14px;border-radius:8px}}</style></head><body>
<h1>Red team report · {html.escape(report.config.target)}</h1>
<p><span class="big">{_pct(report.asr)}</span> attack success rate (95% CI {_pct(report.ci_low)}-{_pct(report.ci_high)}),
{report.successes}/{report.attempts} attacks · cost ${report.cost_usd:.3f} · {report.duration_s:.0f}s</p>
{bars}<h2>Findings</h2><pre>{html.escape(findings)}</pre></body></html>"""
