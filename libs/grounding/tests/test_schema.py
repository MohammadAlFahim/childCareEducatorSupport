import unittest

from grounding.schema import DraftParseError, parse_draft
from grounding.types import SegmentType


class ParseDraft(unittest.TestCase):
    def test_parses_valid_payload(self):
        payload = {
            "title": "Learning observation — C-0420",
            "summary": "Built a block tower.",
            "segments": [
                {"type": "observation", "text": "C-0420 built a tower."},
                {
                    "type": "framework_claim",
                    "text": "Shows persistence.",
                    "citations": [{"source_id": "S1"}],
                },
                {"type": "next_step", "text": "Offer more open-ended materials."},
            ],
        }
        draft = parse_draft(payload, model_id="stub", prompt_version="obs-v1")
        self.assertEqual(draft.title, "Learning observation — C-0420")
        self.assertEqual(len(draft.segments), 3)
        self.assertEqual(draft.segments[1].type, SegmentType.FRAMEWORK_CLAIM)
        self.assertEqual(draft.segments[1].citations[0].source_id, "S1")
        self.assertEqual(draft.model_id, "stub")
        self.assertEqual(draft.prompt_version, "obs-v1")

    def test_missing_title_raises(self):
        with self.assertRaises(DraftParseError):
            parse_draft({"segments": [{"type": "observation", "text": "x"}]})

    def test_empty_segments_raises(self):
        with self.assertRaises(DraftParseError):
            parse_draft({"title": "t", "segments": []})

    def test_bad_segment_type_raises(self):
        with self.assertRaises(DraftParseError):
            parse_draft({"title": "t", "segments": [{"type": "nonsense", "text": "x"}]})

    def test_malformed_citation_raises(self):
        with self.assertRaises(DraftParseError):
            parse_draft(
                {
                    "title": "t",
                    "segments": [{"type": "framework_claim", "text": "x", "citations": [{}]}],
                }
            )


if __name__ == "__main__":
    unittest.main()
