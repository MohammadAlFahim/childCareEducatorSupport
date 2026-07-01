"""Deterministic grounding validator.

This runs in code AFTER generation and is the contract enforcement that makes the product
trustworthy — not the prompt wording. It is also the basis of the Phase 3 eval harness, so it
is written to be pure, fast, and fully testable offline.

Checks (see docs/grounding-contract.md):
  1. citations resolve     -- every citation references a chunk label actually provided  [ERROR]
  2. no uncited claims      -- every framework_claim is cited OR marked unsupported        [ERROR]
  3. no fabricated milestones -- developmental-milestone language in observations/next steps
                               must trace to the educator's notes                           [FLAG]
  4. schema/shape sanity    -- non-empty title/segments/text; at least one framework link  [ERROR/FLAG]

ERROR issues block the "ready to export" gate. FLAG issues are surfaced to the educator as
"⚠ unsupported — educator to confirm" and must be accepted/edited before export.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from .prompt import get_spec
from .types import (
    Draft,
    DraftSegment,
    SegmentType,
    Severity,
    ValidationResult,
)

# Phrases that assert a developmental achievement about the child. Their presence means the
# claim must trace to the educator's notes — we never autonomously assert a child's milestones.
_MILESTONE_MARKERS = (
    "for the first time",
    "first time",
    "can now",
    "is now able",
    "are now able",
    "has learned to",
    "have learned to",
    "has mastered",
    "have mastered",
    "mastered",
    "milestone",
    "reached the",
    "achieved the",
    "developmentally",
    "ahead of",
    "advanced for",
    "behind for",
    "delayed",
    "started to walk",
    "started to talk",
    "started walking",
    "started talking",
    "began to walk",
    "began to talk",
)

_STOPWORDS = frozenset(
    """a an and the to of in on at for with as is are was were be been being this that these those
    their there they them it its he she his her him you your we our us i me my so but or if then than
    child children educator educators show shows showed showing when while during today this their""".split()
)

_WORD_RE = re.compile(r"[a-z0-9'-]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_HAS_DIGIT = re.compile(r"\d")

# Words that make up the milestone-marker phrases themselves; they are assertion scaffolding,
# not the substantive claim, so they must not count toward grounding overlap.
_MARKER_WORDS = frozenset(w for m in _MILESTONE_MARKERS for w in _WORD_RE.findall(m))

# Fraction of a milestone sentence's *claim* words that must appear in the notes for the claim to
# count as grounded. Claim words exclude stopwords, marker scaffolding, and id-like tokens (e.g.
# the child code), so this measures whether the actual asserted content traces to the notes.
GROUNDING_THRESHOLD = 0.5


def _content_words(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS and len(w) > 2}


def _claim_words(text: str) -> set[str]:
    """Content words that carry the substantive claim: drop marker scaffolding and id/number-like
    tokens (child codes, numeric ids) that would otherwise dilute the grounding signal."""
    return {
        w
        for w in _content_words(text)
        if w not in _MARKER_WORDS and not _HAS_DIGIT.search(w)
    }


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SENTENCE_RE.split(text.strip()) if s.strip()]


def _has_milestone_language(sentence: str) -> bool:
    low = sentence.lower()
    return any(marker in low for marker in _MILESTONE_MARKERS)


def _grounding_ratio(sentence: str, notes_words: set[str]) -> float:
    words = _claim_words(sentence)
    if not words:
        return 1.0  # no substantive claim words to ground (e.g. vacuous encouragement)
    return len(words & notes_words) / len(words)


def find_unsupported_milestones(text: str, notes: str) -> list[str]:
    """Return milestone-asserting sentences in `text` not grounded in `notes`."""
    notes_words = _content_words(notes)
    flagged: list[str] = []
    for sentence in _sentences(text):
        if _has_milestone_language(sentence) and _grounding_ratio(sentence, notes_words) < GROUNDING_THRESHOLD:
            flagged.append(sentence)
    return flagged


def validate_draft(
    draft: Draft,
    provided_labels: Iterable[str],
    notes: str,
    document_type: str = "observation",
) -> ValidationResult:
    """Validate a generated draft against the grounding contract (+ doc-type completeness)."""
    result = ValidationResult()
    labels = set(provided_labels)

    if not draft.title or not draft.title.strip():
        result.add("empty_title", Severity.ERROR, "Draft has no title.")
    if not draft.segments:
        result.add("no_segments", Severity.ERROR, "Draft has no content segments.")

    has_framework_link = False

    for idx, seg in enumerate(draft.segments):
        if not seg.text or not seg.text.strip():
            result.add("empty_segment", Severity.ERROR, "Segment has empty text.", idx)

        # (1) citations resolve
        for cite in seg.citations:
            if cite.source_id not in labels:
                result.add(
                    "citation_unresolved",
                    Severity.ERROR,
                    f"Citation '{cite.source_id}' does not match any provided source "
                    f"(provided: {sorted(labels)}).",
                    idx,
                )

        if seg.type == SegmentType.FRAMEWORK_CLAIM:
            # (2) no uncited framework claims
            if not seg.citations and not seg.unsupported:
                result.add(
                    "uncited_framework_claim",
                    Severity.ERROR,
                    "Framework claim has no citation and is not marked unsupported.",
                    idx,
                )
            if seg.citations:
                has_framework_link = True
        else:
            # Citations on non-framework segments are suspicious (mild signal).
            if seg.citations:
                result.add(
                    "citation_on_non_framework",
                    Severity.FLAG,
                    f"{seg.type.value} segment carries a citation; framework links belong in "
                    "framework_claim segments.",
                    idx,
                )
            # (3) no fabricated child milestones
            for sentence in find_unsupported_milestones(seg.text, notes):
                result.add(
                    "milestone_unsupported",
                    Severity.FLAG,
                    f"Developmental-milestone claim not traceable to the educator's notes: "
                    f'"{sentence}" — educator to confirm.',
                    idx,
                )

        if seg.unsupported:
            result.add(
                "unsupported_claim",
                Severity.FLAG,
                "Framework claim marked unsupported — educator to confirm.",
                idx,
            )

    # (4) the product's whole point is framework linkage
    if draft.segments and not has_framework_link and not any(
        s.type == SegmentType.FRAMEWORK_CLAIM and s.unsupported for s in draft.segments
    ):
        result.add(
            "no_framework_link",
            Severity.FLAG,
            "Draft makes no cited link to any learning framework or quality standard.",
        )

    # (5) document-type completeness: required fields present in the draft text (non-blocking flags).
    spec = get_spec(document_type)
    if spec.required_fields:
        all_text = " ".join(s.text for s in draft.segments).lower()
        for label, keywords in spec.required_fields:
            if not any(k in all_text for k in keywords):
                result.add(
                    "missing_field",
                    Severity.FLAG,
                    f"Record may be missing {label} — educator to confirm/complete.",
                )

    return result


def enforce_unsupported(draft: Draft, result: ValidationResult) -> Draft:
    """Return a draft where framework claims that failed grounding are marked unsupported,
    so the UI always renders the '⚠ unsupported — educator to confirm' warning. Pure: builds
    new segment objects rather than mutating the input."""
    bad_idx = {
        i.segment_index
        for i in result.issues
        if i.code in {"uncited_framework_claim", "citation_unresolved"} and i.segment_index is not None
    }
    new_segments: list[DraftSegment] = []
    for idx, seg in enumerate(draft.segments):
        if idx in bad_idx and seg.type == SegmentType.FRAMEWORK_CLAIM:
            # Drop the (unresolved/missing) citations and mark unsupported so the claim is shown
            # as "⚠ unsupported — educator to confirm" rather than carrying a broken citation.
            new_segments.append(
                DraftSegment(type=seg.type, text=seg.text, citations=[], unsupported=True)
            )
        else:
            new_segments.append(seg)
    return Draft(
        title=draft.title,
        segments=new_segments,
        summary=draft.summary,
        model_id=draft.model_id,
        prompt_version=draft.prompt_version,
    )
