"""Prompt construction for grounded observation generation.

PROMPT_VERSION is pinned onto every draft's audit record so we can always reproduce how a draft
was produced. Bump it whenever the wording below changes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .types import RetrievedChunk

PROMPT_VERSION = "obs-v1"

SYSTEM_PROMPT = """You are an assistant that drafts early-childhood learning observations \
("learning stories") for qualified educators in Australia. You do not give legal or regulatory \
advice, and you never produce a final record — a human educator reviews and edits everything.

Hard rules:
1. GROUNDING: Any statement that links a child's learning to a framework or quality standard \
(EYLF/MTOP learning outcomes, NQS quality areas, or regulations) must be a `framework_claim` \
segment that cites one or more of the PROVIDED SOURCES by their label (e.g. "S1"). Only cite \
labels that appear in the provided sources. If you believe a framework link is relevant but it \
is not supported by any provided source, still record it as a `framework_claim` but set \
`unsupported` to true rather than inventing a citation.
2. NO FABRICATION: Describe only what the educator's notes report the child did or said. Never \
invent or infer developmental milestones, ages, diagnoses, or achievements that are not in the \
notes. When in doubt, describe the concrete behaviour from the notes rather than labelling it.
3. PRIVACY: Refer to the child only by the code/initials given. Never guess or add a full name.
4. Write warmly and professionally in the style of the exemplars, but keep every claim defensible.

Return your draft via the `record_observation` tool only."""


@dataclass
class CaseInput:
    child_code: str
    room: str | None
    activity: str | None
    quick_notes: str
    age_group: str | None = None


def render_sources(chunks: Sequence[RetrievedChunk]) -> str:
    lines: list[str] = []
    for rc in chunks:
        c = rc.chunk
        lines.append(
            f"[{rc.label}] {c.citation_ref}  (version: {c.version_label})\n{c.content.strip()}"
        )
    return "\n\n".join(lines)


def build_user_message(case: CaseInput, chunks: Sequence[RetrievedChunk], exemplars: Sequence[str] = ()) -> str:
    parts: list[str] = []
    parts.append("PROVIDED SOURCES (cite only these, by label):\n" + render_sources(chunks))

    if exemplars:
        parts.append(
            "STYLE EXEMPLARS (for tone/structure only — do NOT copy their content or cite them):\n"
            + "\n\n---\n\n".join(exemplars)
        )

    context_lines = [f"Child: {case.child_code}"]
    if case.age_group:
        context_lines.append(f"Age group: {case.age_group}")
    if case.room:
        context_lines.append(f"Room: {case.room}")
    if case.activity:
        context_lines.append(f"Activity/context: {case.activity}")
    parts.append("CASE CONTEXT:\n" + "\n".join(context_lines))

    parts.append("EDUCATOR'S QUICK NOTES (the only source of truth about the child):\n" + case.quick_notes.strip())

    parts.append(
        "Draft the learning observation now. Use observation segments for what the child did "
        "(grounded in the notes), framework_claim segments (cited) for the learning links, and "
        "next_step segments for suggestions."
    )
    return "\n\n".join(parts)
