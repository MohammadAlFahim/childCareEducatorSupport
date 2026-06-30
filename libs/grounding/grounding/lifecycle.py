"""Review lifecycle: the human-in-the-loop gate between a generated draft and an exported record.

Pure functions over the stored content shape (``segments`` = list of dicts, each with at least
``type``, ``text``, optional ``unsupported``/``citations``/``reviewed``). The API persists each
mutation as a new draft version and writes a draft_event; this module holds the rules so they are
testable offline.

Gate policy (see docs/grounding-contract.md): nothing is exportable while there is any ERROR-level
validation issue, or any FLAG on a segment the educator has not yet reviewed (edited or explicitly
accepted). Document-level flags (no segment) are advisory and surfaced, not blocking.
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

Segment = dict[str, Any]


def flagged_segment_indices(validation: dict) -> set[int]:
    """Segment indices that carry any validation issue."""
    return {
        i["segment_index"]
        for i in validation.get("issues", [])
        if i.get("segment_index") is not None
    }


def unresolved_blocks(validation: dict, segments: list[Segment]) -> list[str]:
    """Human-readable reasons the draft is not yet exportable (empty == ready)."""
    reasons: list[str] = []
    reviewed = {i for i, s in enumerate(segments) if s.get("reviewed")}

    for issue in validation.get("issues", []):
        sev = issue.get("severity")
        idx = issue.get("segment_index")
        if sev == "error":
            reasons.append(f"unresolved error: {issue.get('code')} — {issue.get('message')}")
        elif sev == "flag" and idx is not None and idx not in reviewed:
            reasons.append(
                f"flag needs review on segment {idx}: {issue.get('code')} — {issue.get('message')}"
            )
    return reasons


def can_export(validation: dict, segments: list[Segment]) -> tuple[bool, list[str]]:
    reasons = unresolved_blocks(validation, segments)
    return (not reasons, reasons)


def apply_edit(segments: list[Segment], index: int, new_text: str) -> list[Segment]:
    """Educator rewrote a segment. Marks it reviewed; caller must re-validate (text changes may
    clear or raise milestone flags)."""
    out = deepcopy(segments)
    out[index]["text"] = new_text
    out[index]["reviewed"] = True
    return out


def accept_flag(segments: list[Segment], index: int) -> list[Segment]:
    """Educator confirms the flagged segment as-is (takes responsibility). Marks it reviewed; an
    unsupported marker is kept so the provenance of the decision is preserved."""
    out = deepcopy(segments)
    out[index]["reviewed"] = True
    return out


def reject_flag(segments: list[Segment], index: int) -> list[Segment]:
    """Educator removes a flagged (e.g. unsupported) segment from the record."""
    out = deepcopy(segments)
    del out[index]
    return out
