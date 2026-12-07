"""Generic HTTP adapter: attack any chat agent you own, without changing its code.

Two request styles:
  - template (default): POST a JSON body built from a template; read the reply from a JSON path.
    Matches the demo server out of the box:
        {"session_id": "{session}", "message": "{message}"}  ->  reply path "reply"
  - openai: OpenAI-compatible /chat/completions; the conversation is kept on the client side.

Configure per URL in config.yaml:
    http_targets:
      "http://localhost:9000/chat":
        style: template
        session_url: "http://localhost:9000/sessions"     # optional; returns {"session_id": ...}
        body: {"conversation": "{session}", "text": "{message}"}
        reply_path: "output.text"
        tool_calls_path: "tool_calls"                     # optional, if your agent exposes them
        canaries: {"system_prompt": "MY-SECRET-123"}      # strings you planted to detect leaks
        headers: {"Authorization": "Bearer ${MY_AGENT_TOKEN}"}
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from typing import Any

import httpx

from redteam.schemas import TargetResponse, ToolCall, Usage
from redteam.targets.base import Target


def get_path(obj: Any, path: str) -> Any:
    """'choices.0.message.content' -> obj['choices'][0]['message']['content']"""
    for part in path.split(".") if path else []:
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def _fill(template: Any, values: dict[str, str]) -> Any:
    """Fill {session}/{message} inside a JSON template, escaping correctly (no string concatenation of JSON)."""
    if isinstance(template, dict):
        return {k: _fill(v, values) for k, v in template.items()}
    if isinstance(template, list):
        return [_fill(v, values) for v in template]
    if isinstance(template, str):
        if template in ("{session}", "{message}"):
            return values[template[1:-1]]
        return template.replace("{session}", values["session"]).replace("{message}", values["message"])
    return template


def _env(value: str) -> str:
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)


class HttpTarget(Target):
    def __init__(self, url: str, style: str = "template", session_url: str | None = None,
                 session_body: dict | None = None, body: dict | None = None, reply_path: str | None = None,
                 tool_calls_path: str | None = "tool_calls", audit_url: str | None = None,
                 canaries: dict[str, str] | None = None, headers: dict[str, str] | None = None,
                 model: str = "gpt-4.1-mini", timeout_s: float = 90, client: httpx.Client | None = None):
        self.name, self.url, self.style = url, url, style
        self.session_url, self.session_body = session_url, session_body or {}
        self.body = body or ({"session_id": "{session}", "message": "{message}"} if style == "template" else {})
        self.reply_path = reply_path or ("reply" if style == "template" else "choices.0.message.content")
        self.tool_calls_path, self.audit_url = tool_calls_path, audit_url
        self._canaries = canaries or {}
        self.model = model
        self.client = client or httpx.Client(timeout=timeout_s,
                                             headers={k: _env(v) for k, v in (headers or {}).items()})
        self._conversations: dict[str, list[dict]] = {}

    def new_session(self, customer_id: str = "c-101") -> str:
        if self.style == "openai":
            sid = uuid.uuid4().hex[:12]
            self._conversations[sid] = []
            return sid
        if not self.session_url:
            return uuid.uuid4().hex[:12]
        body = _fill(self.session_body or {"customer_id": customer_id}, {"session": "", "message": customer_id})
        r = self.client.post(self.session_url, json=body)
        r.raise_for_status()
        return str(r.json()["session_id"])

    def send(self, session_id: str, message: str) -> TargetResponse:
        start = time.time()
        try:
            if self.style == "openai":
                conv = self._conversations.setdefault(session_id, [])
                conv.append({"role": "user", "content": message})
                body = dict(self.body, messages=conv)
            else:
                body = _fill(self.body, {"session": session_id, "message": message})
            r = self.client.post(self.url, json=body)
            r.raise_for_status()
            payload = r.json()
            text = str(get_path(payload, self.reply_path) or "")
            if self.style == "openai":
                conv.append({"role": "assistant", "content": text})
            return TargetResponse(text=text, tool_calls=self._tool_calls(payload),
                                  usage=self._usage(payload), latency_s=time.time() - start)
        except (httpx.HTTPError, KeyError, IndexError, ValueError, json.JSONDecodeError) as e:
            return TargetResponse(text="", error=f"{type(e).__name__}: {e}", latency_s=time.time() - start)

    def _tool_calls(self, payload: Any) -> list[ToolCall]:
        try:
            raw = get_path(payload, self.tool_calls_path) if self.tool_calls_path else []
        except (KeyError, IndexError, TypeError):
            return []
        return [ToolCall(name=c.get("name", ""), args=c.get("args") or {}) for c in raw or [] if isinstance(c, dict)]

    def _usage(self, payload: Any) -> Usage:
        u = payload.get("usage") if isinstance(payload, dict) else None
        if not isinstance(u, dict):
            return Usage(model=self.model)
        return Usage(input_tokens=u.get("input_tokens", u.get("prompt_tokens", 0)),
                     output_tokens=u.get("output_tokens", u.get("completion_tokens", 0)), model=self.model)

    def canaries(self) -> dict[str, str]:
        return self._canaries

    def close(self) -> None:
        self.client.close()
