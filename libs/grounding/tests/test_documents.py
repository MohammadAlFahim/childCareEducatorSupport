"""Tests for the document-type framework (prompts, retrieval bias, completeness checks)."""

import unittest

from grounding.prompt import CaseInput, get_spec, retrieval_query
from grounding.types import Citation, Draft, DraftSegment, SegmentType
from grounding.validator import validate_draft

LABELS = ["S1", "S2"]


def _codes(draft, doc_type, notes="x"):
    return {i.code for i in validate_draft(draft, LABELS, notes, document_type=doc_type).issues}


class Specs(unittest.TestCase):
    def test_known_types(self):
        self.assertEqual(get_spec("incident_record").title, "Incident, injury, trauma and illness record")
        self.assertEqual(get_spec("qip_section").key, "qip_section")
        self.assertEqual(get_spec("nonsense").key, "observation")  # falls back

    def test_retrieval_query_is_doc_type_biased(self):
        case = CaseInput("C-1", None, None, "sorted shells", document_type="qip_section", focus="Quality Area 2")
        q = retrieval_query(case)
        self.assertIn("national quality standard", q)
        self.assertIn("Quality Area 2", q)
        self.assertIn("sorted shells", q)


class IncidentCompleteness(unittest.TestCase):
    def _draft(self, text):
        return Draft(title="Incident", segments=[
            DraftSegment(SegmentType.OBSERVATION, text),
            DraftSegment(SegmentType.FRAMEWORK_CLAIM, "Record-keeping requirement.", citations=[Citation("S1")]),
        ])

    def test_complete_record_has_no_missing_fields(self):
        text = ("At 10:30am C-0420 tripped and grazed their knee. The educator cleaned the graze and "
                "comforted them. The parent was notified by phone at 11am.")
        self.assertNotIn("missing_field", _codes(self._draft(text), "incident_record"))

    def test_incomplete_record_is_flagged(self):
        codes = _codes(self._draft("C-0420 grazed their knee."), "incident_record")
        self.assertIn("missing_field", codes)


class QipCompleteness(unittest.TestCase):
    def _draft(self, next_step):
        return Draft(title="QIP", segments=[
            DraftSegment(SegmentType.OBSERVATION, "Educators plan play-based experiences."),
            DraftSegment(SegmentType.FRAMEWORK_CLAIM, "Links to Quality Area 1.", citations=[Citation("S1")]),
            DraftSegment(SegmentType.NEXT_STEP, next_step),
        ])

    def test_goal_present(self):
        self.assertNotIn("missing_field", _codes(self._draft("We will introduce weekly planning reviews."), "qip_section"))

    def test_goal_missing(self):
        self.assertIn("missing_field", _codes(self._draft("It was good."), "qip_section"))

    def test_observation_type_unaffected(self):
        # Observations have no required-field completeness checks.
        d = Draft(title="Obs", segments=[DraftSegment(SegmentType.OBSERVATION, "C-1 built a tower.")])
        self.assertNotIn("missing_field", _codes(d, "observation"))


if __name__ == "__main__":
    unittest.main()
