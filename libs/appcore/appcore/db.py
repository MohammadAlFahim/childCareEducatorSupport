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
