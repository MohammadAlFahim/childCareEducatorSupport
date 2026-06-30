"""Thin psycopg helpers. Embeddings are bound as pgvector text literals + explicit ::vector
casts, so we don't depend on the pgvector python adapter and there's no ambiguity about the
vector dimension."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import contextmanager

import psycopg

from .settings import Settings


@contextmanager
def connect(settings: Settings):
    conn = psycopg.connect(settings.psycopg_dsn)
    try:
        yield conn
    finally:
        conn.close()


def to_vector_literal(vec: Sequence[float]) -> str:
    """Render a vector as a pgvector text literal: '[0.1,0.2,...]'. Bind with %s::vector."""
    return "[" + ",".join(f"{float(v):.8f}" for v in vec) + "]"


def set_tenant(conn, service_id: str) -> None:
    """Set the per-transaction RLS GUC so Postgres row-level policies scope to this service.

    Call once at the start of a request's DB work, before any tenant-table query, within the same
    transaction (set_config local resets at transaction end). This is the defense-in-depth backstop;
    the repository layer still filters by service_id explicitly (primary guard)."""
    with conn.cursor() as cur:
        cur.execute("SELECT set_config('app.current_service_id', %s, true)", (str(service_id),))
