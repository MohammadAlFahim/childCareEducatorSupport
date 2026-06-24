"""grounding — the shared RAG + grounding-contract library used by `api` and `worker`.

Core (types, chunking, fusion, validator, schema, prompt, retrieval) is pure-stdlib and importable
without any heavy dependency. Model adapters (embeddings, rerank, generation) lazily import torch /
anthropic only when their real implementations are used.
"""

from __future__ import annotations

from .chunking import ChunkRecord, chunk_source, chunk_text, estimate_tokens
from .fusion import reciprocal_rank_fusion
from .prompt import PROMPT_VERSION, CaseInput, build_user_message
from .retrieval import assign_labels, finalize, fuse
from .schema import TOOL_INPUT_SCHEMA, TOOL_NAME, DraftParseError, parse_draft
from .types import (
    Citation,
    Draft,
    DraftSegment,
    RetrievedChunk,
    SegmentType,
    Severity,
    SourceChunk,
    ValidationIssue,
    ValidationResult,
)
from .validator import enforce_unsupported, find_unsupported_milestones, validate_draft

__all__ = [
    "ChunkRecord",
    "chunk_source",
    "chunk_text",
    "estimate_tokens",
    "reciprocal_rank_fusion",
    "PROMPT_VERSION",
    "CaseInput",
    "build_user_message",
    "assign_labels",
    "finalize",
    "fuse",
    "TOOL_INPUT_SCHEMA",
    "TOOL_NAME",
    "DraftParseError",
    "parse_draft",
    "Citation",
    "Draft",
    "DraftSegment",
    "RetrievedChunk",
    "SegmentType",
    "Severity",
    "SourceChunk",
    "ValidationIssue",
    "ValidationResult",
    "enforce_unsupported",
    "find_unsupported_milestones",
    "validate_draft",
]
