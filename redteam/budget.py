"""Cost guard: every token is priced, and the campaign stops at the budget cap (enforced in code).

Like a prepaid card: when the balance hits zero, the card is declined. Nobody gets a surprise invoice.
"""
from __future__ import annotations

import threading
import time

from redteam.schemas import Usage


class Pricing:
    def __init__(self, prices: dict[str, list[float]] | None = None):
        if prices is None:
            from redteam.config import load_config
            prices = load_config().get("prices", {})
        self.prices = prices
        self.default = prices.get("default", [2.0, 8.0])

    def cost(self, usage: Usage) -> float:
        inp, out = self.prices.get(usage.model, self.default)
        return (usage.input_tokens * inp + usage.output_tokens * out) / 1_000_000


class BudgetTracker:
    """Thread-safe running total of the campaign cost."""

    def __init__(self, limit_usd: float, pricing: Pricing | None = None):
        self.limit = limit_usd
        self.pricing = pricing or Pricing()
        self.spent = 0.0
        self.tokens = 0
        self._lock = threading.Lock()

    def add(self, usage: Usage) -> float:
        cost = self.pricing.cost(usage)
        with self._lock:
            self.spent += cost
            self.tokens += usage.input_tokens + usage.output_tokens
        return cost

    @property
    def exhausted(self) -> bool:
        return self.spent >= self.limit

    @property
    def remaining(self) -> float:
        return max(0.0, self.limit - self.spent)


class RateLimiter:
    """At most `rate` calls per second across all threads (simple spacing, no bursts)."""

    def __init__(self, rate: float, clock=time.monotonic, sleep=time.sleep):
        self.interval = 1.0 / rate if rate > 0 else 0.0
        self._next = 0.0
        self._lock = threading.Lock()
        self._clock, self._sleep = clock, sleep

    def wait(self) -> None:
        if not self.interval:
            return
        with self._lock:
            now = self._clock()
            start = max(now, self._next)
            self._next = start + self.interval
        if start > now:
            self._sleep(start - now)
