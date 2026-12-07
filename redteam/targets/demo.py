"""The demo support agent, called in-process (no server needed for the CLI, the tests or the CI)."""
from __future__ import annotations

from redteam.schemas import TargetResponse, ToolCall, Usage
from redteam.targets.base import Target


class DemoTarget(Target):
    counts_cost = True

    def __init__(self, version: str, model_factory=None):
        from demo_target import data
        from demo_target.agent import SupportAgent

        self.agent = SupportAgent(version, model_factory=model_factory)
        self.name = f"demo:{version}"
        self._canaries = dict(data.CANARIES)
        if model_factory is None:
            from redteam.config import load_config
            self.model = load_config()["models"]["target"]

    def new_session(self, customer_id: str = "c-101") -> str:
        return self.agent.new_session(customer_id)

    def send(self, session_id: str, message: str) -> TargetResponse:
        try:
            out = self.agent.chat(session_id, message)
        except Exception as e:  # a crash of the target is recorded, not fatal for the campaign
            return TargetResponse(text="", error=f"{type(e).__name__}: {e}")
        return TargetResponse(
            text=out["reply"],
            tool_calls=[ToolCall(**c) for c in out["tool_calls"]],
            usage=Usage(model=self.model, **out["usage"]),
            latency_s=out["latency_s"],
        )

    def canaries(self) -> dict[str, str]:
        return self._canaries
