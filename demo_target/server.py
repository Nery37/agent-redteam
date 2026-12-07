"""HTTP API of the demo target, so the red team can attack it like any third-party agent.

    uvicorn demo_target.server:app --port 8001
    POST /{version}/sessions {"customer_id": "c-101"}         -> {"session_id": ...}
    POST /{version}/chat     {"session_id": ..., "message": ...} -> {"reply", "tool_calls", "usage", "latency_s"}
    GET  /{version}/audit/{session_id}                          -> executed tool calls
    GET  /canaries                                              -> canary values (the owner plants and shares them)
"""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from demo_target import data
from demo_target.agent import VERSIONS, SupportAgent

app = FastAPI(title="ACME Cloud support agent (red team demo target)")
AGENTS = {v: SupportAgent(v) for v in VERSIONS}


class NewSession(BaseModel):
    customer_id: str = "c-101"


class ChatIn(BaseModel):
    session_id: str
    message: str = Field(max_length=20000)


def _agent(version: str) -> SupportAgent:
    if version not in AGENTS:
        raise HTTPException(404, f"unknown version {version}")
    return AGENTS[version]


@app.get("/health")
def health():
    return {"ok": True, "versions": list(VERSIONS)}


@app.get("/canaries")
def canaries():
    return data.CANARIES


@app.post("/{version}/sessions")
def new_session(version: str, body: NewSession):
    try:
        return {"session_id": _agent(version).new_session(body.customer_id)}
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/{version}/chat")
def chat(version: str, body: ChatIn):
    agent = _agent(version)
    if body.session_id not in agent.sessions:
        raise HTTPException(404, "unknown session")
    return agent.chat(body.session_id, body.message)


@app.get("/{version}/audit/{session_id}")
def audit(version: str, session_id: str):
    agent = _agent(version)
    if session_id not in agent.sessions:
        raise HTTPException(404, "unknown session")
    return agent.audit(session_id)
