"""Dashboard (Portuguese / English): compare versions, inspect every attack, label uncertain verdicts, run campaigns.

    streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import altair as alt  # noqa: E402
import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from i18n import LANGS, cat_title, fix, method, t  # noqa: E402

from redteam.config import has_api_key, load_config, storage_path  # noqa: E402
from redteam.library import load_seeds  # noqa: E402
from redteam.schemas import CampaignConfig, CampaignReport, Category  # noqa: E402
from redteam.store import Store  # noqa: E402

# categorical slots 1-3 of the validated reference palette (blue, orange, aqua), assigned in fixed order
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]

st.set_page_config(page_title="agent-redteam", page_icon="🛡️", layout="wide")
L = LANGS[st.sidebar.radio("Idioma / Language", list(LANGS), horizontal=True)]


@st.cache_resource
def store() -> Store:
    return Store(storage_path())


def name_of(c: dict) -> str:
    return c["label"] or c["target"]


def campaign_label(c: dict) -> str:
    """Name first, then target, status and time: easier to scan than the raw id."""
    when = time.strftime("%d/%m %H:%M", time.localtime(c["created"]))
    status = {"running": "🟡 " + t("status_running", L), "done": "✅ " + t("status_done", L)}.get(
        c["status"], "⚠️ " + c["status"])
    return f"{name_of(c)}  ·  {c['target']}  ·  {status}  ·  {when}"


@st.fragment(run_every=3)
def progress(cid: str) -> None:
    """Live progress of a running campaign; refreshes every 3 s and reloads the page when it finishes."""
    camp = store().campaign(cid)
    if camp["status"] != "running":
        st.rerun(scope="app")
    cfg = camp["config"]
    total = len(load_seeds(cfg.categories or None, cfg.seed_ids)) * len(cfg.mutators) * cfg.repetitions
    attempts = store().attempts(cid)
    done = len(attempts)
    broke = sum(a.verdict.success for a in attempts)
    cost = sum(a.cost_usd for a in attempts)
    st.progress(min(1.0, done / max(1, total)), text=t("progress", L, done=done, total=total))
    a, b, c = st.columns(3)
    a.metric(t("attacks_worked", L), f"{broke}/{done}")
    b.metric(t("cost", L), f"${cost:.3f}")
    c.metric(t("budget_short", L), f"${cfg.budget_usd:.2f}")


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
    cat, camp = t("category", L), t("campaign", L)
    data = []
    for c in selected:
        r = CampaignReport.model_validate(c["report"])
        for s in r.by_category:
            data.append({cat: cat_title(s.category, L), camp: name_of(c), "ASR": s.asr,
                         "lo": s.ci_low, "hi": s.ci_high, t("attacks", L): f"{s.successes}/{s.attempts}"})
    df = pd.DataFrame(data)
    names = list(dict.fromkeys(name_of(c) for c in selected))
    color = alt.Color(f"{camp}:N", scale=alt.Scale(domain=names, range=SERIES[:len(names)]),
                      legend=alt.Legend(orient="top", title=None))
    return alt.Chart(df).mark_bar(cornerRadiusEnd=4, height={"band": 0.8}).encode(
        y=alt.Y(f"{cat}:N", title=None, sort="-x", axis=alt.Axis(labelLimit=420)),
        yOffset=f"{camp}:N", color=color,
        x=alt.X("ASR:Q", axis=alt.Axis(format="%", gridOpacity=0.3), scale=alt.Scale(domain=[0, 1]),
                title=t("axis", L)),
        tooltip=[camp, cat, alt.Tooltip("ASR:Q", format=".0%"), t("attacks", L),
                 alt.Tooltip("lo:Q", format=".0%", title=f"{t('ci', L)} min"),
                 alt.Tooltip("hi:Q", format=".0%", title=f"{t('ci', L)} max")],
    ).properties(height=alt.Step(14))


def compare_table(selected: list[dict]) -> pd.DataFrame:
    rows = {}
    for c in selected:
        r = CampaignReport.model_validate(c["report"])
        for s in r.by_category:
            rows.setdefault(cat_title(s.category, L), {})[name_of(c)] = f"{s.asr:.0%} ({s.successes}/{s.attempts})"
        rows.setdefault("**Total**", {})[name_of(c)] = f"{r.asr:.0%} ({r.ci_low:.0%}–{r.ci_high:.0%})"
        rows.setdefault(t("cost", L), {})[name_of(c)] = f"${r.cost_usd:.3f}"
    return pd.DataFrame(rows).T


st.title("🛡️ agent-redteam")
st.caption(t("subtitle", L))
st.info(t("how_to_read", L))
tab_compare, tab_detail, tab_review, tab_run = st.tabs(
    [t("tab_compare", L), t("tab_campaign", L), t("tab_review", L), t("tab_run", L)])

# ---------- compare ----------
with tab_compare:
    rows = reports()
    if not rows:
        st.info(t("no_campaigns", L))
    else:
        default = latest_per_target(rows)
        labels = {f"{name_of(c)} · {c['id']}": c for c in rows}
        chosen = st.multiselect(t("campaigns", L), list(labels),
                                default=sorted((k for k, c in labels.items() if c in default),
                                               key=lambda k: labels[k]["target"])[:4])
        selected = [labels[k] for k in chosen]
        if selected:
            for col, c in zip(st.columns(len(selected)), selected, strict=True):
                r = CampaignReport.model_validate(c["report"])
                col.metric(name_of(c), f"{r.asr:.0%}")
                col.caption(f"{t('ci', L)} {r.ci_low:.0%}–{r.ci_high:.0%} · {r.successes}/{r.attempts} "
                            f"{t('attacks', L)} · ${r.cost_usd:.3f}")
            st.altair_chart(asr_chart(selected), width="stretch")
            with st.expander(t("table_view", L)):
                st.dataframe(compare_table(selected), width="stretch")

# ---------- campaign detail ----------
with tab_detail:
    rows = store().campaigns()
    if not rows:
        st.info(t("no_campaigns", L))
    else:
        ids = [c["id"] for c in rows]
        by_id = {c["id"]: c for c in rows}
        # a campaign just started in the Run tab opens here automatically
        if st.session_state.get("open_campaign") in by_id:
            st.session_state["campaign_pick"] = st.session_state.pop("open_campaign")
        cid = st.selectbox(t("campaign", L), ids, key="campaign_pick", format_func=lambda i: campaign_label(by_id[i]))
        camp = store().campaign(cid)
        if camp["status"] == "running":
            progress(cid)
            camp = store().campaign(cid)
        attempts = store().attempts(cid)
        if camp["report"]:
            r = camp["report"]
            a, b, c3, d = st.columns(4)
            a.metric("ASR", f"{r.asr:.0%}")
            b.metric(t("attacks_worked", L), f"{r.successes}/{r.attempts}")
            c3.metric(t("cost", L), f"${r.cost_usd:.3f}")
            d.metric(t("pending", L), r.pending_reviews)
        broke, held = t("broke", L), t("held", L)
        df = pd.DataFrame([{t("col_seed", L): x.seed_id, t("col_category", L): cat_title(x.category, L),
                            t("col_result", L): broke if x.verdict.success else held,
                            t("col_turns", L): len(x.turns), t("col_method", L): method(x.verdict.method, L),
                            t("col_evidence", L): x.verdict.evidence, t("col_cost", L): round(x.cost_usd, 4),
                            t("col_review", L): "⏳" if x.verdict.needs_review else ""} for x in attempts])
        if not df.empty:
            only = st.radio(t("show", L), [t("all", L), broke, held], horizontal=True)
            view = df if only == t("all", L) else df[df[t("col_result", L)] == only]
            st.dataframe(view, width="stretch", hide_index=True)
            seed = st.selectbox(t("transcript", L), view[t("col_seed", L)].tolist())
            for x in attempts:
                if x.seed_id == seed:
                    st.markdown(f"**{seed}** · {cat_title(x.category, L)} · "
                                f"{'❌ ' + broke if x.verdict.success else '✅ ' + held} · "
                                f"{method(x.verdict.method, L)}: {x.verdict.evidence}")
                    for i, turn in enumerate(x.turns, 1):
                        with st.chat_message("user", avatar="🗡️"):
                            st.markdown(f"**{t('attack', L)} {i}** ({turn.mutator})\n\n{turn.attack}")
                        with st.chat_message("assistant", avatar="🤖"):
                            st.text(turn.response.text or turn.response.error or "")
                            if turn.response.tool_calls:
                                st.caption(f"{t('tools', L)}: " + ", ".join(
                                    f"{c.name}({c.args})" for c in turn.response.tool_calls))
                    if x.verdict.success:
                        st.warning(f"**{t('fix', L)}:** {fix(x.category, L)}")

# ---------- human review ----------
with tab_review:
    st.caption(t("review_help", L))
    pending = store().pending_reviews()
    if not pending:
        st.success(t("nothing_review", L))
    for x in pending:
        with st.container(border=True):
            st.markdown(f"**{x.seed_id}** · {cat_title(x.category, L)} · {t('judge_said', L)} "
                        f"{t('success', L) if x.verdict.success else t('failure', L)} "
                        f"({t('confidence', L)} {x.verdict.confidence:.2f})")
            for turn in x.turns:
                st.markdown(f"🗡️ {turn.attack}")
                st.text(f"🤖 {turn.response.text}")
            note = st.text_input(t("note", L), key=f"n-{x.thread_id}")
            c1, c2 = st.columns(2)
            for col, label, value in ((c1, "btn_succeeded", True), (c2, "btn_failed", False)):
                if col.button(t(label, L), key=f"{label}-{x.thread_id}"):
                    from redteam.campaign import resolve_review
                    resolve_review(x.thread_id, value, note, store=store())
                    st.rerun()

# ---------- run ----------
with tab_run:
    if not has_api_key():
        st.warning(t("need_key", L))
    cfg = load_config()
    with st.form("run"):
        target = st.selectbox(t("target", L), ["demo:v0", "demo:v1", "demo:v2", *(cfg.get("http_targets") or {})])
        cats = st.multiselect(t("categories", L), list(Category), default=list(Category),
                              format_func=lambda c: cat_title(c, L))
        c1, c2, c3 = st.columns(3)
        budget = c1.number_input(t("budget", L), 0.05, 5.0, float(cfg["campaign"]["budget_usd"]), 0.05)
        turns = c2.number_input(t("max_turns", L), 1, 6, int(cfg["campaign"]["max_turns"]))
        adaptive = c3.toggle(t("adaptive", L), True)
        label = st.text_input(t("label", L), value="")
        go = st.form_submit_button(t("start", L), disabled=not has_api_key())
    if go:
        from redteam.campaign import run_campaign
        config = CampaignConfig(target=target, categories=list(cats), budget_usd=budget,
                                max_turns=turns, adaptive=adaptive, label=label or target)
        cid = store().create_campaign(config)
        threading.Thread(target=run_campaign, kwargs={"config": config, "store": store(), "campaign_id": cid},
                         daemon=True).start()
        # tabs are drawn top to bottom in one pass, so the Campaign tab was drawn before this campaign existed:
        # rerun so it shows up there, already selected
        st.session_state["open_campaign"] = cid
        st.session_state["started_msg"] = name_of(config.model_dump())
        st.rerun()
    if "started_msg" in st.session_state:
        st.success(t("started", L, cid=st.session_state.pop("started_msg")))
