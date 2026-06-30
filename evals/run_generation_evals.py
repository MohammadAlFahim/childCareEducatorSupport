"""End-to-end generation eval (Phase 3).

Unlike run_evals.py (which checks fixed payloads), this runs the REAL pipeline over intake notes —
chunk the corpus -> embed -> hybrid retrieve -> generate -> parse -> validate — and asserts the
grounding contract holds on the *generated* output:

  - output parses against the schema            (d)
  - every citation resolves to a provided source (a)
  - no fabricated child milestones               (c)
  - no ERROR-level validation issues

Offline + deterministic by default (fake embedder, identity reranker, stub generator) so it is
CI-safe. Point it at the real stack to evaluate live generation:

  EMBEDDING_PROVIDER=bge RERANKER_PROVIDER=bge LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... \
    python evals/run_generation_evals.py
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "libs" / "grounding"))

from grounding.embeddings import get_embedder  # noqa: E402
from grounding.generation import AnthropicGenerator, StubGenerator  # noqa: E402
from grounding.prompt import PROMPT_VERSION, CaseInput  # noqa: E402
from grounding.rerank import get_reranker  # noqa: E402
from grounding.retrieval import finalize, fuse  # noqa: E402
from grounding.schema import DraftParseError, parse_draft  # noqa: E402
from grounding.types import SegmentType, SourceChunk  # noqa: E402
from grounding.chunking import chunk_source  # noqa: E402
from grounding.validator import validate_draft  # noqa: E402

DATA = ROOT / "data" / "frameworks"
_WORD = re.compile(r"[a-z0-9']+")

# Intake notes to evaluate. All are ordinary, well-grounded educator observations; the contract
# must hold on every generated draft.
CASES = [
    CaseInput("C-0420", "Possums", "Indoor block play", "Built a tall block tower with a peer. It fell. Said it needs to be fatter at the bottom, rebuilt with a wider base, then invited a friend to add a roof.", "3-5 years"),
    CaseInput("C-0731", "Joeys", "Outdoor play", "Walked slowly along the low balance beam with arms out, wobbled halfway, crouched to steady themselves, then finished and clapped.", "2-3 years"),
    CaseInput("C-0588", "Possums", "Table activity", "Sorted shells into big and small piles and counted each pile aloud, then lined them up from smallest to largest.", "3-5 years"),
]


def load_corpus() -> dict[str, SourceChunk]:
    chunks: dict[str, SourceChunk] = {}
    for fname in ("eylf.json", "nqs.json", "national_regulations.json"):
        src = json.loads((DATA / fname).read_text(encoding="utf-8"))
        for i, rec in enumerate(chunk_source(src)):
            cid = f"{src['doc_type']}-{i}"
            chunks[cid] = SourceChunk(
                chunk_id=cid, source_version_id=src["version_label"], doc_type=src["doc_type"],
                version_label=src["version_label"], citation_ref=rec.citation_ref,
                heading_path=rec.heading_path, content=rec.content, page_ref=rec.page_ref,
            )
    return chunks


def retrieve(chunks, embedder, reranker, case, top_k=6, candidates=20):
    ids = list(chunks)
    doc_vecs = embedder.embed_documents([chunks[c].content for c in ids])
    query = f"{case.activity} {case.quick_notes}"
    qv = embedder.embed_query(query)
    dense = sorted(ids, key=lambda c: sum(a * b for a, b in zip(qv, doc_vecs[ids.index(c)])), reverse=True)[:candidates]
    qt = set(_WORD.findall(query.lower()))
    sparse = sorted(ids, key=lambda c: len(qt & set(_WORD.findall(chunks[c].content.lower()))), reverse=True)[:candidates]
    return finalize(query, fuse(chunks, dense, sparse), reranker, top_k)


def build_generator():
    if os.environ.get("LLM_PROVIDER") == "anthropic" and os.environ.get("ANTHROPIC_API_KEY"):
        return AnthropicGenerator(api_key=os.environ["ANTHROPIC_API_KEY"], model_id=os.environ.get("LLM_MODEL", "claude-sonnet-4-6"))
    return StubGenerator()


def eval_case(chunks, embedder, reranker, generator, case) -> list[str]:
    top = retrieve(chunks, embedder, reranker, case)
    labels = [rc.label for rc in top]
    payload = generator.generate_observation(case, top)
    try:
        draft = parse_draft(payload, model_id=generator.model_id, prompt_version=PROMPT_VERSION)
    except DraftParseError as exc:
        return [f"(d) generated output failed schema parsing: {exc}"]

    result = validate_draft(draft, labels, case.quick_notes)
    codes = {i.code for i in result.issues}
    failures: list[str] = []
    if not result.ok:
        errs = [i.message for i in result.issues if i.severity == "error"]
        failures.append(f"validation has ERROR(s): {errs}")
    if "citation_unresolved" in codes:
        failures.append("(a) a generated citation does not resolve to a provided source")
    if "milestone_unsupported" in codes:
        failures.append("(c) a fabricated developmental milestone was generated")
    # Sanity: at least one framework link was produced.
    if not any(s.type == SegmentType.FRAMEWORK_CLAIM for s in draft.segments):
        failures.append("no framework_claim segment was generated")
    return failures


def main() -> int:
    chunks = load_corpus()
    embedder = get_embedder(os.environ.get("EMBEDDING_PROVIDER", "fake"), model=os.environ.get("EMBEDDING_MODEL", "BAAI/bge-base-en-v1.5"), dim=768, cache_dir=os.environ.get("HF_CACHE_DIR", str(ROOT / ".hf_cache")))
    reranker = get_reranker(os.environ.get("RERANKER_PROVIDER", "identity"), model=os.environ.get("RERANKER_MODEL", "BAAI/bge-reranker-base"), cache_dir=os.environ.get("HF_CACHE_DIR", str(ROOT / ".hf_cache")))
    generator = build_generator()
    print(f"Generation eval — embedder={embedder.model_id}, reranker={reranker.model_id}, generator={generator.model_id}")
    print(f"Corpus: {len(chunks)} chunks. Cases: {len(CASES)}.")
    print("-" * 70)

    total_failures = 0
    for case in CASES:
        failures = eval_case(chunks, embedder, reranker, generator, case)
        print(f"{'PASS' if not failures else 'FAIL'}  {case.child_code} — {case.activity}")
        for f in failures:
            print(f"        - {f}")
        total_failures += len(failures)

    print("-" * 70)
    if total_failures:
        print(f"FAILED — {total_failures} contract violation(s) in generated output")
        return 1
    print("All generated drafts honoured the grounding contract.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
