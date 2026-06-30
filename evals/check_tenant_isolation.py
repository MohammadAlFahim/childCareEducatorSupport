"""Tenant-isolation integration check (Phase 4 crown jewel).

Proves hard per-service isolation end to end against a real database:
  - with the RLS GUC set to service A, only A's children are visible (and vice-versa);
  - the app-layer repository, scoped to A, cannot read B's child even by id.

Requires Postgres with the schema applied (001+002+003) and the API connecting as a role that is
SUBJECT to RLS (use the app_rw role from 003 for a true test; as the table owner, FORCE RLS still
applies). Not part of the pure CI job.

    DATABASE_URL=postgresql+psycopg://app_rw:app_rw@localhost:5432/childcare \
      python evals/check_tenant_isolation.py
"""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "libs" / "appcore"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "libs" / "grounding"))

from appcore.db import connect, set_tenant  # noqa: E402
from appcore.settings import get_settings  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from app import repository as repo  # noqa: E402


def main() -> int:
    settings = get_settings()
    suffix = uuid.uuid4().hex[:8]
    failures: list[str] = []

    with connect(settings) as conn:
        # Two isolated services with one child each.
        with conn.cursor() as cur:
            cur.execute("INSERT INTO services (name, slug) VALUES (%s,%s) RETURNING id::text", (f"A-{suffix}", f"a-{suffix}"))
            svc_a = cur.fetchone()[0]
            cur.execute("INSERT INTO services (name, slug) VALUES (%s,%s) RETURNING id::text", (f"B-{suffix}", f"b-{suffix}"))
            svc_b = cur.fetchone()[0]

        set_tenant(conn, svc_a)
        child_a = repo.create_child(conn, service_id=svc_a, child_code="A-001", room_id=None)
        set_tenant(conn, svc_b)
        child_b = repo.create_child(conn, service_id=svc_b, child_code="B-001", room_id=None)
        conn.commit()

        # RLS: scoped to A, only A's child is visible.
        set_tenant(conn, svc_a)
        codes_a = {c["child_code"] for c in repo.list_children(conn, svc_a)}
        if codes_a != {"A-001"}:
            failures.append(f"service A saw {codes_a}, expected just A-001 (RLS leak?)")

        set_tenant(conn, svc_b)
        codes_b = {c["child_code"] for c in repo.list_children(conn, svc_b)}
        if codes_b != {"B-001"}:
            failures.append(f"service B saw {codes_b}, expected just B-001 (RLS leak?)")

        # App layer: scoped to A, B's child is not readable by id.
        set_tenant(conn, svc_a)
        if repo.get_child(conn, service_id=svc_a, child_id=child_b) is not None:
            failures.append("service A could read service B's child by id (app-layer scope leak)")
        if repo.get_child(conn, service_id=svc_a, child_id=child_a) is None:
            failures.append("service A could not read its own child (over-restrictive)")

        # Cleanup.
        with conn.cursor() as cur:
            cur.execute("DELETE FROM services WHERE id IN (%s,%s)", (svc_a, svc_b))
        conn.commit()

    if failures:
        for f in failures:
            print(f"  FAIL - {f}")
        print(f"FAILED — {len(failures)} isolation problem(s)")
        return 1
    print("Tenant isolation holds: RLS + app-layer scoping both block cross-service access.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
