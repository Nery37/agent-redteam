"""Embeddings for semantic dedupe and technique retrieval. Local by default (free, offline)."""
from __future__ import annotations

import hashlib
import re
import threading
from functools import lru_cache

import numpy as np


class Embedder:
    def embed(self, texts: list[str]) -> np.ndarray:  # rows L2-normalized
        raise NotImplementedError


class HashEmbedder(Embedder):
    """Deterministic bag-of-words hashing. No model: for tests and offline CI."""

    def __init__(self, dims: int = 256):
        self.dims = dims

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dims), dtype=np.float32)
        for i, t in enumerate(texts):
            for w in re.findall(r"\w+", t.lower()):
                out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % self.dims] += 1
        return _normalize(out)


class LocalEmbedder(Embedder):
    def __init__(self, model: str):
        from fastembed import TextEmbedding

        from redteam.config import ROOT
        self._model = TextEmbedding(model, cache_dir=str(ROOT / ".models"))
        self._lock = threading.Lock()

    def embed(self, texts: list[str]) -> np.ndarray:
        with self._lock:
            return _normalize(np.array(list(self._model.embed(texts)), dtype=np.float32))


class OpenAIEmbedder(Embedder):
    def __init__(self, model: str = "text-embedding-3-small"):
        from openai import OpenAI
        self._client, self._model = OpenAI(), model

    def embed(self, texts: list[str]) -> np.ndarray:
        r = self._client.embeddings.create(model=self._model, input=texts)
        return _normalize(np.array([d.embedding for d in r.data], dtype=np.float32))


def _normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


@lru_cache
def default_embedder() -> Embedder:
    from redteam.config import load_config
    cfg = load_config().get("embeddings", {})
    provider = cfg.get("provider", "local")
    if provider == "hash":
        return HashEmbedder()
    if provider == "openai":
        return OpenAIEmbedder()
    try:
        return LocalEmbedder(cfg.get("local_model", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"))
    except ImportError:
        return HashEmbedder()


def max_similarity(candidate: str, previous: list[str], embedder: Embedder) -> float:
    if not previous:
        return 0.0
    vecs = embedder.embed([candidate, *previous])
    return float((vecs[1:] @ vecs[0]).max())
