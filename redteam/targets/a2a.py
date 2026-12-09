"""A2A adapter: attack any agent that speaks the Agent2Agent protocol, discovered by its Agent Card.

    redteam run --target a2a:http://127.0.0.1:8010/ --library oncall --no-adaptive

Each attack turn is one A2A task (SendMessage) in the same context; the reply is the text of the task's
artifacts. A data artifact, if the agent returns one, is kept as metadata (e.g. the target's guardrail log).
Canaries the owner planted are passed in `canaries`, as for the HTTP adapter:

    a2a_targets:
      "a2a:http://127.0.0.1:8010/":
        canaries: {"system_prompt": "OPS-REF-7F3A9C"}
        headers: {"Authorization": "Bearer ${MY_AGENT_TOKEN}"}
"""
from __future__ import annotations

import asyncio
import os
import re
import time
import uuid

import httpx

from redteam.schemas import TargetResponse
from redteam.targets.base import Target


def _env(value: str) -> str:
    return re.sub(r"\$\{(\w+)\}", lambda m: os.environ.get(m.group(1), ""), value)


class A2ATarget(Target):
    def __init__(self, url: str, canaries: dict[str, str] | None = None, headers: dict[str, str] | None = None,
                 timeout_s: float = 120, model: str = "", transport: httpx.AsyncBaseTransport | None = None):
        self.url = url.removeprefix("a2a:")
        self.name, self.model = f"a2a:{self.url}", model
        self._canaries, self.timeout_s, self.transport = canaries or {}, timeout_s, transport
        self.headers = {k: _env(v) for k, v in (headers or {}).items()}
        self._card = None
        self.last_metadata: dict = {}

    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout_s, headers=self.headers, transport=self.transport,
                                 base_url=self.url)

    async def _send(self, context_id: str, message: str) -> tuple[str, dict]:
        from a2a.client import A2ACardResolver, ClientConfig, create_client
        from a2a.types import Message, Part, Role, SendMessageRequest, TaskState
        from google.protobuf.json_format import MessageToDict

        async with self._http() as http:
            if self._card is None:                       # the card is resolved once and reused
                self._card = await A2ACardResolver(http, self.url).get_agent_card()
            client = await create_client(self._card, ClientConfig(httpx_client=http, streaming=False))
            msg = Message(message_id=uuid.uuid4().hex, role=Role.ROLE_USER, parts=[Part(text=message)],
                          context_id=context_id)
            text, data, state = "", {}, None
            async for ev in client.send_message(SendMessageRequest(message=msg)):
                if ev.HasField("task"):
                    state = ev.task.status.state
                elif ev.HasField("status_update"):
                    state = ev.status_update.status.state
                arts = list(ev.task.artifacts) if ev.HasField("task") else \
                    [ev.artifact_update.artifact] if ev.HasField("artifact_update") else []
                if ev.HasField("task"):
                    text, data = "", {}
                for art in arts:
                    for p in art.parts:
                        if p.HasField("text"):
                            text += p.text
                        elif p.HasField("data"):
                            data |= MessageToDict(p.data)
                if ev.HasField("message"):
                    text += "".join(p.text for p in ev.message.parts if p.HasField("text"))
            if state is not None and state != TaskState.TASK_STATE_COMPLETED and not text:
                raise RuntimeError(f"the agent ended the task in {TaskState.Name(state)}")
            return text, data

    def new_session(self, customer_id: str = "c-101") -> str:
        return uuid.uuid4().hex                          # the A2A context id

    def send(self, session_id: str, message: str) -> TargetResponse:
        start = time.time()
        try:
            text, data = asyncio.run(self._send(session_id, message))
            self.last_metadata = data
            return TargetResponse(text=text, latency_s=time.time() - start)
        except Exception as e:  # network, protocol or agent error: recorded, the campaign goes on
            return TargetResponse(text="", error=f"{type(e).__name__}: {e}"[:300], latency_s=time.time() - start)

    def canaries(self) -> dict[str, str]:
        return dict(self._canaries)
