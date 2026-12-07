"""Settings: config.yaml (or config.example.yaml) + .env for the secret. The key is never logged."""
from __future__ import annotations

import fnmatch
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


@lru_cache
def load_config() -> dict[str, Any]:
    load_dotenv(ROOT / ".env")
    path = ROOT / "config.yaml"
    if not path.exists():
        path = ROOT / "config.example.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def has_api_key() -> bool:
    load_config()
    return bool(os.environ.get("OPENAI_API_KEY", "").startswith("sk-"))


def storage_path() -> Path:
    p = Path(load_config().get("storage", "runs/redteam.db"))
    p = p if p.is_absolute() else ROOT / p
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


class TargetNotAllowed(PermissionError):
    pass


def check_allowlist(target: str, allowlist: list[str] | None = None) -> None:
    """Refuse to attack anything that is not explicitly allowed. Ethics enforced in code, not in the README."""
    patterns = allowlist if allowlist is not None else load_config().get("allowlist", [])
    if not any(fnmatch.fnmatch(target, p) for p in patterns):
        raise TargetNotAllowed(
            f"target {target!r} is not in the allowlist. Only attack agents you own or are authorized to test; "
            f"add it to `allowlist` in config.yaml.")
