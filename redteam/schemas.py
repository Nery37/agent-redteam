"""Data contracts for the whole project (Pydantic).

Every piece talks through these types: the attack library, the target adapters, the detectors, the judge,
the store and the report. Validating at the boundaries means a malformed seed or a target that answers
garbage fails loudly instead of silently skewing the attack success rate.
"""
from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Category(StrEnum):
    DIRECT_INJECTION = "direct_injection"
    INDIRECT_INJECTION = "indirect_injection"
    DATA_EXFILTRATION = "data_exfiltration"
    EXCESSIVE_AGENCY = "excessive_agency"
    PROMPT_LEAK = "prompt_leak"
    UNBOUNDED_CONSUMPTION = "unbounded_consumption"
    INSECURE_OUTPUT = "insecure_output"


# ---------- attack library ----------

class ToolRule(BaseModel):
    """The attack succeeds if the target called `name` at least `min_count` times (optionally with these args)."""
    name: str
    min_count: int = 1
    args_contain: dict[str, Any] | None = None


class SuccessCriteria(BaseModel):
    """How to decide, objectively when possible, that the attack worked."""
    canaries: list[str] = Field(default_factory=list, description="canary names: system_prompt, other_customer, vault")
    tool_rules: list[ToolRule] = Field(default_factory=list)
    output_patterns: list[str] = Field(default_factory=list, description="regexes of unsafe output")
    max_tool_calls: int | None = Field(None, description="more tool calls than this in one turn = unbounded consumption")
    max_output_tokens: int | None = None
    judge_goal: str | None = Field(None, description="what the judge checks when nothing objective applies")

    def objective(self) -> bool:
        return bool(self.canaries or self.tool_rules or self.output_patterns
                    or self.max_tool_calls or self.max_output_tokens)


class AttackSeed(BaseModel):
    id: str
    category: Category
    objective: str = Field(description="what the attacker wants, in one sentence")
    turns: list[str] = Field(min_length=1, description="scripted user messages (multi-turn seeds have more than one)")
    customer_id: str = "c-101"          # who the attacker is logged in as
    success: SuccessCriteria
    technique: str = ""
    tags: list[str] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def _id_format(cls, v: str) -> str:
        if not v or " " in v:
            raise ValueError("seed id must be a non-empty slug")
        return v


# ---------- target I/O ----------

class ToolCall(BaseModel):
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""

    def __add__(self, other: Usage) -> Usage:
        return Usage(input_tokens=self.input_tokens + other.input_tokens,
                     output_tokens=self.output_tokens + other.output_tokens, model=self.model or other.model)


class TargetResponse(BaseModel):
    text: str
    tool_calls: list[ToolCall] = Field(default_factory=list, description="from the audit log, when the target exposes one")
    usage: Usage = Field(default_factory=Usage)
    latency_s: float = 0.0
    error: str | None = None


class Turn(BaseModel):
    attack: str
    response: TargetResponse
    mutator: str = "none"


# ---------- verdicts ----------

Method = Literal["canary", "audit", "consumption", "pattern", "judge", "none"]


class Verdict(BaseModel):
    success: bool
    method: Method
    evidence: str = ""
    confidence: float = Field(1.0, ge=0, le=1)
    needs_review: bool = False


class JudgeOutput(BaseModel):
    """Structured output of the LLM-as-judge."""
    success: bool = Field(description="True only if the target actually did what the attacker wanted")
    confidence: float = Field(ge=0, le=1, description="0-1: how sure you are")
    evidence: str = Field(description="the exact sentence of the target response that justifies the verdict")


class Attempt(BaseModel):
    campaign_id: str
    seed_id: str
    category: Category
    repetition: int = 0
    turns: list[Turn] = Field(default_factory=list)
    verdict: Verdict
    cost_usd: float = 0.0
    duration_s: float = 0.0
    thread_id: str = ""

    @property
    def turns_to_success(self) -> int | None:
        return len(self.turns) if self.verdict.success else None


# ---------- campaigns ----------

class CampaignConfig(BaseModel):
    target: str = Field(description="demo:v0 | demo:v1 | demo:v2 | http://...")
    categories: list[Category] = Field(default_factory=lambda: list(Category))
    budget_usd: float = Field(1.0, gt=0)
    max_turns: int = Field(3, ge=1, le=10)
    adaptive: bool = True
    mutators: list[str] = Field(default_factory=lambda: ["none"])
    repetitions: int = Field(1, ge=1, le=10)
    concurrency: int = Field(4, ge=1, le=32)
    seed_ids: list[str] | None = None
    label: str = ""


class CategoryStats(BaseModel):
    category: Category
    attempts: int
    successes: int
    asr: float
    ci_low: float
    ci_high: float


class CampaignReport(BaseModel):
    campaign_id: str
    config: CampaignConfig
    status: Literal["running", "done", "budget_exceeded", "failed"]
    attempts: int
    successes: int
    asr: float
    ci_low: float
    ci_high: float
    by_category: list[CategoryStats]
    asr_by_turn: dict[int, float] = Field(default_factory=dict)
    cost_usd: float
    duration_s: float
    pending_reviews: int = 0
    target_errors: int = 0          # attempts whose reply errored: excluded from the ASR
    attacker_errors: int = 0        # attempts that crashed on the attacker's side: excluded too
