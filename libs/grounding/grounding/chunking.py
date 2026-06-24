"""Structure-aware chunking.

Framework/regulation sources are hierarchical (Outcome -> sub-point; QA -> standard;
Reg -> subsection). We chunk on the provided section boundaries first, then split long
sections on sentence boundaries into ~target-token windows with overlap. Every chunk keeps
its `heading_path` and `citation_ref` so the citation is exact and traceable.

Token counts are a deliberate whitespace-based approximation (~1.3 * words) so this module
stays dependency-free; the real embedder may tokenize differently but the chunk sizing only
needs to be in the right ballpark.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_WORD_RE = re.compile(r"\S+")

DEFAULT_TARGET_TOKENS = 350
DEFAULT_OVERLAP_TOKENS = 50


def estimate_tokens(text: str) -> int:
    """Rough token estimate without a tokenizer dependency."""
    words = len(_WORD_RE.findall(text))
    return int(round(words * 1.3))


def _split_sentences(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    return [s.strip() for s in _SENTENCE_RE.split(text) if s.strip()]


@dataclass
class ChunkRecord:
    ordinal: int
    heading_path: tuple[str, ...]
    citation_ref: str
    content: str
    token_count: int
    page_ref: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def chunk_text(
    text: str,
    *,
    target_tokens: int = DEFAULT_TARGET_TOKENS,
    overlap_tokens: int = DEFAULT_OVERLAP_TOKENS,
) -> list[str]:
    """Pack sentences into ~target-token windows with a trailing-sentence overlap."""
    sentences = _split_sentences(text)
    if not sentences:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for sentence in sentences:
        s_tokens = estimate_tokens(sentence)
        # A single very long sentence becomes its own chunk.
        if s_tokens >= target_tokens and not current:
            chunks.append(sentence)
            continue
        if current_tokens + s_tokens > target_tokens and current:
            chunks.append(" ".join(current))
            # Build overlap from the tail of the chunk just emitted.
            overlap: list[str] = []
            acc = 0
            for prev in reversed(current):
                acc += estimate_tokens(prev)
                overlap.insert(0, prev)
                if acc >= overlap_tokens:
                    break
            current = overlap + [sentence]
            current_tokens = sum(estimate_tokens(s) for s in current)
        else:
            current.append(sentence)
            current_tokens += s_tokens

    if current:
        chunks.append(" ".join(current))
    return chunks


def chunk_source(source: dict[str, Any]) -> list[ChunkRecord]:
    """Chunk a parsed source file (frameworks/*.json shape) into ChunkRecords."""
    records: list[ChunkRecord] = []
    ordinal = 0
    for section in source.get("sections", []):
        heading_path = tuple(section.get("heading_path", []))
        citation_ref = section["citation_ref"]
        page_ref = section.get("page_ref")
        for piece in chunk_text(section["text"]):
            records.append(
                ChunkRecord(
                    ordinal=ordinal,
                    heading_path=heading_path,
                    citation_ref=citation_ref,
                    content=piece,
                    token_count=estimate_tokens(piece),
                    page_ref=page_ref,
                )
            )
            ordinal += 1
    return records
