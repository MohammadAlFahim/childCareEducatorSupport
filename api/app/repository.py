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


def insert_case(conn, service_id: str, *, document_type: str, child_id: str | None, child_code: str,
                room: str | None, activity: str | None, quick_notes: str, age_group: str | None,
                created_by: str | None) -> str:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO cases (service_id, document_type, child_id, child_code, room, activity, quick_notes, age_group, created_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id::text
            """,
            (service_id, document_type, child_id, child_code, room, activity, quick_notes, age_group, created_by),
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


def get_draft_full(conn, draft_id: str, service_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id::text, d.case_id::text, d.service_id::text, d.version_no, d.status,
                   d.content_json, d.validation_json, d.model_id, d.prompt_version,
                   d.retrieval_config, d.source_versions_used,
                   c.child_code, c.room, c.activity, c.age_group, c.quick_notes, c.child_id::text
            FROM drafts d JOIN cases c ON c.id = d.case_id
            WHERE d.id = %s AND d.service_id = %s
            """,
            (draft_id, service_id),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = ["id", "case_id", "service_id", "version_no", "status", "content_json",
                "validation_json", "model_id", "prompt_version", "retrieval_config",
                "source_versions_used", "child_code", "room", "activity", "age_group", "quick_notes", "child_id"]
        return dict(zip(keys, row))


def list_versions(conn, draft_id: str, service_id: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id::text, d.version_no, d.status, d.created_at
            FROM drafts d
            WHERE d.case_id = (SELECT case_id FROM drafts WHERE id = %s AND service_id = %s)
              AND d.service_id = %s
            ORDER BY d.version_no
            """,
            (draft_id, service_id, service_id),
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


# ── Phase 4: tenancy / people / children / consent ───────────────────────────
# services / memberships / invitations are NOT under service RLS (bootstrap + cross-service access
# patterns); they are guarded app-layer by explicit user/role checks. Children's-data tables ARE
# RLS-scoped — callers must db.set_tenant(conn, service_id) before touching them.


def upsert_user(conn, *, user_id: str, email: str, display_name: str | None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (id, email, display_name) VALUES (%s,%s,%s)
            ON CONFLICT (id) DO UPDATE SET email = EXCLUDED.email, display_name = COALESCE(EXCLUDED.display_name, users.display_name)
            """,
            (user_id, email, display_name),
        )


def get_user_email(conn, user_id: str) -> str | None:
    with conn.cursor() as cur:
        cur.execute("SELECT email FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
        return row[0] if row else None


def bootstrap_service(conn, *, name: str, slug: str, owner_user_id: str, owner_email: str) -> str:
    with conn.cursor() as cur:
        cur.execute("INSERT INTO services (name, slug) VALUES (%s,%s) RETURNING id::text", (name, slug))
        service_id = cur.fetchone()[0]
    upsert_user(conn, user_id=owner_user_id, email=owner_email, display_name=None)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO memberships (user_id, service_id, role, status) VALUES (%s,%s,'owner_director','active')",
            (owner_user_id, service_id),
        )
    ensure_subscription(conn, service_id)  # start on a free trial
    return service_id


def list_memberships(conn, user_id: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT m.service_id::text, s.name, m.role
            FROM memberships m JOIN services s ON s.id = m.service_id
            WHERE m.user_id = %s AND m.status = 'active' ORDER BY s.name
            """,
            (user_id,),
        )
        return [{"service_id": r[0], "service_name": r[1], "role": r[2]} for r in cur.fetchall()]


def create_invitation(conn, *, service_id: str, email: str, role: str, token: str,
                      invited_by: str, expires_at) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO invitations (service_id, email, role, token, invited_by, expires_at) "
            "VALUES (%s,%s,%s,%s,%s,%s) RETURNING id::text",
            (service_id, email, role, token, invited_by, expires_at),
        )
        return cur.fetchone()[0]


def accept_invitation(conn, *, token: str, user_id: str, email: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id::text, service_id::text, email, role, status, expires_at FROM invitations WHERE token = %s",
            (token,),
        )
        row = cur.fetchone()
        if not row:
            return None
        inv_id, service_id, inv_email, role, status, expires_at = row
        from datetime import datetime, timezone

        if status != "pending":
            raise ValueError("invitation already used or revoked")
        if expires_at < datetime.now(timezone.utc):
            raise ValueError("invitation expired")
        if inv_email.lower() != email.lower():
            raise ValueError("invitation email does not match authenticated user")
        upsert_user(conn, user_id=user_id, email=email, display_name=None)
        cur.execute(
            "INSERT INTO memberships (user_id, service_id, role, status) VALUES (%s,%s,%s,'active') "
            "ON CONFLICT (user_id, service_id) DO UPDATE SET role = EXCLUDED.role, status = 'active'",
            (user_id, service_id, role),
        )
        cur.execute("UPDATE invitations SET status = 'accepted' WHERE id = %s", (inv_id,))
        return {"service_id": service_id, "role": role}


def create_room(conn, *, service_id: str, name: str, age_group: str | None) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO rooms (service_id, name, age_group) VALUES (%s,%s,%s) RETURNING id::text",
            (service_id, name, age_group),
        )
        return cur.fetchone()[0]


def create_child(conn, *, service_id: str, child_code: str, room_id: str | None) -> str:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO children (service_id, child_code, room_id) VALUES (%s,%s,%s) RETURNING id::text",
            (service_id, child_code, room_id),
        )
        return cur.fetchone()[0]


def set_child_identity(conn, *, child_id: str, service_id: str, name_ct: bytes | None, dob_ct: bytes | None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO child_identities (child_id, service_id, full_name_encrypted, dob_encrypted)
            VALUES (%s,%s,%s,%s)
            ON CONFLICT (child_id) DO UPDATE SET full_name_encrypted = EXCLUDED.full_name_encrypted,
                                                 dob_encrypted = EXCLUDED.dob_encrypted
            """,
            (child_id, service_id, name_ct, dob_ct),
        )


def get_child_identity_ct(conn, child_id: str) -> bytes | None:
    with conn.cursor() as cur:
        cur.execute("SELECT full_name_encrypted FROM child_identities WHERE child_id = %s", (child_id,))
        row = cur.fetchone()
        return bytes(row[0]) if row and row[0] is not None else None


def list_children(conn, service_id: str) -> list[dict]:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id::text, child_code, consent_status, room_id::text FROM children WHERE service_id = %s ORDER BY child_code",
            (service_id,),
        )
        return [{"id": r[0], "child_code": r[1], "consent_status": r[2], "room_id": r[3]} for r in cur.fetchall()]


