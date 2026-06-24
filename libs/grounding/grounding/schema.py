"""Structured-output contract for generation.

We force the model to return its draft as the input to a single tool call whose `input_schema`
is below. A strict schema + a strict parser turns "did the model behave?" into a deterministic
code check (validation check #4) instead of prose-parsing.
"""

from __future__ import annotations

from typing import Any

from .types import Citation, Draft, DraftSegment, SegmentType

TOOL_NAME = "record_observation"

TOOL_DESCRIPTION = (
    "Record the drafted learning observation as structured segments. Every segment that links "
    "the child's learning to a framework or quality standard MUST be type 'framework_claim' and "
    "MUST cite one or more of the provided sources by their label (e.g. 'S1'), OR be marked "
    "unsupported. Describe only what the educator's notes report the child did — never invent "
    "developmental milestones."
)

TOOL_INPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "segments"],
    "properties": {
        "title": {"type": "string", "description": "Short title for the learning story."},
        "summary": {"type": "string", "description": "Optional one-sentence summary."},
        "segments": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["type", "text"],
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": [t.value for t in SegmentType],
                        "description": (
                            "observation = what the child did/said (from notes); "
                            "framework_claim = link to EYLF/MTOP/NQS (must cite or be unsupported); "
                            "next_step = suggested next step."
                        ),
                    },
                    "text": {"type": "string"},
                    "citations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["source_id"],
                            "properties": {
                                "source_id": {
                                    "type": "string",
                                    "description": "Label of a provided source, e.g. 'S1'.",
                                }
                            },
                        },
                    },
                    "unsupported": {
                        "type": "boolean",
                        "description": "True if this is a framework claim you could not ground in the provided sources.",
                    },
                },
            },
        },
    },
}


class DraftParseError(ValueError):
    """Raised when model tool output does not conform to the schema."""


def parse_draft(payload: dict[str, Any], *, model_id: str | None = None, prompt_version: str | None = None) -> Draft:
    """Parse + validate a tool-input payload into a typed Draft. Raises DraftParseError."""
    if not isinstance(payload, dict):
        raise DraftParseError("payload must be an object")

    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        raise DraftParseError("missing or empty 'title'")

    raw_segments = payload.get("segments")
    if not isinstance(raw_segments, list) or not raw_segments:
        raise DraftParseError("'segments' must be a non-empty array")

    segments: list[DraftSegment] = []
    valid_types = {t.value for t in SegmentType}
    for i, raw in enumerate(raw_segments):
        if not isinstance(raw, dict):
            raise DraftParseError(f"segment {i} must be an object")
        seg_type = raw.get("type")
        if seg_type not in valid_types:
            raise DraftParseError(f"segment {i} has invalid type {seg_type!r}")
        text = raw.get("text")
        if not isinstance(text, str):
            raise DraftParseError(f"segment {i} 'text' must be a string")

        citations: list[Citation] = []
        for c in raw.get("citations", []) or []:
            if not isinstance(c, dict) or not isinstance(c.get("source_id"), str):
                raise DraftParseError(f"segment {i} has a malformed citation")
            citations.append(Citation(source_id=c["source_id"]))

        unsupported = bool(raw.get("unsupported", False))
        segments.append(
            DraftSegment(
                type=SegmentType(seg_type),
                text=text,
                citations=citations,
                unsupported=unsupported,
            )
        )

    summary = payload.get("summary")
    return Draft(
        title=title.strip(),
        segments=segments,
        summary=summary if isinstance(summary, str) else None,
        model_id=model_id,
        prompt_version=prompt_version,
    )
