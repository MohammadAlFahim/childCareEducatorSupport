"""Orchestration: intake -> hybrid retrieval -> grounded generation -> validate -> persist.

This is the Phase-1 expression of the grounding contract end to end. The single external egress
(the Anthropic call) happens inside the generator; everything else is in-system.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path

from appcore.db import set_tenant, to_vector_literal
from grounding.lifecycle import accept_flag, apply_edit, can_export, reject_flag
from grounding.prompt import PROMPT_VERSION, CaseInput, retrieval_query
from grounding.retrieval import finalize, fuse
from grounding.schema import parse_draft
from grounding.types import Draft, RetrievedChunk
from grounding.validator import enforce_unsupported, validate_draft

from . import export as export_engine
from . import plans
from . import privacy
from . import repository as repo

# Local export store for Phase 1/2 (object storage / Supabase Storage arrives in Phase 4).
EXPORTS_DIR = Path(__file__).resolve().parents[2] / "_exports"


class ExportGateError(Exception):
    """Raised when a draft is not yet exportable (unresolved errors/flags)."""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__("; ".join(reasons))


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
    child_id: str,
    quick_notes: str,
    room: str | None,
    activity: str | None,
    age_group: str | None,
    created_by: str | None,
    focus: str | None = None,
) -> dict:
    # 0. Tenant scope (RLS backstop) + plan gating + children's-data gates.
    set_tenant(conn, service_id)
    period = plans.current_period()
    sub = repo.get_subscription(conn, service_id) or {}
    entitlement = plans.Entitlement(
        plan=plans.plan_for(sub.get("plan")), status=sub.get("status", "trialing"),
        seats=sub.get("seats", 3), generations_used=repo.get_usage(conn, service_id, period),
    )
    plans.check_can_generate(entitlement)  # raises BillingError -> HTTP 402

    child = repo.get_child(conn, service_id=service_id, child_id=child_id)
    if not child:
        raise LookupError("child not found in this service")
    privacy.assert_consented(child["consent_status"], action="generate an observation")  # parental consent
    child_code = child["child_code"]

    # Pseudonymise before the egress: if an identifying name is on file (encrypted), scrub it from
    # the notes so only the child code can leave the system in the generation call.
    full_name = None
    try:
        ct = repo.get_child_identity_ct(conn, child_id)
        if ct:
            full_name = privacy.decrypt_identity(ct)
    except Exception:
        full_name = None  # encryption not configured / no identity — notes used as-is
    egress_notes = privacy.build_pseudonymous_notes(quick_notes, full_name, child_code)
    case = CaseInput(
        child_code=child_code, room=room, activity=activity, quick_notes=egress_notes,
        age_group=age_group, document_type=document_type, focus=focus,
    )

    # 1. Retrieve over CURRENT framework versions, biased to the doc type (query stays in-system).
    top = retrieve(conn, embedder, reranker, query=retrieval_query(case),
                   candidates=settings.retrieve_candidates, top_k=settings.rerank_top_k)
    exemplars = repo.fetch_exemplars(conn, service_id)

    # 2. The single sanctioned egress (or the offline stub) — pseudonymised payload.
    payload = generator.generate_observation(case, top, exemplars)

    # 3. Parse to typed Draft (schema check), validate the grounding contract + completeness, enforce flags.
    draft = parse_draft(payload, model_id=generator.model_id, prompt_version=PROMPT_VERSION)
    provided_labels = [rc.label for rc in top]
    first_pass = validate_draft(draft, provided_labels, egress_notes, document_type=document_type)
    draft = enforce_unsupported(draft, first_pass)
    result = validate_draft(draft, provided_labels, egress_notes, document_type=document_type)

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

    content_json = {"title": draft.title, "summary": draft.summary, "segments": segments, "sources": panel}
    status = "in_review" if result.ok else "draft"

    # 5. Persist case + draft + citations (immutable provenance).
    case_id = repo.insert_case(
        conn, service_id, document_type=document_type, child_id=child_id, child_code=child_code, room=room,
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
    repo.increment_usage(conn, service_id, period)  # meter the generation against the plan limit
    repo.insert_audit(
        conn, service_id=service_id, actor=created_by, action="draft.created",
        entity_type="draft", entity_id=draft_id,
        metadata={  # PII-free: counts/flags/provenance only
            "segments": len(segments),
            "flags": [i["code"] for i in result.as_dict()["issues"]],
            "model_id": draft.model_id, "prompt_version": draft.prompt_version,
        },
    )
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


def _revalidate(content: dict, notes: str) -> dict:
    """Re-run the grounding contract on edited content."""
    draft = parse_draft(content)
    provided = [s["label"] for s in content.get("sources", [])] or [
        c["source_id"] for seg in content["segments"] for c in seg.get("citations", [])
    ]
    return validate_draft(draft, provided, notes).as_dict()


def review_draft(conn, *, service_id: str, draft_id: str, action: str, segment_index: int | None,
                 new_text: str | None, actor: str | None) -> dict:
    """Apply an educator review action (edit | accept | reject) -> new draft version + audit."""
    set_tenant(conn, service_id)
    load = repo.get_draft_full(conn, draft_id, service_id)
    if not load:
        raise LookupError("draft not found")
    content = load["content_json"]
    segments = content["segments"]

    if action == "edit":
        if segment_index is None or new_text is None:
            raise ValueError("edit requires segment_index and new_text")
        new_segments = apply_edit(segments, segment_index, new_text)
    elif action == "accept":
        new_segments = accept_flag(segments, segment_index)
    elif action == "reject":
        new_segments = reject_flag(segments, segment_index)
    else:
        raise ValueError(f"unknown action {action!r}")

    new_content = {**content, "segments": new_segments}
    validation = _revalidate(new_content, load["quick_notes"])
    ready, _ = can_export(validation, new_segments)
    status = "ready" if ready else "in_review"
    new_version = load["version_no"] + 1

    new_id = repo.insert_draft(
        conn, case_id=load["case_id"], service_id=load["service_id"], status=status,
        content_json=new_content, validation_json=validation, model_id=load["model_id"],
        prompt_version=load["prompt_version"], retrieval_config=load["retrieval_config"],
        source_versions_used=load["source_versions_used"], created_by=actor, version_no=new_version,
    )
    repo.insert_draft_event(conn, draft_id=new_id, service_id=load["service_id"], actor=actor,
                            action=action, segment_index=segment_index, detail={"from_version": load["version_no"]})
    repo.insert_audit(conn, service_id=load["service_id"], actor=actor, action="draft.reviewed",
                      entity_type="draft", entity_id=new_id,
                      metadata={"action": action, "segment_index": segment_index, "version_no": new_version, "ready": ready})
    conn.commit()

    return {
        "draft_id": new_id, "version_no": new_version, "status": status,
        "segments": new_segments, "validation": validation,
        "ready_to_export": ready,
    }


def export_draft(conn, *, service_id: str, draft_id: str, fmt: str, actor: str | None) -> dict:
    """Gate -> render PDF/DOCX -> persist export + portfolio item + audit. fmt: pdf | docx | both."""
    set_tenant(conn, service_id)
    load = repo.get_draft_full(conn, draft_id, service_id)
    if not load:
        raise LookupError("draft not found")
    content = load["content_json"]
    segments = content["segments"]

    ready, reasons = can_export(load["validation_json"], segments)
    if not ready:
        raise ExportGateError(reasons)

    meta = {
        "child_code": load["child_code"], "room": load["room"], "activity": load["activity"],
        "age_group": load["age_group"], "educator": actor, "model_id": load["model_id"],
        "prompt_version": load["prompt_version"], "source_versions_used": load["source_versions_used"],
        "reviewed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "is_synthetic": True,
    }
    doc = {"title": content.get("title"), "summary": content.get("summary"),
           "segments": segments, "sources": content.get("sources", []), "meta": meta}

    EXPORTS_DIR.mkdir(exist_ok=True)
    formats = ["pdf", "docx"] if fmt == "both" else [fmt]
    renderers = {"pdf": export_engine.render_pdf, "docx": export_engine.render_docx}
    produced = []
    first_export_id = None
    for f in formats:
        data = renderers[f](doc)
        checksum = hashlib.sha256(data).hexdigest()
        file_ref = str(EXPORTS_DIR / f"{draft_id}.{f}")
        Path(file_ref).write_bytes(data)
        export_id = repo.insert_export(conn, draft_id=draft_id, service_id=load["service_id"], fmt=f,
                                       file_ref=file_ref, checksum=checksum, attribution=meta, exported_by=actor)
        first_export_id = first_export_id or export_id
        produced.append({"export_id": export_id, "format": f, "file_ref": file_ref, "checksum": checksum})

    portfolio_id = repo.insert_portfolio_item(conn, service_id=load["service_id"], child_code=load["child_code"],
                                              draft_id=draft_id, export_id=first_export_id,
                                              title=content.get("title") or "Learning observation")
    repo.update_draft_status(conn, draft_id, "exported")
    repo.insert_draft_event(conn, draft_id=draft_id, service_id=load["service_id"], actor=actor,
                            action="export", segment_index=None, detail={"formats": formats})
    repo.insert_audit(conn, service_id=load["service_id"], actor=actor, action="draft.exported",
                      entity_type="draft", entity_id=draft_id,
                      metadata={"formats": formats, "checksums": [p["checksum"] for p in produced]})
    conn.commit()

    return {"draft_id": draft_id, "status": "exported", "exports": produced, "portfolio_item_id": portfolio_id}
