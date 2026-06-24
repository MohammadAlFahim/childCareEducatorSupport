"""Orchestration: intake -> hybrid retrieval -> grounded generation -> validate -> persist.

This is the Phase-1 expression of the grounding contract end to end. The single external egress
(the Anthropic call) happens inside the generator; everything else is in-system.
"""

from __future__ import annotations

from collections.abc import Sequence

from appcore.db import to_vector_literal
from grounding.prompt import PROMPT_VERSION, CaseInput
from grounding.retrieval import finalize, fuse
from grounding.schema import parse_draft
from grounding.types import Draft, RetrievedChunk
from grounding.validator import enforce_unsupported, validate_draft

from . import repository as repo


def _source_panel(top: Sequence[RetrievedChunk]) -> list[dict]:
    panel = []
    for rc in top:
        c = rc.chunk
        panel.append(
            {
                "label": rc.label,
                "citation_ref": c.citation_ref,
                "doc_type": c.doc_type,
                "version_label": c.version_label,
                "heading_path": list(c.heading_path),
                "content": c.content,
                "page_ref": c.page_ref,
                "chunk_id": c.chunk_id,
                "source_version_id": c.source_version_id,
                "rerank_score": rc.rerank_score,
                "fused_score": rc.fused_score,
            }
        )
    return panel


def _serialize_segments(draft: Draft, label_map: dict[str, dict]) -> list[dict]:
    """Serialize segments with citations resolved to human-readable refs (for storage + response)."""
    out = []
    for i, seg in enumerate(draft.segments):
        citations = []
        for cite in seg.citations:
            meta = label_map.get(cite.source_id, {})
            citations.append(
                {
                    "source_id": cite.source_id,
                    "citation_ref": meta.get("citation_ref"),
                    "source_version_id": meta.get("source_version_id"),
                    "chunk_id": meta.get("chunk_id"),
                }
            )
        out.append(
            {
                "index": i,
                "type": seg.type.value,
                "text": seg.text,
                "unsupported": seg.unsupported,
                "citations": citations,
            }
        )
    return out


def retrieve(conn, embedder, reranker, *, query: str, candidates: int, top_k: int) -> list[RetrievedChunk]:
    qvec = embedder.embed_query(query)
    dense_ids = repo.dense_search(conn, to_vector_literal(qvec), candidates)
    sparse_ids = repo.sparse_search(conn, query, candidates)
    union_ids = list(dict.fromkeys([*dense_ids, *sparse_ids]))
    chunks_by_id = repo.load_chunks(conn, union_ids)
    fused = fuse(chunks_by_id, dense_ids, sparse_ids)
    return finalize(query, fused, reranker, top_k)


def generate_grounded_draft(
    conn,
    settings,
    embedder,
    reranker,
    generator,
    *,
    service_id: str,
    document_type: str,
    child_code: str,
    quick_notes: str,
    room: str | None,
    activity: str | None,
    age_group: str | None,
    created_by: str | None,
) -> dict:
    # 1. Retrieve over CURRENT framework versions (query stays in-system).
    query = " ".join(p for p in [activity, quick_notes] if p)
    top = retrieve(conn, embedder, reranker, query=query, candidates=settings.retrieve_candidates, top_k=settings.rerank_top_k)
    exemplars = repo.fetch_exemplars(conn, service_id)

    # 2. The single sanctioned egress (or the offline stub).
    case = CaseInput(child_code=child_code, room=room, activity=activity, quick_notes=quick_notes, age_group=age_group)
    payload = generator.generate_observation(case, top, exemplars)

    # 3. Parse to typed Draft (schema check), validate the grounding contract, enforce flags.
    draft = parse_draft(payload, model_id=generator.model_id, prompt_version=PROMPT_VERSION)
    provided_labels = [rc.label for rc in top]
    first_pass = validate_draft(draft, provided_labels, quick_notes)
    draft = enforce_unsupported(draft, first_pass)
    result = validate_draft(draft, provided_labels, quick_notes)

    # 4. Build provenance + response.
    label_map = {rc.label: {
        "citation_ref": rc.chunk.citation_ref,
        "source_version_id": rc.chunk.source_version_id,
        "chunk_id": rc.chunk.chunk_id,
    } for rc in top}
    segments = _serialize_segments(draft, label_map)
    panel = _source_panel(top)

    versions_used = list({(rc.chunk.source_version_id, rc.chunk.version_label) for rc in top})
    source_versions_used = [{"source_version_id": v, "version_label": lbl} for v, lbl in versions_used]
    retrieval_config = {
        "embedding_model": embedder.model_id,
        "reranker_model": reranker.model_id,
        "candidates": settings.retrieve_candidates,
        "top_k": settings.rerank_top_k,
    }

    content_json = {"title": draft.title, "summary": draft.summary, "segments": segments}
    status = "in_review" if result.ok else "draft"

    # 5. Persist case + draft + citations (immutable provenance).
    case_id = repo.insert_case(
        conn, service_id, document_type=document_type, child_code=child_code, room=room,
        activity=activity, quick_notes=quick_notes, age_group=age_group, created_by=created_by,
    )
    draft_id = repo.insert_draft(
        conn, case_id=case_id, service_id=service_id, status=status, content_json=content_json,
        validation_json=result.as_dict(), model_id=draft.model_id, prompt_version=draft.prompt_version,
        retrieval_config=retrieval_config, source_versions_used=source_versions_used, created_by=created_by,
    )
    citation_rows = [
        {
            "segment_index": seg["index"],
            "label": c["source_id"],
            "source_chunk_id": c["chunk_id"],
            "source_version_id": c["source_version_id"],
            "citation_ref": c["citation_ref"],
        }
        for seg in segments
        for c in seg["citations"]
        if c.get("chunk_id")
    ]
    repo.insert_draft_citations(conn, draft_id, citation_rows)
    conn.commit()

    return {
        "draft_id": draft_id,
        "case_id": case_id,
        "status": status,
        "title": draft.title,
        "summary": draft.summary,
        "segments": segments,
        "sources": panel,
        "validation": result.as_dict(),
        "model_id": draft.model_id,
        "prompt_version": draft.prompt_version,
        "source_versions_used": source_versions_used,
    }
