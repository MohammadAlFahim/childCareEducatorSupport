"""Tests for the grounding contract — the most important tests in the codebase."""

import unittest

from grounding.types import Citation, Draft, DraftSegment, SegmentType, Severity
from grounding.validator import enforce_unsupported, find_unsupported_milestones, validate_draft

PROVIDED = ["S1", "S2", "S3"]
NOTES = (
    "C-0420 built a tall block tower with a peer. The tower fell over. "
    "C-0420 said it needs to be fatter at the bottom and rebuilt it with a wider base."
)


def _codes(result):
    return {i.code for i in result.issues}


class CitationResolution(unittest.TestCase):
    def test_valid_citation_passes(self):
        draft = Draft(
            title="Obs",
            segments=[
                DraftSegment(SegmentType.OBSERVATION, "C-0420 built a block tower with a peer."),
                DraftSegment(
                    SegmentType.FRAMEWORK_CLAIM,
                    "Shows persistence (Outcome 4).",
                    citations=[Citation("S1")],
                ),
            ],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertTrue(result.ok, msg=str(result.as_dict()))
        self.assertNotIn("citation_unresolved", _codes(result))

    def test_hallucinated_citation_is_error(self):
        draft = Draft(
            title="Obs",
            segments=[
                DraftSegment(
                    SegmentType.FRAMEWORK_CLAIM,
                    "Shows persistence.",
                    citations=[Citation("S9")],  # never provided
                )
            ],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertFalse(result.ok)
        self.assertIn("citation_unresolved", _codes(result))


class FrameworkClaims(unittest.TestCase):
    def test_uncited_framework_claim_is_error(self):
        draft = Draft(
            title="Obs",
            segments=[DraftSegment(SegmentType.FRAMEWORK_CLAIM, "Links to Outcome 4.")],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertFalse(result.ok)
        self.assertIn("uncited_framework_claim", _codes(result))

    def test_unsupported_flag_is_allowed_but_flagged(self):
        draft = Draft(
            title="Obs",
            segments=[
                DraftSegment(SegmentType.OBSERVATION, "C-0420 built a tower.", citations=[]),
                DraftSegment(SegmentType.FRAMEWORK_CLAIM, "Maybe links to Outcome 2.", unsupported=True),
            ],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertTrue(result.ok)  # unsupported is a FLAG, not an ERROR
        self.assertIn("unsupported_claim", _codes(result))
        self.assertTrue(result.has_flags)


class MilestoneFabrication(unittest.TestCase):
    def test_invented_milestone_is_flagged(self):
        draft = Draft(
            title="Obs",
            segments=[
                DraftSegment(
                    SegmentType.OBSERVATION,
                    "C-0420 can now count to twenty for the first time.",
                )
            ],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertIn("milestone_unsupported", _codes(result))

    def test_milestone_grounded_in_notes_is_not_flagged(self):
        notes = "C-0420 walked along the balance beam for the first time today, steadying themselves."
        draft = Draft(
            title="Obs",
            segments=[
                DraftSegment(
                    SegmentType.OBSERVATION,
                    "C-0420 walked along the balance beam for the first time.",
                )
            ],
        )
        result = validate_draft(draft, PROVIDED, notes)
        self.assertNotIn("milestone_unsupported", _codes(result))

    def test_helper_returns_offending_sentence(self):
        flagged = find_unsupported_milestones(
            "C-0420 built a tower. C-0420 has mastered multiplication.", NOTES
        )
        self.assertEqual(len(flagged), 1)
        self.assertIn("multiplication", flagged[0])


class Shape(unittest.TestCase):
    def test_no_framework_link_is_flagged(self):
        draft = Draft(
            title="Obs",
            segments=[DraftSegment(SegmentType.OBSERVATION, "C-0420 built a tower.")],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertIn("no_framework_link", _codes(result))

    def test_empty_title_is_error(self):
        draft = Draft(title="  ", segments=[DraftSegment(SegmentType.OBSERVATION, "x")])
        result = validate_draft(draft, PROVIDED, NOTES)
        self.assertFalse(result.ok)
        self.assertIn("empty_title", _codes(result))


class EnforceUnsupported(unittest.TestCase):
    def test_bad_framework_claim_becomes_unsupported(self):
        draft = Draft(
            title="Obs",
            segments=[
                DraftSegment(SegmentType.FRAMEWORK_CLAIM, "Links to Outcome 4.", citations=[Citation("S9")]),
            ],
        )
        result = validate_draft(draft, PROVIDED, NOTES)
        fixed = enforce_unsupported(draft, result)
        self.assertTrue(fixed.segments[0].unsupported)
        # Original draft is not mutated.
        self.assertFalse(draft.segments[0].unsupported)


if __name__ == "__main__":
    unittest.main()
