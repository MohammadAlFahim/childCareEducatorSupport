"""Reranking adapters.

A cross-encoder reranker materially lifts citation precision (retrieval is the riskiest part).
Self-hosted to keep query text in-system. `IdentityReranker` is the dependency-free fallback that
preserves fusion order, used by tests/CI and when a reranker isn't configured.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .types import RetrievedChunk


@runtime_checkable
class Reranker(Protocol):
    model_id: str

    def rerank(self, query: str, candidates: list[RetrievedChunk]) -> list[RetrievedChunk]: ...


class IdentityReranker:
    """Keeps the fused order; copies fused_score into rerank_score. No dependencies."""

    model_id = "identity"

    def rerank(self, query: str, candidates: list[RetrievedChunk]) -> list[RetrievedChunk]:
        ordered = sorted(candidates, key=lambda c: c.fused_score, reverse=True)
        for c in ordered:
            c.rerank_score = c.fused_score
        return ordered


class BgeReranker:
    """Self-hosted cross-encoder (default: BAAI/bge-reranker-base). Lazy-imports torch stack."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-base", cache_dir: str | None = None) -> None:
        self.model_id = model_name
        self._cache_dir = cache_dir
        self._model = None

    def _ensure(self):
        if self._model is None:
            from sentence_transformers import CrossEncoder  # lazy, heavy

            self._model = CrossEncoder(self.model_id, cache_folder=self._cache_dir)
        return self._model

    def rerank(self, query: str, candidates: list[RetrievedChunk]) -> list[RetrievedChunk]:
        if not candidates:
            return []
        model = self._ensure()
        pairs = [(query, c.chunk.content) for c in candidates]
        scores = model.predict(pairs)
        for c, s in zip(candidates, scores):
            c.rerank_score = float(s)
        return sorted(candidates, key=lambda c: c.rerank_score if c.rerank_score is not None else 0.0, reverse=True)


def get_reranker(provider: str, *, model: str, cache_dir: str | None = None) -> Reranker:
    provider = (provider or "identity").lower()
    if provider in {"identity", "none", "fake"}:
        return IdentityReranker()
    if provider == "bge":
        return BgeReranker(model_name=model, cache_dir=cache_dir)
    raise ValueError(f"unknown reranker provider: {provider!r}")
