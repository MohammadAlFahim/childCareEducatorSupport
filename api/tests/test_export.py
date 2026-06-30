"""Tests for the export block builder (pure; no fpdf2/python-docx needed). The actual PDF/DOCX
byte rendering is smoke-tested only when those libraries are installed."""

import sys
import unittest
from pathlib import Path

# Make `app` importable when run from the repo root or from api/.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.export import build_blocks  # noqa: E402

DOC = {
    "title": "Learning observation — C-0420",
    "summary": "Persisted with a block-building problem.",
    "segments": [
        {"type": "observation", "text": "C-0420 built a tower."},
        {"type": "framework_claim", "text": "Shows persistence.", "citations": [{"source_id": "S2", "citation_ref": "EYLF Outcome 4"}]},
        {"type": "framework_claim", "text": "Unclear link.", "unsupported": True, "citations": []},
        {"type": "next_step", "text": "Offer varied materials."},
    ],
    "sources": [{"label": "S2", "citation_ref": "EYLF Outcome 4", "version_label": "SYN-EYLF-v2.0"}],
    "meta": {
        "child_code": "C-0420", "room": "Possums", "educator": "Jo Educator",
        "reviewed_at": "2026-01-01 09:00 UTC", "model_id": "stub-generator",
        "prompt_version": "obs-v1", "source_versions_used": [{"version_label": "SYN-EYLF-v2.0"}],
        "is_synthetic": True,
    },
}


class BuildBlocks(unittest.TestCase):
    def setUp(self):
        self.blocks = build_blocks(DOC)
        self.styles = [s for s, _ in self.blocks]
        self.text = "\n".join(t for _, t in self.blocks)

    def test_has_title_and_banner_and_attribution(self):
        self.assertEqual(self.styles[0], "h1")
        self.assertIn("banner", self.styles)
        self.assertIn("attribution", self.styles)

    def test_inline_citation_marker_rendered(self):
        self.assertIn("[S2]", self.text)

    def test_unsupported_flag_rendered(self):
        self.assertTrue(any("unsupported — educator to confirm" in t for s, t in self.blocks if s == "framework_unsupported"))

    def test_sources_section_and_attribution_provenance(self):
        self.assertIn("Sources cited", self.text)
        self.assertIn("EYLF Outcome 4", self.text)
        self.assertIn("Jo Educator", self.text)
        self.assertIn("obs-v1", self.text)
        self.assertIn("SYN-EYLF-v2.0", self.text)

    def test_synthetic_notice_present(self):
        self.assertTrue(any("SYNTHETIC" in t for _, t in self.blocks))


class RenderSmoke(unittest.TestCase):
    def test_pdf_and_docx_bytes(self):
        try:
            from app.export import render_docx, render_pdf
            import fpdf  # noqa: F401
            import docx  # noqa: F401
        except ImportError:
            self.skipTest("fpdf2/python-docx not installed")
        pdf = render_pdf(DOC)
        docx_bytes = render_docx(DOC)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertGreater(len(docx_bytes), 0)


if __name__ == "__main__":
    unittest.main()
