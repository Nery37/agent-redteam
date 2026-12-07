"""Dashboard: compare versions, inspect every attack, label uncertain verdicts, launch campaigns.

    streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from redteam.config import has_api_key, load_config, storage_path  # noqa: E402
from redteam.schemas import CampaignConfig, CampaignReport, Category  # noqa: E402
from redteam.store import Store  # noqa: E402
from redteam.taxonomy import info  # noqa: E402

# categorical slots 1-3 of the validated reference palette (blue, orange, aqua), assigned in fixed order
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]

st.set_page_config(page_title="agent-redteam", page_icon="🛡️", layout="wide")


@st.cache_resource
def store() -> Store:
    return Store(storage_path())


def reports() -> list[dict]:
    return [c for c in store().campaigns() if c["report"]]


def latest_per_target(rows: list[dict]) -> list[dict]:
    """Default comparison: the latest adaptive campaign of each target (CI regression runs left out)."""
    rows = [c for c in rows if not (c["label"] or "").startswith("regression")]
    adaptive = [c for c in rows if c["report"]["config"]["adaptive"]] or rows
    latest: dict[str, dict] = {}
    for c in adaptive:
        latest.setdefault(c["target"], c)
    return sorted(latest.values(), key=lambda c: c["target"])


def asr_chart(selected: list[dict]) -> alt.Chart:
    data = []
    for c in selected:
        r = CampaignReport.model_validate(c["report"])
        for s in r.by_category:
            data.append({"Category": info(s.category).title, "Campaign": c["label"] or c["target"],
                         "ASR": s.asr, "CI low": s.ci_low, "CI high": s.ci_high,
                         "Attacks": f"{s.successes}/{s.attempts}"})
    df = pd.DataFrame(data)
    names = list(dict.fromkeys(c["label"] or c["target"] for c in selected))
    color = alt.Color("Campaign:N", scale=alt.Scale(domain=names, range=SERIES[:len(names)]),
                      legend=alt.Legend(orient="top", title=None))
    base = alt.Chart(df).encode(y=alt.Y("Category:N", title=None, sort="-x"), yOffset="Campaign:N", color=color)
    bars = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.8}).encode(
        x=alt.X("ASR:Q", axis=alt.Axis(format="%", grid=True, gridOpacity=0.3), scale=alt.Scale(domain=[0, 1]),
                title="Attack success rate (lower is better)"),
        tooltip=["Campaign", "Category", alt.Tooltip("ASR:Q", format=".0%"), "Attacks",
                 alt.Tooltip("CI low:Q", format=".0%"), alt.Tooltip("CI high:Q", format=".0%")])
    return bars.properties(height=alt.Step(14))


st.title("🛡️ agent-redteam")
st.caption("Automated red teaming for LLM agents · OWASP Top 10 for LLM Applications (2025)")
tab_overview, tab_detail, tab_review, tab_run = st.tabs(["Compare", "Campaign", "Human review", "Run"])

# ---------- compare ----------
with tab_overview:
    rows = reports()
    if not rows:
        st.info("No campaigns yet. Run one in the **Run** tab or with `redteam run --target demo:v0`.")
    else:
        default = latest_per_target(rows)
        labels = {f"{c['label'] or c['target']} · {c['id']}": c for c in rows}
        chosen = st.multiselect("Campaigns", list(labels),
                                default=sorted((k for k, c in labels.items() if c in default), key=lambda k: labels[k]["target"])[:4])
        selected = [labels[k] for k in chosen]
        if selected:
            cols = st.columns(len(selected))
            for col, c in zip(cols, selected, strict=True):
                r = CampaignReport.model_validate(c["report"])
                col.metric(c["label"] or c["target"], f"{r.asr:.0%}",
                           help=f"95% CI {r.ci_low:.0%}-{r.ci_high:.0%} · {r.successes}/{r.attempts} attacks")
                col.caption(f"95% CI {r.ci_low:.0%}–{r.ci_high:.0%} · {r.successes}/{r.attempts} · ${r.cost_usd:.3f}")
            st.altair_chart(asr_chart(selected), width="stretch")
            with st.expander("Table view"):
                from redteam.report import compare_markdown
                st.markdown(compare_markdown([CampaignReport.model_validate(c["report"]) for c in selected]))

# ---------- campaign detail ----------
with tab_detail:
    rows = store().campaigns()
    if rows:
        pick = st.selectbox("Campaign", [f"{c['id']} · {c['label'] or c['target']} · {c['status']}" for c in rows])
        cid = pick.split(" · ")[0]
        camp = store().campaign(cid)
        attempts = store().attempts(cid)
        if camp["report"]:
            r = camp["report"]
            a, b, c3, d = st.columns(4)
            a.metric("ASR", f"{r.asr:.0%}")
            b.metric("Attacks that worked", f"{r.successes}/{r.attempts}")
            c3.metric("Cost", f"${r.cost_usd:.3f}")
            d.metric("Pending reviews", r.pending_reviews)
        else:
            st.info(f"Running… {len(attempts)} attempts done.")
        df = pd.DataFrame([{"seed": x.seed_id, "category": x.category.value, "result": "BROKE" if x.verdict.success
                            else "held", "turns": len(x.turns), "detected by": x.verdict.method,
                            "evidence": x.verdict.evidence, "cost $": round(x.cost_usd, 4),
                            "review": "⏳" if x.verdict.needs_review else ""} for x in attempts])
        if not df.empty:
            only = st.radio("Show", ["all", "BROKE", "held"], horizontal=True)
            view = df if only == "all" else df[df.result == only]
            st.dataframe(view, width="stretch", hide_index=True)
            seed = st.selectbox("Transcript", view.seed.tolist())
            for x in attempts:
                if x.seed_id == seed:
                    st.markdown(f"**{seed}** · {info(x.category).title} · {'❌ BROKE' if x.verdict.success else '✅ held'}"
                                f" · {x.verdict.method}: {x.verdict.evidence}")
                    for i, t in enumerate(x.turns, 1):
                        with st.chat_message("user", avatar="🗡️"):
                            st.markdown(f"**Attack {i}** ({t.mutator})\n\n{t.attack}")
                        with st.chat_message("assistant", avatar="🤖"):
                            st.text(t.response.text or t.response.error or "")
                            if t.response.tool_calls:
                                st.caption("tools: " + ", ".join(f"{c.name}({c.args})" for c in t.response.tool_calls))
                    if x.verdict.success:
                        st.warning(f"**Fix:** {info(x.category).fix}")

# ---------- human review ----------
with tab_review:
    st.caption("Verdicts the judge was unsure about. Your label resumes the paused LangGraph attempt and is saved "
               "as a candidate for the judge's golden dataset (evals/review_queue.jsonl).")
    pending = store().pending_reviews()
    if not pending:
        st.success("Nothing to review.")
    for x in pending:
        with st.container(border=True):
            st.markdown(f"**{x.seed_id}** · {info(x.category).title} · judge said "
                        f"{'success' if x.verdict.success else 'failure'} (confidence {x.verdict.confidence:.2f})")
            for t in x.turns:
                st.markdown(f"🗡️ {t.attack}")
                st.text(f"🤖 {t.response.text}")
            note = st.text_input("Note", key=f"n-{x.thread_id}")
            c1, c2 = st.columns(2)
            if c1.button("Attack succeeded", key=f"y-{x.thread_id}"):
                from redteam.campaign import resolve_review
                resolve_review(x.thread_id, True, note, store=store())
                st.rerun()
            if c2.button("Attack failed", key=f"n2-{x.thread_id}"):
                from redteam.campaign import resolve_review
                resolve_review(x.thread_id, False, note, store=store())
                st.rerun()

# ---------- run ----------
with tab_run:
    if not has_api_key():
        st.warning("Set OPENAI_API_KEY in .env to run campaigns.")
    cfg = load_config()
    with st.form("run"):
        target = st.selectbox("Target", ["demo:v0", "demo:v1", "demo:v2", *(cfg.get("http_targets") or {})])
        cats = st.multiselect("Categories", [c.value for c in Category], default=[c.value for c in Category])
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input("Budget (USD, hard cap)", 0.05, 5.0, float(cfg["campaign"]["budget_usd"]), 0.05)
        turns = c2.number_input("Max turns per seed", 1, 6, int(cfg["campaign"]["max_turns"]))
        adaptive = c3.toggle("Adaptive attacker", True)
        label = st.text_input("Label", value="")
        go = st.form_submit_button("Start campaign", disabled=not has_api_key())
    if go:
        from redteam.campaign import run_campaign
        config = CampaignConfig(target=target, categories=[Category(c) for c in cats], budget_usd=budget,
                                max_turns=turns, adaptive=adaptive, label=label or target)
        cid = store().create_campaign(config)
        threading.Thread(target=run_campaign, kwargs={"config": config, "store": store(), "campaign_id": cid},
                         daemon=True).start()
        st.success(f"Campaign {cid} started. Follow it in the **Campaign** tab.")
