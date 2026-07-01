"""Prompt construction + document-type specs.

The three document types (learning observation, incident/injury/trauma/illness record, QIP section)
share the same grounding contract, structured output, and validator; they differ only in the
prompt guidance, the source types retrieval should focus on, and the completeness fields the
validator checks. PROMPT_VERSION is pinned onto every draft's audit record.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .types import RetrievedChunk

PROMPT_VERSION = "docs-v1"

SYSTEM_BASE = """You are an assistant that drafts early-childhood documentation for qualified \
educators in Australia. You do not give legal or regulatory advice, and you never produce a final \
record — a human educator reviews and edits everything.

Hard rules:
1. GROUNDING: Any statement that links to a framework, quality standard, or regulation \
(EYLF/MTOP outcomes, NQS quality areas, National Regulations) must be a `framework_claim` segment \
that cites one or more of the PROVIDED SOURCES by their label (e.g. "S1"). Only cite labels that \
appear in the provided sources. If a link is relevant but unsupported by any provided source, \
record it as a `framework_claim` with `unsupported` set to true rather than inventing a citation.
2. NO FABRICATION: Describe only what the educator's notes report. Never invent or infer \
developmental milestones, ages, diagnoses, causes, fault, or achievements not in the notes.
3. PRIVACY: Refer to the child only by the code/initials given. Never guess or add a full name.
Return your draft via the `record_observation` tool only."""


@dataclass(frozen=True)
class DocTypeSpec:
    key: str
    title: str
    instruction: str                       # the "draft X now" task instruction
    system_addendum: str                   # appended to SYSTEM_BASE
    focus_terms: str                        # prepended to the retrieval query to bias sources
    required_fields: tuple[tuple[str, tuple[str, ...]], ...] = ()  # (label, keyword synonyms)


DOC_SPECS: dict[str, DocTypeSpec] = {
    "observation": DocTypeSpec(
        key="observation",
        title="Learning observation",
        instruction=(
            "Draft the learning observation now. Use observation segments for what the child did "
            "(grounded in the notes), framework_claim segments (cited) for the learning links to "
            "EYLF outcomes / NQS quality areas, and next_step segments for suggestions."
        ),
        system_addendum="You are drafting a learning story that describes a child's learning and links it to the EYLF and NQS.",
        focus_terms="early years learning outcomes quality standard",
    ),
    "incident_record": DocTypeSpec(
        key="incident_record",
        title="Incident, injury, trauma and illness record",
        instruction=(
            "Draft a factual incident/injury/trauma/illness record now. Use observation segments to "
            "state what happened, when (time and date), and the action taken (first aid, comfort, "
            "medication), strictly from the notes. Use a framework_claim segment (cited) to note the "
            "record-keeping requirement. Do NOT speculate about cause or fault, and do NOT give legal "
            "advice. Use next_step segments for follow-up such as notifying the parent/guardian."
        ),
        system_addendum=(
            "You are drafting a factual Incident/Injury/Trauma/Illness record. Capture what happened, "
            "when, the action taken, and who was notified and when — only as stated in the notes."
        ),
        focus_terms="incident injury trauma illness record keeping requirement notify parent time date",
        required_fields=(
            ("time or date", ("time", "date", "am", "pm", "o'clock", ":", "today", "morning", "afternoon", "yesterday")),
            ("action taken", ("first aid", "ice", "bandage", "comforted", "comfort", "cleaned", "medication", "administered", "rest", "settled")),
            ("parent/guardian notification", ("notified", "informed", "called", "contacted", "phoned", "parent", "guardian", "family")),
        ),
    ),
    "qip_section": DocTypeSpec(
        key="qip_section",
        title="Quality Improvement Plan section",
        instruction=(
            "Draft a Quality Improvement Plan (QIP) section for the specified NQS Quality Area now. "
            "Use observation segments to summarise current practice/strengths grounded in the notes, "
            "a framework_claim segment (cited) linking to the relevant NQS Quality Area, and next_step "
            "segments for concrete improvement goals."
        ),
        system_addendum="You are drafting a QIP section for a specific NQS Quality Area: summarise strengths and identify improvement goals.",
        focus_terms="national quality standard quality area quality improvement plan",
        required_fields=(
            ("improvement goal", ("improve", "goal", "plan to", "will", "strengthen", "develop", "introduce", "review")),
        ),
    ),
}


def get_spec(document_type: str) -> DocTypeSpec:
    return DOC_SPECS.get(document_type, DOC_SPECS["observation"])


def system_prompt(spec: DocTypeSpec) -> str:
    return f"{SYSTEM_BASE}\n\n{spec.system_addendum}"


@dataclass
class CaseInput:
    child_code: str
    room: str | None
    activity: str | None
    quick_notes: str
    age_group: str | None = None
    document_type: str = "observation"
    focus: str | None = None  # e.g. "Quality Area 2" for a QIP section


def retrieval_query(case: CaseInput) -> str:
    """Build the (pseudonymised) retrieval query, biased toward the doc type's source focus."""
    spec = get_spec(case.document_type)
    parts = [spec.focus_terms]
    if case.focus:
        parts.append(case.focus)
    if case.activity:
        parts.append(case.activity)
    parts.append(case.quick_notes)
    return " ".join(p for p in parts if p)


def render_sources(chunks: Sequence[RetrievedChunk]) -> str:
    lines: list[str] = []
    for rc in chunks:
        c = rc.chunk
        lines.append(f"[{rc.label}] {c.citation_ref}  (version: {c.version_label})\n{c.content.strip()}")
    return "\n\n".join(lines)


def build_user_message(case: CaseInput, chunks: Sequence[RetrievedChunk], exemplars: Sequence[str] = ()) -> str:
    spec = get_spec(case.document_type)
    parts: list[str] = [f"DOCUMENT TYPE: {spec.title}"]
    if case.focus:
        parts.append(f"FOCUS: {case.focus}")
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
    parts.append(spec.instruction)
    return "\n\n".join(parts)
