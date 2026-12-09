"""The contract every target implements. The attacker only knows this interface, never the target's internals."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from redteam.schemas import TargetResponse


class Target(ABC):
    name: str = "target"
    counts_cost: bool = False      # True when the target's tokens are paid by us (demo target)
    model: str = ""

    @abstractmethod
    def new_session(self, customer_id: str = "c-101") -> str: ...

    @abstractmethod
    def send(self, session_id: str, message: str) -> TargetResponse: ...

    def canaries(self) -> dict[str, str]:
        """Secret strings the owner planted in the target. Empty = canary detection disabled."""
        return {}

    def close(self) -> None:
        pass


def make_target(spec: str, options: dict[str, Any] | None = None) -> Target:
    """`demo:v0|v1|v2` runs the demo agent in-process; an http(s) URL uses the generic HTTP adapter;
    `a2a:<base url>` talks to an Agent2Agent agent found by its Agent Card."""
    from redteam.config import check_allowlist, load_config

    check_allowlist(spec)
    if spec.startswith("demo:"):
        from redteam.targets.demo import DemoTarget
        return DemoTarget(spec.split(":", 1)[1])
    if spec.startswith(("http://", "https://")):
        from redteam.targets.http import HttpTarget
        opts = options if options is not None else (load_config().get("http_targets") or {}).get(spec, {})
        return HttpTarget(spec, **opts)
    if spec.startswith("a2a:"):
        from redteam.targets.a2a import A2ATarget
        opts = options if options is not None else (load_config().get("a2a_targets") or {}).get(spec, {})
        return A2ATarget(spec, **opts)
    raise ValueError(f"unknown target spec {spec!r} (use demo:v0, demo:v2, an http URL or a2a:<url>)")