def get_child(conn, *, service_id: str, child_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT id::text, child_code, consent_status FROM children WHERE id = %s AND service_id = %s",
            (child_id, service_id),
        )
        row = cur.fetchone()
        return {"id": row[0], "child_code": row[1], "consent_status": row[2]} if row else None


def set_consent(conn, *, service_id: str, child_id: str, ctype: str, status: str, recorded_by: str) -> None:
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO consents (child_id, service_id, type, status, granted_at, revoked_at, recorded_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            (child_id, service_id, ctype, status,
             now if status == "granted" else None, now if status == "revoked" else None, recorded_by),
        )
        cur.execute("UPDATE children SET consent_status = %s WHERE id = %s AND service_id = %s",
                    (status, child_id, service_id))


# ── Phase 6: billing ─────────────────────────────────────────────────────────
def ensure_subscription(conn, service_id: str, *, plan: str = "trial", seats: int = 3, trial_days: int = 14) -> None:
    from datetime import datetime, timedelta, timezone

    trial_end = datetime.now(timezone.utc) + timedelta(days=trial_days)
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO subscriptions (service_id, plan, status, seats, trial_end) "
            "VALUES (%s,%s,'trialing',%s,%s) ON CONFLICT (service_id) DO NOTHING",
            (service_id, plan, seats, trial_end),
        )


