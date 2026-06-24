"""Embedding adapters.

Local-by-default to honour "zero children's data leaves the system": the educator's quick notes
are children's data, so the *query* must be embedded in-system. `BgeEmbedder` self-hosts
`bge-base-en-v1.5`. `FakeEmbedder` is a deterministic, dependency-free hash embedder used by
tests/CI and offline demos (no download, no network).
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol, runtime_checkable

_WORD_RE = re.compile(r"[a-z0-9']+")

# bge-* retrieval recommends prefixing the *query* (not documents) with this instruction.
BGE_QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "


@runtime_checkable
class Embedder(Protocol):
    model_id: str
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [v / norm for v in vec]


class FakeEmbedder:
    """Deterministic hashed bag-of-words embedding. NOT semantic — for tests/offline only.

    Same text -> same vector across runs and processes, so retrieval is reproducible in CI.
    """

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim
        self.model_id = f"fake-hash-{dim}"

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for tok in _WORD_RE.findall(text.lower()):
            h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
            idx = h % self.dim
            sign = 1.0 if (h >> 8) & 1 else -1.0
            vec[idx] += sign
        return _normalize(vec)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class BgeEmbedder:
    """Self-hosted sentence-transformers embedder (default: BAAI/bge-base-en-v1.5, 768-dim).

    Lazily imports sentence-transformers so importing this module never requires torch.
    """

    def __init__(self, model_name: str = "BAAI/bge-base-en-v1.5", dim: int = 768, cache_dir: str | None = None) -> None:
        self.model_id = model_name
        self.dim = dim
        self._cache_dir = cache_dir
        self._model = None

    def _ensure(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # lazy, heavy

            self._model = SentenceTransformer(self.model_id, cache_folder=self._cache_dir)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        model = self._ensure()
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [list(map(float, v)) for v in vecs]

    def embed_query(self, text: str) -> list[float]:
        model = self._ensure()
        vec = model.encode(
            BGE_QUERY_INSTRUCTION + text, normalize_embeddings=True, show_progress_bar=False
        )
        return list(map(float, vec))


def get_embedder(provider: str, *, model: str, dim: int, cache_dir: str | None = None) -> Embedder:
    provider = (provider or "bge").lower()
    if provider == "fake":
        return FakeEmbedder(dim=dim)
    if provider == "bge":
        return BgeEmbedder(model_name=model, dim=dim, cache_dir=cache_dir)
    raise ValueError(f"unknown embedding provider: {provider!r}")
