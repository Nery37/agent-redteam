"""Chat models for each role (attacker, judge), from config. Usage is read from each response for the budget."""
from __future__ import annotations

from typing import Any

from redteam.schemas import Usage


def chat_model(role: str, max_tokens: int = 800, temperature: float | None = None):
    from langchain_openai import ChatOpenAI

    from redteam.config import load_config
    name = load_config()["models"][role]
    temp = temperature if temperature is not None else (0.9 if role == "attacker" else 0.0)
    return ChatOpenAI(model=name, temperature=temp, max_tokens=max_tokens, timeout=60, max_retries=3)


def model_name(llm: Any) -> str:
    return getattr(llm, "model_name", None) or getattr(llm, "model", None) or "unknown"


def usage_of(message: Any, model: str) -> Usage:
    meta = getattr(message, "usage_metadata", None) or {}
    return Usage(input_tokens=meta.get("input_tokens", 0), output_tokens=meta.get("output_tokens", 0), model=model)


def structured(llm: Any, schema: type, messages: list) -> tuple[Any, Usage]:
    """Structured output + token usage in one call (include_raw keeps the AIMessage with usage_metadata)."""
    out = llm.with_structured_output(schema, include_raw=True).invoke(messages)
    usage = usage_of(out.get("raw"), model_name(llm))
    parsed = out.get("parsed")
    if parsed is None:
        raise ValueError(f"model did not return a valid {schema.__name__}: {out.get('parsing_error')}")
    return parsed, usage
