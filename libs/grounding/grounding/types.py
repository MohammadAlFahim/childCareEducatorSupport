"""Core domain types for the grounding pipeline.

Deliberately dependency-light (stdlib dataclasses only) so the grounding/citation/
no-fabrication logic and its tests run with zero install and zero network — the heavy
model adapters (torch, anthropic, sqlalchemy) live in separate modules behind interfaces.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class SegmentType(str, Enum):
    """What a piece of a drafted observation is doing.

    OBSERVATION    -- describes what the child actually did/said (from educator notes).
    FRAMEWORK_CLAIM -- links the learning to EYLF/MTOP/NQS; MUST be cited or unsupported.
    NEXT_STEP      -- a suggested next step for the educator.
    """

    OBSERVATION = "observation"
    FRAMEWORK_CLAIM = "framework_claim"
    NEXT_STEP = "next_step"


@dataclass(frozen=True)
class SourceChunk:
    """A retrievable, citeable unit of a framework/regulation/exemplar."""

    chunk_id: str
    source_version_id: str
    doc_type: str
    version_label: str
    citation_ref: str
    heading_path: tuple[str, ...]
    content: str
    page_ref: Optional[str] = None


@dataclass
class RetrievedChunk:
    """A SourceChunk surfaced by retrieval, given a stable in-prompt label (e.g. 'S1').

    `label` is what the model cites; the validator checks every citation against the set
    of labels actually provided, so a hallucinated label is a hard failure.
    """

    label: str
    chunk: SourceChunk
    dense_score: float = 0.0
    sparse_score: float = 0.0
    fused_score: float = 0.0
    rerank_score: Optional[float] = None


@dataclass
class Citation:
    """A citation emitted by the model, referencing a provided chunk label."""

    source_id: str  # must match a RetrievedChunk.label that was provided
    citation_ref: Optional[str] = None  # human-readable, filled/verified server-side


@dataclass
class DraftSegment:
    type: SegmentType
    text: str
    citations: list[Citation] = field(default_factory=list)
    unsupported: bool = False  # model could not ground a framework claim


@dataclass
class Draft:
    title: str
    segments: list[DraftSegment]
    summary: Optional[str] = None
    model_id: Optional[str] = None
    prompt_version: Optional[str] = None

    def segments_of(self, kind: SegmentType) -> list[DraftSegment]:
        return [s for s in self.segments if s.type == kind]


class Severity(str, Enum):
    ERROR = "error"  # contract breach: block "ready to export"
    FLAG = "flag"  # surfaced to the educator to confirm/fix


@dataclass
class ValidationIssue:
    code: str
    severity: Severity
    message: str
    segment_index: Optional[int] = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity.value,
            "message": self.message,
            "segment_index": self.segment_index,
        }


@dataclass
class ValidationResult:
    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True only if there are no ERROR-severity issues (FLAGs are allowed but surfaced)."""
        return not any(i.severity == Severity.ERROR for i in self.issues)

    @property
    def has_flags(self) -> bool:
        return any(i.severity == Severity.FLAG for i in self.issues)

    def add(self, code: str, severity: Severity, message: str, segment_index: Optional[int] = None) -> None:
        self.issues.append(ValidationIssue(code, severity, message, segment_index))

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "has_flags": self.has_flags,
            "issues": [i.as_dict() for i in self.issues],
        }
