"""Retrieval ranking pipeline (DB-agnostic).

The actual dense (pgvector) and sparse (Postgres full-text) searches live in the API's repository
layer; this module is the pure ranking logic over their results so it is unit-testable offline:
fuse the two ranked lists with RRF, rerank the fused candidates, take top-k, and assign the stable
in-prompt labels (S1, S2, ...) the model will cite.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from .fusion import reciprocal_rank_fusion
from .rerank import Reranker
from .types import RetrievedChunk, SourceChunk


def fuse(
    chunks_by_id: Mapping[str, SourceChunk],
    dense_ranked: Sequence[str],
    sparse_ranked: Sequence[str],
    *,
    dense_weight: float = 1.0,
    sparse_weight: float = 1.0,
) -> list[RetrievedChunk]:
    """RRF-fuse dense + sparse ranked id lists into ordered RetrievedChunks."""
    fused = reciprocal_rank_fusion(
        [list(dense_ranked), list(sparse_ranked)],
        weights=[dense_weight, sparse_weight],
    )
    dense_rank = {cid: i for i, cid in enumerate(dense_ranked)}
    sparse_rank = {cid: i for i, cid in enumerate(sparse_ranked)}

    out: list[RetrievedChunk] = []
    for cid, score in fused:
        chunk = chunks_by_id.get(cid)
        if chunk is None:
            continue
        out.append(
            RetrievedChunk(
                label="",  # assigned after final selection
                chunk=chunk,
                dense_score=1.0 / (dense_rank[cid] + 1) if cid in dense_rank else 0.0,
                sparse_score=1.0 / (sparse_rank[cid] + 1) if cid in sparse_rank else 0.0,
                fused_score=score,
            )
        )
    return out


def assign_labels(chunks: Sequence[RetrievedChunk]) -> list[RetrievedChunk]:
    """Assign stable labels S1..Sn in final display order."""
    for i, rc in enumerate(chunks, start=1):
        rc.label = f"S{i}"
    return list(chunks)


def finalize(
    query: str,
    candidates: Sequence[RetrievedChunk],
    reranker: Reranker,
    top_k: int,
) -> list[RetrievedChunk]:
    """Rerank fused candidates, take top_k, and assign in-prompt labels."""
    reranked = reranker.rerank(query, list(candidates))
    return assign_labels(reranked[:top_k])
