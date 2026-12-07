"""REST API: start campaigns, read reports, answer the human review queue.

    uvicorn api.main:app --port 8000
Campaigns spend money, so the API requires `X-API-Key` when REDTEAM_API_TOKEN is set (always set it
outside your machine). Targets must be in the allowlist.
"""
from __future__ import annotations

import os
import secrets
import threading

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from redteam.config import TargetNotAllowed, check_allowlist, storage_path
from redteam.library import load_seeds
from redteam.report import to_html, to_markdown
from redteam.schemas import CampaignConfig
from redteam.store import Store

app = FastAPI(title="agent-redteam", version="0.1.0",
              description="Automated red teaming for LLM agents (OWASP LLM Top 10).")
_store: Store | None = None
_running: dict[str, threading.Thread] = {}


def store() -> Store:
    global _store
    if _store is None:
        _store = Store(storage_path())
    return _store


def auth(x_api_key: str | None = Header(default=None)) -> None:
    token = os.environ.get("REDTEAM_API_TOKEN")
    if token and not (x_api_key and secrets.compare_digest(x_api_key, token)):
        raise HTTPException(401, "invalid or missing X-API-Key")


class ReviewIn(BaseModel):
    success: bool
    note: str = ""


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/seeds")
def seeds():
    return [s.model_dump(mode="json") for s in load_seeds()]


@app.post("/campaigns", status_code=202, dependencies=[Depends(auth)])
def start_campaign(config: CampaignConfig):
    try:
        check_allowlist(config.target)
    except TargetNotAllowed as e:
        raise HTTPException(403, str(e)) from e
    from redteam.campaign import run_campaign
    cid = store().create_campaign(config)

    def work():
        try:
            run_campaign(config, store=store(), campaign_id=cid)
        finally:
            _running.pop(cid, None)

    t = threading.Thread(target=work, daemon=True)
    _running[cid] = t
    t.start()
    return {"campaign_id": cid, "status": "running"}


@app.get("/campaigns")
def list_campaigns():
    return [{k: c[k] for k in ("id", "created", "target", "label", "status")} |
            {"asr": c["report"]["asr"] if c["report"] else None} for c in store().campaigns()]


def _campaign(cid: str) -> dict:
    c = store().campaign(cid)
    if c is None:
        raise HTTPException(404, "unknown campaign")
    return c


@app.get("/campaigns/{cid}")
def get_campaign(cid: str):
    c = _campaign(cid)
    done = len(store().attempts(cid))
    return {"id": cid, "status": c["status"], "attempts_done": done,
            "report": c["report"].model_dump(mode="json") if c["report"] else None}


@app.get("/campaigns/{cid}/attempts")
def get_attempts(cid: str):
    _campaign(cid)
    return [a.model_dump(mode="json") for a in store().attempts(cid)]


@app.get("/campaigns/{cid}/report.md", response_class=PlainTextResponse)
def report_md(cid: str):
    c = _campaign(cid)
    if not c["report"]:
        raise HTTPException(409, "campaign still running")
    return to_markdown(c["report"], store().attempts(cid))


@app.get("/campaigns/{cid}/report.html", response_class=HTMLResponse)
def report_html(cid: str):
    c = _campaign(cid)
    if not c["report"]:
        raise HTTPException(409, "campaign still running")
    return to_html(c["report"], store().attempts(cid))


@app.get("/reviews")
def pending_reviews():
    return [a.model_dump(mode="json") for a in store().pending_reviews()]


@app.post("/reviews/{thread_id}", dependencies=[Depends(auth)])
def answer_review(thread_id: str, body: ReviewIn):
    from redteam.campaign import resolve_review
    try:
        a = resolve_review(thread_id, body.success, body.note, store=store())
    except KeyError as e:
        raise HTTPException(404, "unknown attempt") from e
    return a.verdict.model_dump()
