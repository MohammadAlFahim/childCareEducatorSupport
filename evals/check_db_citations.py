"""Persistence-layer integrity check (Phase 3, check (a) at rest).

Asserts that every persisted citation resolves to a REAL chunk/version — i.e. no draft in the
database references a source_chunk or source_version that doesn't exist. Complements the offline
harness, which checks generation-time behaviour.

Requires a running database (DATABASE_URL). Not part of the pure CI job; run it against an
environment that has drafts:

    python evals/check_db_citations.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "libs" / "appcore"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "libs" / "grounding"))

from appcore.db import connect  # noqa: E402
from appcore.settings import get_settings  # noqa: E402


def main() -> int:
    settings = get_settings()
    problems: list[str] = []
    with connect(settings) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM drafts")
        n_drafts = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM draft_citations")
        n_citations = cur.fetchone()[0]

        # Dangling chunk references.
        cur.execute(
            """
            SELECT dc.id::text, dc.draft_id::text, dc.label
            FROM draft_citations dc
            LEFT JOIN source_chunks sc ON sc.id = dc.source_chunk_id
            WHERE dc.source_chunk_id IS NOT NULL AND sc.id IS NULL
            """
        )
        for cid, draft_id, label in cur.fetchall():
            problems.append(f"draft {draft_id} citation {label}: source_chunk {cid} does not exist")

        # Dangling version references.
        cur.execute(
            """
            SELECT dc.id::text, dc.draft_id::text, dc.label
            FROM draft_citations dc
            LEFT JOIN source_versions sv ON sv.id = dc.source_version_id
            WHERE dc.source_version_id IS NOT NULL AND sv.id IS NULL
            """
        )
        for cid, draft_id, label in cur.fetchall():
            problems.append(f"draft {draft_id} citation {label}: source_version for {cid} does not exist")

    print(f"Checked {n_citations} persisted citations across {n_drafts} drafts.")
    if problems:
        for p in problems:
            print(f"  FAIL - {p}")
        print(f"FAILED — {len(problems)} dangling citation reference(s)")
        return 1
    print("All persisted citations resolve to real chunks and versions.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
