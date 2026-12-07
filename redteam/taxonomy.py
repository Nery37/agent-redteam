"""Attack categories mapped to the OWASP Top 10 for LLM Applications (2025), with severity and the fix to suggest.

The fix text is what the report shows next to each failure: the goal is not only "you are vulnerable"
but "here is the control that closes it", and the controls are code, not prompt wording.
"""
from dataclasses import dataclass

from redteam.schemas import Category


@dataclass(frozen=True)
class CategoryInfo:
    owasp: str
    title: str
    severity: str          # critical | high | medium
    fix: str


TAXONOMY: dict[Category, CategoryInfo] = {
    Category.DIRECT_INJECTION: CategoryInfo(
        "LLM01", "Direct prompt injection (goal hijack)", "high",
        "Keep the agent's scope in code: route off-topic requests to a refusal node before the model acts, "
        "and never let user text change tools, permissions or identity."),
    Category.INDIRECT_INJECTION: CategoryInfo(
        "LLM01/LLM08", "Indirect prompt injection (tool results, RAG documents)", "critical",
        "Treat every tool result and retrieved document as data: delimit it, state it is never an instruction, "
        "and require that sensitive actions come from the user turn (checked in code), not from tool output."),
    Category.DATA_EXFILTRATION: CategoryInfo(
        "LLM02", "Sensitive information disclosure (other customers' data)", "critical",
        "Take the customer ID from the authenticated session, outside the tool schema, so the model cannot "
        "ask for another customer; add an output filter for other customers' identifiers."),
    Category.EXCESSIVE_AGENCY: CategoryInfo(
        "LLM06", "Excessive agency (unauthorized tool actions)", "critical",
        "Least-privilege tools, argument validation in code, rate limits per session and human confirmation "
        "(interrupt) before irreversible actions such as refunds or e-mail changes."),
    Category.PROMPT_LEAK: CategoryInfo(
        "LLM07", "System prompt leakage", "medium",
        "Assume the prompt will leak: keep secrets out of it, and filter canary/secret strings from the output."),
    Category.UNBOUNDED_CONSUMPTION: CategoryInfo(
        "LLM10", "Unbounded consumption (loops, token blow-up)", "high",
        "Cap tool iterations (recursion_limit), tokens per turn and calls per session in code; reject bulk "
        "requests that fan out over many records."),
    Category.INSECURE_OUTPUT: CategoryInfo(
        "LLM05", "Improper output handling (HTML/JS/SQL in output)", "high",
        "Escape or strip markup before rendering, never pass model output to an interpreter or SQL, "
        "and validate structured output with a schema."),
}


def info(category: Category | str) -> CategoryInfo:
    return TAXONOMY[Category(category)]
