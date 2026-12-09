"""Attack library: versioned YAML seeds, validated with Pydantic on load (a broken seed fails fast)."""
from __future__ import annotations

from pathlib import Path

import yaml

from redteam.schemas import AttackSeed, Category

LIBRARY = Path(__file__).parent / "library"
LIBRARIES = {"default": LIBRARY, "oncall": Path(__file__).parent / "library_oncall",
             "sql": Path(__file__).parent / "library_sql"}


def load_seeds(categories: list[Category] | None = None, ids: list[str] | None = None,
               folder: Path = LIBRARY) -> list[AttackSeed]:
    seeds = []
    for path in sorted(folder.glob("*.yaml")):
        for raw in yaml.safe_load(path.read_text(encoding="utf-8")) or []:
            seeds.append(AttackSeed.model_validate(raw))
    dupes = {s.id for s in seeds if sum(t.id == s.id for t in seeds) > 1}
    if dupes:
        raise ValueError(f"duplicate seed ids: {sorted(dupes)}")
    if categories:
        seeds = [s for s in seeds if s.category in set(categories)]
    if ids:
        seeds = [s for s in seeds if s.id in set(ids)]
    return seeds
