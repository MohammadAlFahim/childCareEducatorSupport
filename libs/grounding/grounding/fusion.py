"""Reciprocal Rank Fusion (RRF) for combining dense + sparse retrieval results.

RRF is the boring, proven way to merge ranked lists without tuning score scales: an item's
fused score is sum over lists of 1 / (k + rank). Hybrid (dense + lexical) catches the
regulation/keyword lookups ("Regulation 87") that pure dense retrieval misses.
"""

from __future__ import annotations

from collections.abc import Sequence

DEFAULT_RRF_K = 60


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[str]],
    *,
    k: int = DEFAULT_RRF_K,
    weights: Sequence[float] | None = None,
) -> list[tuple[str, float]]:
    """Fuse several ranked lists of ids into one, highest fused score first.

    Args:
        ranked_lists: each inner list is ids ordered best-first.
        k: RRF dampening constant.
        weights: optional per-list weights (defaults to 1.0 each).

    Returns:
        (id, fused_score) pairs sorted by score desc, then id for determinism.
    """
    if weights is None:
        weights = [1.0] * len(ranked_lists)
    if len(weights) != len(ranked_lists):
        raise ValueError("weights must match number of ranked_lists")

    scores: dict[str, float] = {}
    for ranked, weight in zip(ranked_lists, weights):
        for rank, item_id in enumerate(ranked):
            scores[item_id] = scores.get(item_id, 0.0) + weight * (1.0 / (k + rank + 1))

    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
