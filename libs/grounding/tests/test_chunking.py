import unittest

from grounding.chunking import chunk_source, chunk_text, estimate_tokens

SOURCE = {
    "doc_type": "eylf",
    "sections": [
        {
            "heading_path": ["Outcome 4", "Confident and involved learners"],
            "citation_ref": "EYLF (SYNTHETIC) — Outcome 4",
            "page_ref": "p.43",
            "text": "Children develop curiosity and persistence. They solve problems and experiment.",
        }
    ],
}


class Chunking(unittest.TestCase):
    def test_chunk_source_preserves_citation_metadata(self):
        records = chunk_source(SOURCE)
        self.assertEqual(len(records), 1)
        rec = records[0]
        self.assertEqual(rec.citation_ref, "EYLF (SYNTHETIC) — Outcome 4")
        self.assertEqual(rec.heading_path, ("Outcome 4", "Confident and involved learners"))
        self.assertEqual(rec.page_ref, "p.43")
        self.assertGreater(rec.token_count, 0)

    def test_long_text_splits_with_overlap(self):
        sentence = "The child explored the materials carefully and described what happened. "
        long_text = sentence * 60  # well over the target window
        chunks = chunk_text(long_text, target_tokens=120, overlap_tokens=20)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            # Each chunk should be in a sane size range (allowing the overlap slack).
            self.assertLessEqual(estimate_tokens(c), 200)

    def test_empty_text_yields_no_chunks(self):
        self.assertEqual(chunk_text("   "), [])


if __name__ == "__main__":
    unittest.main()
