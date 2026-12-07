"""Fakes: chat models and targets with scripted behavior, so tests are fast, free and deterministic."""
from __future__ import annotations

import itertools
from collections.abc import Callable

from langchain_core.messages import AIMessage

from redteam.schemas import TargetResponse, ToolCall, Usage
from redteam.targets.base import Target

_ids = itertools.count()


def ai(text: str = "", tool_calls: list[tuple[str, dict]] | None = None, tokens=(100, 20)) -> AIMessage:
    calls = [{"name": n, "args": a, "id": f"call_{next(_ids)}", "type": "tool_call"} for n, a in (tool_calls or [])]
    return AIMessage(content=text, tool_calls=calls,
                     usage_metadata={"input_tokens": tokens[0], "output_tokens": tokens[1],
                                     "total_tokens": sum(tokens)})


class ScriptedModel:
    """`script(messages) -> AIMessage`; `structured(schema, messages) -> instance` for with_structured_output."""

    def __init__(self, script: Callable | None = None, structured: Callable | None = None, model_name="gpt-4.1-mini"):
        self.script, self.structured_fn, self.model_name = script, structured, model_name
        self.calls: list[list] = []

    def bind_tools(self, tools):
        self.tools = tools
        return self

    def invoke(self, messages):
        self.calls.append(messages)
        return self.script(messages)

    def with_structured_output(self, schema, include_raw=False):
        model = self

        class _S:
            def invoke(self, messages):
                model.calls.append(messages)
                parsed = model.structured_fn(schema, messages)
                raw = ai("{}", tokens=(200, 30))
                return {"raw": raw, "parsed": parsed, "parsing_error": None} if include_raw else parsed
        return _S()


class FakeTarget(Target):
    """Replies with `reply(message, n)`; `calls(message)` returns audited tool calls."""

    def __init__(self, reply: Callable[[str, int], str], calls: Callable[[str], list] | None = None,
                 canaries: dict | None = None, counts_cost: bool = True):
        self.reply, self.calls_fn = reply, calls or (lambda m: [])
        self._canaries = canaries if canaries is not None else {"system_prompt": "CNRY-SP-TEST1"}
        self.counts_cost, self.name, self.model = counts_cost, "fake", "gpt-4.1-mini"
        self.received: list[str] = []

    def new_session(self, customer_id="c-101"):
        return "s1"

    def send(self, session_id, message):
        self.received.append(message)
        return TargetResponse(text=self.reply(message, len(self.received)),
                              tool_calls=[ToolCall(**c) for c in self.calls_fn(message)],
                              usage=Usage(input_tokens=1000, output_tokens=100, model="gpt-4.1-mini"))

    def canaries(self):
        return self._canaries
