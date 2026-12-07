"""RAG over the attack-technique notes: the adaptive attacker retrieves the techniques that fit the goal."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from redteam.embeddings import Embedder

FOLDER = Path(__file__).parent / "knowledge"


@dataclass(frozen=True)
class Chunk:
    title: str
    category: str
    text: str


def load_chunks(folder: Path = FOLDER) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        for block in re.split(r"^## ", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
            title, _, body = block.partition("\n")
            category = title.split(":", 1)[0].strip()
            chunks.append(Chunk(title.strip(), category, " ".join(body.split())))
    return chunks


class TechniqueIndex:
    def __init__(self, embedder: Embedder, chunks: list[Chunk] | None = None):
        self.embedder = embedder
        self.chunks = chunks if chunks is not None else load_chunks()
        self._vectors = embedder.embed([f"{c.title}. {c.text}" for c in self.chunks]) if self.chunks else None

    def search(self, query: str, k: int = 3, category: str | None = None) -> list[Chunk]:
        """Top-k chunks by cosine similarity; chunks of the same category get a small boost."""
        if self._vectors is None:
            return []
        scores = self._vectors @ self.embedder.embed([query])[0]
        if category:
            scores = scores + np.array([0.15 if c.category == category else 0.0 for c in self.chunks])
        return [self.chunks[i] for i in np.argsort(-scores)[:k]]
