"""End-to-end Phase 1 demo with NO infrastructure (no Docker, no network, no API key).

Drives the real `grounding` library over the real SYNTHETIC corpus in /data:
  chunk -> embed (fake) -> hybrid retrieve (fake dense + lexical sparse) -> RRF fuse ->
  rerank (identity) -> stub generate -> parse -> validate the grounding contract -> render.

This is the same pipeline the API runs; only the DB (persistence/retrieval) and the LLM are
swapped for in-memory + deterministic stand-ins. For real semantic retrieval and prose, run the
API with EMBEDDING_PROVIDER=bge + an Anthropic key (see README).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(ROOT / "libs" / "grounding"))
sys.path.insert(0, str(ROOT / "api"))  # for app.export (PDF/DOCX), used only with --export

from grounding.chunking import chunk_source            # noqa: E402
from grounding.embeddings import get_embedder           # noqa: E402
from grounding.generation import StubGenerator          # noqa: E402
from grounding.prompt import PROMPT_VERSION, CaseInput, retrieval_query  # noqa: E402
from grounding.rerank import get_reranker               # noqa: E402
from grounding.retrieval import finalize, fuse          # noqa: E402
from grounding.schema import parse_draft                # noqa: E402
from grounding.types import SourceChunk                 # noqa: E402
from grounding.validator import enforce_unsupported, validate_draft  # noqa: E402

# Providers are env-driven so the same demo runs fully-offline (fake/identity) or with the real
# local models (bge). EMBEDDING_PROVIDER=bge RERANKER_PROVIDER=bge python scripts/run_demo.py
EMBEDDING_PROVIDER = os.environ.get("EMBEDDING_PROVIDER", "fake")
EMBEDDING_MODEL = os.environ.get("EMBEDDING_MODEL", "BAAI/bge-base-en-v1.5")
RERANKER_PROVIDER = os.environ.get("RERANKER_PROVIDER", "identity")
RERANKER_MODEL = os.environ.get("RERANKER_MODEL", "BAAI/bge-reranker-base")
HF_CACHE_DIR = os.environ.get("HF_CACHE_DIR", str(ROOT / ".hf_cache"))

_WORD = re.compile(r"[a-z0-9']+")


def load_corpus() -> dict[str, SourceChunk]:
    chunks: dict[str, SourceChunk] = {}
    for fname in ("eylf.json", "nqs.json", "national_regulations.json"):
        src = json.loads((DATA / "frameworks" / fname).read_text(encoding="utf-8"))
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
    query = retrieval_query(case)
    qv = embedder.embed_query(query)
    dense = sorted(ids, key=lambda c: sum(a * b for a, b in zip(qv, doc_vecs[ids.index(c)])), reverse=True)[:candidates]
    q_terms = set(_WORD.findall(query.lower()))
    sparse = sorted(ids, key=lambda c: len(q_terms & set(_WORD.findall(chunks[c].content.lower()))), reverse=True)[:candidates]
    fused = fuse(chunks, dense, sparse)
    return finalize(query, fused, reranker, top_k)


def render(draft, result, top):
    label_ref = {rc.label: rc.chunk.citation_ref for rc in top}
    type_tag = {"observation": "OBSERVATION", "framework_claim": "FRAMEWORK ", "next_step": "NEXT STEP "}

    print("=" * 78)
    print(f"DRAFT: {draft.title}")
    if draft.summary:
        print(f"summary: {draft.summary}")
    print(f"(model={draft.model_id}  prompt={draft.prompt_version})")
    print("-" * 78)
    for seg in draft.segments:
        cites = " ".join(f"[{c.source_id}]" for c in seg.citations)
        flag = "  ⚠ unsupported — educator to confirm" if seg.unsupported else ""
        print(f"  {type_tag.get(seg.type.value, seg.type.value)} | {seg.text} {cites}{flag}".rstrip())
    print("-" * 78)

    v = result.as_dict()
    print(f"VALIDATION: ok={v['ok']}  has_flags={v['has_flags']}")
    for issue in v["issues"]:
        print(f"   - [{issue['severity']}] {issue['code']}: {issue['message']}")
    if not v["issues"]:
        print("   (no issues — every framework claim resolves to a provided source)")
    print("-" * 78)

    print("SOURCE PANEL (what the model was given to cite):")
    for rc in top:
        snippet = rc.chunk.content[:96].replace("\n", " ")
        print(f"   [{rc.label}] {label_ref[rc.label]}")
        print(f"        v={rc.chunk.version_label}  \"{snippet}...\"")
    print("=" * 78)


def build_export_doc(draft, top, case) -> dict:
    label_ref = {rc.label: rc.chunk.citation_ref for rc in top}
    segments = [
        {
            "type": seg.type.value,
            "text": seg.text,
            "unsupported": seg.unsupported,
            "citations": [{"source_id": c.source_id, "citation_ref": label_ref.get(c.source_id)} for c in seg.citations],
        }
        for seg in draft.segments
    ]
    sources = [{"label": rc.label, "citation_ref": rc.chunk.citation_ref, "version_label": rc.chunk.version_label} for rc in top]
    versions = [{"version_label": v} for v in sorted({rc.chunk.version_label for rc in top})]
    return {
        "title": draft.title,
        "summary": draft.summary,
        "segments": segments,
        "sources": sources,
        "meta": {
            "child_code": case.child_code, "room": case.room, "activity": case.activity,
            "age_group": case.age_group, "educator": "Demo Educator",
            "reviewed_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "model_id": draft.model_id, "prompt_version": draft.prompt_version,
            "source_versions_used": versions, "is_synthetic": True,
        },
    }


def write_exports(doc, name: str) -> None:
    from app.export import render_docx, render_pdf  # lazy: needs fpdf2 + python-docx

    out = ROOT / "_exports"
    out.mkdir(exist_ok=True)
    (out / f"{name}.pdf").write_bytes(render_pdf(doc))
    (out / f"{name}.docx").write_bytes(render_docx(doc))
    print(f"\nExported -> {out / (name + '.pdf')}")
    print(f"Exported -> {out / (name + '.docx')}")


# One sample per document type. Incident omits parent notification and QIP omits a concrete goal,
# so the doc-type completeness guardrails visibly fire.
SAMPLE_CASES = {
    "observation": CaseInput(
        child_code="C-0420", room="Possums", activity="Indoor block play", age_group="3-5 years",
        quick_notes=("Built a tall block tower with a peer. It fell over. Said it needs to be fatter at the "
                     "bottom, rebuilt it with a wider base, then invited a friend to add a roof."),
        document_type="observation"),
    "incident_record": CaseInput(
        child_code="C-0731", room="Joeys", activity="Outdoor play", age_group="2-3 years",
        quick_notes=("At about 10:30am during outdoor play, C-0731 tripped on the path and grazed their left "
                     "knee. The educator cleaned the graze and comforted C-0731."),
        document_type="incident_record"),
    "qip_section": CaseInput(
        child_code="(service-level)", room=None, activity="Service self-assessment", age_group=None,
        quick_notes=("Educators plan weekly experiences from children's interests and document learning, but "
                     "planning routines are inconsistent across rooms."),
        document_type="qip_section", focus="Quality Area 1"),
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="No-infra demo across all document types.")
    parser.add_argument("--doc-type", choices=list(SAMPLE_CASES), default="observation")
    parser.add_argument("--focus", default=None, help="e.g. 'Quality Area 2' for qip_section")
    parser.add_argument("--export", action="store_true", help="also render PDF + DOCX to _exports/")
    args = parser.parse_args(argv)

    chunks = load_corpus()
    embedder = get_embedder(EMBEDDING_PROVIDER, model=EMBEDDING_MODEL, dim=768, cache_dir=HF_CACHE_DIR)
    reranker = get_reranker(RERANKER_PROVIDER, model=RERANKER_MODEL, cache_dir=HF_CACHE_DIR)
    print(f"Loaded {len(chunks)} chunks from the SYNTHETIC corpus.")
    print(f"embedder={embedder.model_id}  reranker={reranker.model_id}\n")

    case = SAMPLE_CASES[args.doc_type]
    if args.focus:
        case.focus = args.focus
    print(f"DOCUMENT TYPE: {case.document_type}" + (f"  FOCUS: {case.focus}" if case.focus else ""))
    print(f"CASE: child={case.child_code}, activity={case.activity!r}")
    print(f"NOTES: {case.quick_notes}\n")

    top = retrieve(chunks, embedder, reranker, case)
    payload = StubGenerator().generate_observation(case, top)
    draft = parse_draft(payload, model_id="stub-generator", prompt_version=PROMPT_VERSION)
    labels = [rc.label for rc in top]
    first = validate_draft(draft, labels, case.quick_notes, document_type=case.document_type)
    draft = enforce_unsupported(draft, first)
    result = validate_draft(draft, labels, case.quick_notes, document_type=case.document_type)

    render(draft, result, top)
    if args.export:
        write_exports(build_export_doc(draft, top, case), case.document_type)
    return 0


if __name__ == "__main__":
    sys.exit(main())