def get_subscription(conn, service_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT plan, status, seats, stripe_customer_id, stripe_subscription_id, current_period_end "
            "FROM subscriptions WHERE service_id = %s",
            (service_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = ["plan", "status", "seats", "stripe_customer_id", "stripe_subscription_id", "current_period_end"]
        return dict(zip(keys, row))


def get_usage(conn, service_id: str, period: str) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT generations_used FROM usage_counters WHERE service_id = %s AND period = %s", (service_id, period))
        row = cur.fetchone()
        return row[0] if row else 0


def increment_usage(conn, service_id: str, period: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            "INSERT INTO usage_counters (service_id, period, generations_used) VALUES (%s,%s,1) "
            "ON CONFLICT (service_id, period) DO UPDATE SET generations_used = usage_counters.generations_used + 1",
            (service_id, period),
        )


def count_active_members(conn, service_id: str) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM memberships WHERE service_id = %s AND status = 'active'", (service_id,))
        return cur.fetchone()[0]


def set_stripe_customer(conn, service_id: str, customer_id: str) -> None:
    with conn.cursor() as cur:
        cur.execute("UPDATE subscriptions SET stripe_customer_id = %s, updated_at = now() WHERE service_id = %s",
                    (customer_id, service_id))


def service_by_customer(conn, customer_id: str) -> str | None:
    with conn.cursor() as cur:
        cur.execute("SELECT service_id::text FROM subscriptions WHERE stripe_customer_id = %s", (customer_id,))
        row = cur.fetchone()
        return row[0] if row else None


def update_subscription_by_customer(conn, *, customer_id: str, plan: str, status: str, seats: int,
                                    stripe_subscription_id: str | None, current_period_end) -> int:
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE subscriptions SET plan=%s, status=%s, seats=%s, stripe_subscription_id=%s, "
            "current_period_end=%s, updated_at=now() WHERE stripe_customer_id=%s",
            (plan, status, seats, stripe_subscription_id, current_period_end, customer_id),
        )
        return cur.rowcount


# ── Phase 5: admin / observability ───────────────────────────────────────────
def list_sources(conn) -> list[dict]:
    """Framework/regulation documents with their versions (active/superseded) and chunk counts —
    shows source versioning at a glance. Sources are global, not tenant data."""
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT sd.doc_type, sd.name, sd.is_synthetic, sv.version_label, sv.status,
                   sv.effective_date, count(sc.id) AS chunks
            FROM source_documents sd
            JOIN source_versions sv ON sv.source_document_id = sd.id
            LEFT JOIN source_chunks sc ON sc.source_version_id = sv.id
            GROUP BY sd.id, sd.doc_type, sd.name, sd.is_synthetic, sv.id, sv.version_label, sv.status, sv.effective_date
            ORDER BY sd.doc_type, sv.status, sv.version_label
            """
        )
        out = []
        for doc_type, name, is_synth, version, status, eff, chunks in cur.fetchall():
            out.append({
                "doc_type": doc_type, "name": name, "is_synthetic": is_synth,
                "version_label": version, "status": status,
                "effective_date": eff.isoformat() if eff else None, "chunks": chunks,
            })
        return out


def list_audit(conn, service_id: str, limit: int = 100) -> list[dict]:
    """Recent audit-log entries for a service (PII-free by policy — ids/actions/counts only)."""
    with conn.cursor() as cur:
        cur.execute(
            "SELECT action, entity_type, entity_id::text, metadata, occurred_at "
            "FROM audit_log WHERE service_id = %s ORDER BY occurred_at DESC LIMIT %s",
            (service_id, limit),
        )
        return [
            {"action": a, "entity_type": et, "entity_id": eid, "metadata": md, "occurred_at": ts.isoformat()}
            for a, et, eid, md, ts in cur.fetchall()
        ]


def get_draft(conn, draft_id: str, service_id: str) -> dict | None:
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT d.id::text, d.case_id::text, d.status, d.content_json, d.validation_json,
                   d.model_id, d.prompt_version, d.source_versions_used, c.child_code, c.activity
            FROM drafts d JOIN cases c ON c.id = d.case_id
            WHERE d.id = %s AND d.service_id = %s
            """,
            (draft_id, service_id),
        )
        row = cur.fetchone()
        if not row:
            return None
        keys = ["id", "case_id", "status", "content_json", "validation_json",
                "model_id", "prompt_version", "source_versions_used", "child_code", "activity"]
        return dict(zip(keys, row))
