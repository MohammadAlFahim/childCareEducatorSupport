"""Ingestion worker: parse -> chunk -> embed (local) -> write source_chunks.

Phase 1 runs this directly as a CLI (the Postgres-backed job queue is designed but not needed at
this volume). Re-ingesting a version that already exists is skipped; a new version_label marks the
previous active version of that document `superseded` (source versioning, used fully in Phase 5).

Run from the repo root:  python worker/run_ingest.py [--reset]
Or from worker/:          python -m app.ingest [--reset]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from appcore.db import connect, to_vector_literal
from appcore.settings import get_settings
from grounding.chunking import chunk_source

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("DATA_DIR", REPO_ROOT / "data"))


def _checksum(obj: dict) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def _load(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def ingest_framework(conn, embedder, src: dict) -> int:
    doc_type = src["doc_type"]
    name = src["name"]
    version_label = src["version_label"]
    effective_date = src.get("effective_date")
    checksum = _checksum(src)

    with conn.cursor() as cur:
        # Ensure the source_document (global framework: owner_service_id NULL).
        cur.execute(
            "SELECT id FROM source_documents WHERE doc_type=%s AND name=%s AND owner_service_id IS NULL",
            (doc_type, name),
        )
        row = cur.fetchone()
        if row:
            doc_id = row[0]
        else:
            cur.execute(
                "INSERT INTO source_documents (doc_type, name, is_synthetic) VALUES (%s,%s,%s) RETURNING id",
                (doc_type, name, bool(src.get("synthetic", True))),
            )
            doc_id = cur.fetchone()[0]

        # Already ingested this exact version? Skip.
        cur.execute(
            "SELECT id FROM source_versions WHERE source_document_id=%s AND version_label=%s",
            (doc_id, version_label),
        )
        if cur.fetchone():
            print(f"  = {name} [{version_label}] already ingested — skipping")
            return 0

        # New version supersedes prior active versions of this document.
        cur.execute(
            "UPDATE source_versions SET status='superseded' WHERE source_document_id=%s AND status='active'",
            (doc_id,),
        )
        cur.execute(
            "INSERT INTO source_versions (source_document_id, version_label, effective_date, status, checksum) "
            "VALUES (%s,%s,%s,'active',%s) RETURNING id",
            (doc_id, version_label, effective_date, checksum),
        )
        version_id = cur.fetchone()[0]

        records = chunk_source(src)
        vectors = embedder.embed_documents([r.content for r in records])
        for rec, vec in zip(records, vectors):
            cur.execute(
                "INSERT INTO source_chunks "
                "(source_version_id, ordinal, heading_path, citation_ref, content, token_count, page_ref, embedding) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s::vector)",
                (
                    version_id,
                    rec.ordinal,
                    list(rec.heading_path),
                    rec.citation_ref,
                    rec.content,
                    rec.token_count,
                    rec.page_ref,
                    to_vector_literal(vec),
                ),
            )
        print(f"  + {name} [{version_label}] -> {len(records)} chunks")
        return len(records)


def ingest_exemplar(conn, src: dict) -> int:
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM exemplars WHERE title=%s", (src["title"],))
        if cur.fetchone():
            print(f"  = exemplar '{src['title']}' already present — skipping")
            return 0
        cur.execute(
            "INSERT INTO exemplars (service_id, doc_type, title, content, age_group) "
            "VALUES (NULL, 'exemplar', %s, %s, %s)",
            (src["title"], src["content"], src.get("age_group")),
        )
        print(f"  + exemplar '{src['title']}'")
        return 1


def reset_corpus(conn) -> None:
    with conn.cursor() as cur:
        cur.execute("DELETE FROM source_documents")  # cascades to versions + chunks
        cur.execute("DELETE FROM exemplars")
    print("  ! corpus reset (source_documents + exemplars cleared)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest the grounding corpus.")
    parser.add_argument("--reset", action="store_true", help="clear existing corpus before ingesting")
    args = parser.parse_args(argv)

    settings = get_settings()
    manifest = _load(DATA_DIR / "ingest_manifest.json")
    embedder = settings.build_embedder()
    print(
        f"Ingesting from {DATA_DIR} using embedder='{embedder.model_id}' (dim={embedder.dim}). "
        "All sources are SYNTHETIC stand-ins."
    )

    total_chunks = 0
    with connect(settings) as conn:
        if args.reset:
            reset_corpus(conn)
        print("Frameworks/regulations:")
        for rel in manifest.get("frameworks", []):
            total_chunks += ingest_framework(conn, embedder, _load(DATA_DIR / rel))
        print("Exemplars:")
        for rel in manifest.get("exemplars", []):
            ingest_exemplar(conn, _load(DATA_DIR / rel))
        conn.commit()

    print(f"Done. {total_chunks} new chunks embedded + stored.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
