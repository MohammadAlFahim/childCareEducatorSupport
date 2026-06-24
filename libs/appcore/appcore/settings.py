"""Environment-driven settings + adapter factories.

One place to construct the embedder / reranker / generator so `api` and `worker` agree on
configuration (notably the embedding dimension, which must match the DB column).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

try:  # optional convenience; not required
    from dotenv import load_dotenv

    load_dotenv()
except Exception:  # pragma: no cover
    pass


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str = os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://childcare:childcare@localhost:5432/childcare"
    )

    # LLM (the single sanctioned egress)
    llm_provider: str = os.environ.get("LLM_PROVIDER", "anthropic")
    anthropic_api_key: str = os.environ.get("ANTHROPIC_API_KEY", "")
    llm_model: str = os.environ.get("LLM_MODEL", "claude-sonnet-4-6")
    llm_escalation_model: str = os.environ.get("LLM_ESCALATION_MODEL", "claude-opus-4-8")

    # Local, in-system retrieval models (zero egress)
    embedding_provider: str = os.environ.get("EMBEDDING_PROVIDER", "bge")
    embedding_model: str = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-base-en-v1.5")
    embedding_dim: int = _int("EMBEDDING_DIM", 768)
    reranker_provider: str = os.environ.get("RERANKER_PROVIDER", "bge")
    reranker_model: str = os.environ.get("RERANKER_MODEL", "BAAI/bge-reranker-base")
    hf_cache_dir: str = os.environ.get("HF_CACHE_DIR", ".hf_cache")

    # Retrieval tuning
    retrieve_candidates: int = _int("RETRIEVE_CANDIDATES", 20)
    rerank_top_k: int = _int("RERANK_TOP_K", 6)

    @property
    def psycopg_dsn(self) -> str:
        # psycopg wants a plain libpq URL, not the SQLAlchemy "+psycopg" dialect form.
        return self.database_url.replace("postgresql+psycopg", "postgresql")

    def build_embedder(self):
        from grounding.embeddings import get_embedder

        return get_embedder(
            self.embedding_provider,
            model=self.embedding_model,
            dim=self.embedding_dim,
            cache_dir=self.hf_cache_dir,
        )

    def build_reranker(self):
        from grounding.rerank import get_reranker

        return get_reranker(self.reranker_provider, model=self.reranker_model, cache_dir=self.hf_cache_dir)

    def build_generator(self):
        from grounding.generation import AnthropicGenerator, StubGenerator

        if self.llm_provider == "stub" or not self.anthropic_api_key:
            return StubGenerator()
        return AnthropicGenerator(api_key=self.anthropic_api_key, model_id=self.llm_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
