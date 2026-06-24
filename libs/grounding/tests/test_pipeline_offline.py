"""End-to-end offline pipeline test: chunk -> embed (fake) -> hybrid rank -> fuse -> rerank ->
stub generate -> parse -> validate. Proves the whole grounded path holds together with zero
network and zero heavy dependencies. Uses the real synthetic corpus in /data."""

import json
import os
import re
import unittest

from grounding.embeddings import FakeEmbedder
from grounding.generation import StubGenerator
from grounding.prompt import CaseInput
from grounding.rerank import IdentityReranker
from grounding.retrieval import finalize, fuse
from grounding.schema import parse_draft
from grounding.types import SourceChunk
from grounding.validator import validate_draft
from grounding.chunking import chunk_source

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data")
_WORD = re.compile(r"[a-z0-9']+")


def _cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


def _load_chunks():
    chunks: dict[str, SourceChunk] = {}
    for fname in ("eylf.json", "nqs.json"):
        with open(os.path.join(DATA_DIR, "frameworks", fname), encoding="utf-8") as fh:
            src = json.load(fh)
        for i, rec in enumerate(chunk_source(src)):
            cid = f"{src['doc_type']}-{i}"
            chunks[cid] = SourceChunk(
                chunk_id=cid,
                source_version_id=src["version_label"],
                doc_type=src["doc_type"],
                version_label=src["version_label"],
                citation_ref=rec.citation_ref,
                heading_path=rec.heading_path,
                content=rec.content,
                page_ref=rec.page_ref,
            )
    return chunks


class OfflinePipeline(unittest.TestCase):
    def test_full_path_runs_and_is_grounded(self):
        chunks = _load_chunks()
        self.assertGreater(len(chunks), 5)

        embedder = FakeEmbedder(dim=256)
        ids = list(chunks)
        doc_vecs = embedder.embed_documents([chunks[c].content for c in ids])

        case = CaseInput(
            child_code="C-0420",
            room="Possums",
            activity="Indoor block play",
            quick_notes=(
                "C-0420 built a tall block tower with a peer. The tower fell. C-0420 said it needs "
                "to be fatter at the bottom and rebuilt with a wider base, then invited a friend to add a roof."
            ),
            age_group="3-5 years",
        )
        query = f"{case.activity} {case.quick_notes}"

        # Dense ranking via fake cosine.
        qv = embedder.embed_query(query)
        dense = sorted(ids, key=lambda c: _cosine(qv, doc_vecs[ids.index(c)]), reverse=True)[:20]
        # Sparse ranking via lexical overlap.
        q_terms = set(_WORD.findall(query.lower()))
        sparse = sorted(
            ids, key=lambda c: len(q_terms & set(_WORD.findall(chunks[c].content.lower()))), reverse=True
        )[:20]

        fused = fuse(chunks, dense, sparse)
        top = finalize(query, fused, IdentityReranker(), top_k=6)

        # Labels are assigned S1..Sk in display order.
        self.assertTrue(all(rc.label.startswith("S") for rc in top))
        self.assertEqual(top[0].label, "S1")

        provided_labels = [rc.label for rc in top]
        payload = StubGenerator().generate_observation(case, top)
        draft = parse_draft(payload, model_id="stub-generator", prompt_version="obs-v1")

        result = validate_draft(draft, provided_labels, case.quick_notes)
        self.assertTrue(result.ok, msg=str(result.as_dict()))
        # Every citation the stub emitted resolves to a provided label.
        for seg in draft.segments:
            for cite in seg.citations:
                self.assertIn(cite.source_id, provided_labels)


if __name__ == "__main__":
    unittest.main()
