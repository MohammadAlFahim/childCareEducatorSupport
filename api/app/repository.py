"""Database access for retrieval + draft persistence.

Every query that touches tenant data is scoped by service_id (the Phase-1 default service for
now; Phase 4 adds auth-derived scoping + RLS). Retrieval restricts to `active` source versions so
drafts are always grounded in current frameworks, and pins the exact versions used onto the draft.
"""

from __future__ import annotations

from typing import Any

from grounding.types import SourceChunk

DEFAULT_SERVICE_ID = "00000000-0000-0000-0000-000000000001"


def dense_search(conn, query_vector_literal: str, limit: int) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sc.id::text
            FROM source_chunks sc
            JOIN source_versions sv ON sv.id = sc.source_version_id AND sv.status = 'active'
            WHERE sc.embedding IS NOT NULL
            ORDER BY sc.embedding <=> %s::vector
            LIMIT %s
            """,
            (query_vector_literal, limit),
        )
        return [r[0] for r in cur.fetchall()]


def sparse_search(conn, query: str, limit: int) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sc.id::text
            FROM source_chunks sc
            JOIN source_versions sv ON sv.id = sc.source_version_id AND sv.status = 'active'
            WHERE sc.tsv @@ plainto_tsquery('english', %s)
            ORDER BY ts_rank(sc.tsv, plainto_tsquery('english', %s)) DESC
            LIMIT %s
            """,
            (query, query, limit),
        )
        return [r[0] for r in cur.fetchall()]


def load_chunks(conn, ids: list[str]) -> dict[str, SourceChunk]:
    if not ids:
        return {}
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sc.id::text, sc.source_version_id::text, sd.doc_type, sv.version_label,
                   sc.citation_ref, sc.heading_path, sc.content, sc.page_ref
            FROM source_chunks sc
            JOIN source_versions sv ON sv.id = sc.source_version_id
            JOIN source_documents sd ON sd.id = sv.source_document_id
            WHERE sc.id::text = ANY(%s)
            """,
            (ids,),
        )
        out: dict[str, SourceChunk] = {}
        for row in cur.fetchall():
            cid, sv_id, doc_type, version_label, citation_ref, heading_path, content, page_ref = row
            out[cid] = SourceChunk(
                chunk_id=cid,
                source_version_id=sv_id,
                doc_type=doc_type,
                version_label=version_label,
                citation_ref=citation_ref,
                heading_path=tuple(heading_path or ()),
                content=content,
                page_ref=page_ref,
            )
        return out


def fetch_exemplars(conn, service_id: str, limit: int = 2) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT content FROM exemplars WHERE service_id IS NULL OR service_id = %s "
            "ORDER BY created_at LIMIT %s",
            (service_id, limit),
        )
        return [r[0] for r in cur.fetchall()]


def insert_case(conn, service_id: str, *, document_type: str, child_code: str, room: str | None,
                activity: str | None, quick_notes: str, age_group: str | None, created_by: str | None) -> str:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO cases (service_id, document_type, child_code, room, activity, quick_notes, age_group, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id::text
            """,
            (service_id, document_type, child_code, room, activity, quick_notes, age_group, created_by),
        )
        return cur.fetchone()[0]


def insert_draft(conn, *, case_id: str, service_id: str, status: str, content_json: Any,
                 validation_json: Any, model_id: str | None, prompt_version: str | None,
                 retrieval_config: Any, source_versions_used: Any, created_by: str | None,
                 version_no: int = 1) -> str:
    import json as _json

    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO drafts (case_id, service_id, version_no, status, content_json, validation_json,
                                model_id, prompt_version, retrieval_config, source_versions_used, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id::text
            """,
            (
                case_id, service_id, version_no, status,
                _json.dumps(content_json), _json.dumps(validation_json),
                model_id, prompt_version,
                _json.dumps(retrieval_config), _json.dumps(source_versions_used), created_by,
            ),
        )
        return cur.fetchone()[0]


def get_draft_full(conn, draft_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id::text, d.case_id::text, d.service_id::text, d.version_no, d.status,
                   d.content_json, d.validation_json, d.model_id, d.prompt_version,
                   d.retrieval_config, d.source_versions_used,
                   c.child_code, c.room, c.activity, c.age_group, c.quick_notes
            FROM drafts d JOIN cases c ON c.id = d.case_id
            WHERE d.id = %s
            """,
            (draft_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = ["id", "case_id", "service_id", "version_no", "status", "content_json",
                "validation_json", "model_id", "prompt_version", "retrieval_config",
                "source_versions_used", "child_code", "room", "activity", "age_group", "quick_notes"]
        return dict(zip(keys, row))


def list_versions(conn, draft_id: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id::text, d.version_no, d.status, d.created_at
            FROM drafts d
            WHERE d.case_id = (SELECT case_id FROM drafts WHERE id = %s)
            ORDER BY d.version_no
            """,
            (draft_id,),
        )
        return [
            {"draft_id": r[0], "version_no": r[1], "status": r[2], "created_at": r[3].isoformat()}
            for r in cur.fetchall()
        ]


def update_draft_status(conn, draft_id: str, status: str) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE drafts SET status = %s WHERE id = %s", (status, draft_id))


def insert_audit(conn, *, service_id: str, actor: str | None, action: str, entity_type: str,
                 entity_id: str | None, metadata: Any) -> None:
    import json as _json

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO audit_log (service_id, actor, action, entity_type, entity_id, metadata) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (service_id, actor, action, entity_type, entity_id, _json.dumps(metadata)),
        )


def insert_draft_event(conn, *, draft_id: str, service_id: str, actor: str | None, action: str,
                       segment_index: int | None, detail: Any) -> None:
    import json as _json

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO draft_events (draft_id, service_id, actor, action, segment_index, detail) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (draft_id, service_id, actor, action, segment_index, _json.dumps(detail)),
        )


def insert_export(conn, *, draft_id: str, service_id: str, fmt: str, file_ref: str, checksum: str,
                  attribution: Any, exported_by: str | None) -> str:
    import json as _json

    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO exports (draft_id, service_id, format, file_ref, checksum, attribution_snapshot, exported_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id::text",
            (draft_id, service_id, fmt, file_ref, checksum, _json.dumps(attribution), exported_by),
        )
        return cur.fetchone()[0]


def insert_portfolio_item(conn, *, service_id: str, child_code: str, draft_id: str,
                          export_id: str | None, title: str) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO portfolio_items (service_id, child_code, draft_id, export_id, title) "
            "VALUES (%s,%s,%s,%s,%s) RETURNING id::text",
            (service_id, child_code, draft_id, export_id, title),
        )
        return cur.fetchone()[0]


def insert_draft_citations(conn, draft_id: str, rows: list[dict]) -> None:
    if not rows:
        return
    with conn.cursor() as cur:
        for r in rows:
            cur.execute(
                """
                INSERT INTO draft_citations (draft_id, segment_index, label, source_chunk_id, source_version_id, citation_ref)
                VALUES (%s,%s,%s,%s,%s,%s)
                """,
                (draft_id, r["segment_index"], r["label"], r["source_chunk_id"], r["source_version_id"], r["citation_ref"]),
            )


def get_draft(conn, draft_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id::text, d.case_id::text, d.status, d.content_json, d.validation_json,
                   d.model_id, d.prompt_version, d.source_versions_used, c.child_code, c.activity
            FROM drafts d JOIN cases c ON c.id = d.case_id
            WHERE d.id = %s
            """,
            (draft_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = ["id", "case_id", "status", "content_json", "validation_json",
                "model_id", "prompt_version", "source_versions_used", "child_code", "activity"]
        return dict(zip(keys, row))
