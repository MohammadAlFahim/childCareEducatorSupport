import unittest

from grounding.lifecycle import accept_flag, apply_edit, can_export, reject_flag


def _segments():
    return [
        {"type": "observation", "text": "C-0420 built a tower.", "citations": []},
        {"type": "framework_claim", "text": "Maybe links to Outcome 2.", "unsupported": True, "citations": []},
    ]


ERROR_VALIDATION = {
    "ok": False,
    "issues": [{"code": "citation_unresolved", "severity": "error", "message": "bad", "segment_index": 1}],
}
FLAG_VALIDATION = {
    "ok": True,
    "issues": [{"code": "unsupported_claim", "severity": "flag", "message": "confirm", "segment_index": 1}],
}
DOC_FLAG_VALIDATION = {
    "ok": True,
    "issues": [{"code": "no_framework_link", "severity": "flag", "message": "advisory", "segment_index": None}],
}


class Gate(unittest.TestCase):
    def test_errors_block_export(self):
        ok, reasons = can_export(ERROR_VALIDATION, _segments())
        self.assertFalse(ok)
        self.assertTrue(any("unresolved error" in r for r in reasons))

    def test_unreviewed_flag_blocks_export(self):
        ok, reasons = can_export(FLAG_VALIDATION, _segments())
        self.assertFalse(ok)
        self.assertTrue(any("needs review on segment 1" in r for r in reasons))

    def test_reviewed_flag_allows_export(self):
        segs = accept_flag(_segments(), 1)
        ok, reasons = can_export(FLAG_VALIDATION, segs)
        self.assertTrue(ok, msg=str(reasons))

    def test_document_level_flag_is_advisory_not_blocking(self):
        ok, _ = can_export(DOC_FLAG_VALIDATION, _segments())
        self.assertTrue(ok)


class Edits(unittest.TestCase):
    def test_apply_edit_marks_reviewed(self):
        segs = apply_edit(_segments(), 0, "C-0420 built a wide-based tower with a peer.")
        self.assertEqual(segs[0]["text"], "C-0420 built a wide-based tower with a peer.")
        self.assertTrue(segs[0]["reviewed"])

    def test_reject_removes_segment(self):
        segs = reject_flag(_segments(), 1)
        self.assertEqual(len(segs), 1)
        self.assertEqual(segs[0]["type"], "observation")

    def test_edits_do_not_mutate_input(self):
        original = _segments()
        apply_edit(original, 0, "changed")
        self.assertEqual(original[0]["text"], "C-0420 built a tower.")


if __name__ == "__main__":
    unittest.main()
