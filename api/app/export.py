"""Server-side export of a reviewed observation to PDF (fpdf2) and DOCX (python-docx).

Both renderers consume the same structured block list so the documents stay in sync. Every export
carries: inline citation markers, a Sources section (citation_ref + pinned version), educator
attribution + timestamp, the model/prompt provenance, and a clear DRAFT / SYNTHETIC notice.

Input `doc` shape (matches what the API stores/returns for a draft):
    {
      "title": str, "summary": str | None,
      "segments": [{"type","text","unsupported"?,"citations":[{"source_id","citation_ref"}]}],
      "sources":  [{"label","citation_ref","version_label"}],
      "meta": {"child_code","room","activity","age_group","educator","reviewed_at",
               "model_id","prompt_version","source_versions_used":[{"version_label"}],"is_synthetic"}
    }

PDF note: fpdf2 core fonts are Latin-1, so PDF text is transliterated to a Latin-1-safe form
(— -> -, ⚠ -> (!), smart quotes -> straight). DOCX keeps full Unicode. Production can embed a
Unicode TTF to drop the PDF transliteration.
"""

from __future__ import annotations

import io
from typing import Any

_TRANSLITERATE = {
    "—": "-", "–": "-", "‘": "'", "’": "'",
    "“": '"', "”": '"', "⚠": "(!)", "…": "...",
}


def _latin1(text: str) -> str:
    for uni, repl in _TRANSLITERATE.items():
        text = text.replace(uni, repl)
    return text.encode("latin-1", "replace").decode("latin-1")


def _citation_markers(seg: dict) -> str:
    labels = [c["source_id"] for c in seg.get("citations", [])]
    return (" " + " ".join(f"[{l}]" for l in labels)) if labels else ""


def build_blocks(doc: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (style, text) blocks shared by both renderers."""
    meta = doc.get("meta", {})
    blocks: list[tuple[str, str]] = []

    blocks.append(("h1", doc.get("title") or "Learning Observation"))
    if meta.get("is_synthetic", True):
        blocks.append(("banner", "DRAFT — generated with AI assistance, for educator review. "
                                 "Grounded in SYNTHETIC framework stand-ins; not a final record."))
    else:
        blocks.append(("banner", "DRAFT — generated with AI assistance, for educator review. Not a final record."))

    ident = [f"Child: {meta.get('child_code', '—')}"]
    if meta.get("room"):
        ident.append(f"Room: {meta['room']}")
    if meta.get("age_group"):
        ident.append(f"Age group: {meta['age_group']}")
    if meta.get("activity"):
        ident.append(f"Activity: {meta['activity']}")
    blocks.append(("meta", "   |   ".join(ident)))

    if doc.get("summary"):
        blocks.append(("summary", doc["summary"]))

    for seg in doc.get("segments", []):
        text = (seg.get("text") or "").strip() + _citation_markers(seg)
        stype = seg.get("type")
        if stype == "framework_claim":
            style = "framework_unsupported" if seg.get("unsupported") else "framework"
            if seg.get("unsupported"):
                text += "  ⚠ unsupported — educator to confirm"
        elif stype == "next_step":
            style = "next"
        else:
            style = "obs"
        blocks.append((style, text))

    sources = doc.get("sources", [])
    if sources:
        blocks.append(("sources_h", "Sources cited"))
        for s in sources:
            blocks.append(("source", f"[{s['label']}] {s['citation_ref']}  (version: {s.get('version_label', '')})"))

    versions = ", ".join(v.get("version_label", "") for v in meta.get("source_versions_used", [])) or "—"
    attribution = (
        f"Reviewed by {meta.get('educator') or 'educator (unassigned)'} on "
        f"{meta.get('reviewed_at') or '—'}. Drafted with AI assistance "
        f"(model: {meta.get('model_id', '—')}, prompt: {meta.get('prompt_version', '—')}). "
        f"Grounded in source versions: {versions}."
    )
    blocks.append(("attribution", attribution))
    return blocks


def render_pdf(doc: dict[str, Any]) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    epw = pdf.epw  # effective page width

    for style, text in build_blocks(doc):
        text = _latin1(text)
        if style == "h1":
            pdf.set_font("Helvetica", "B", 16)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(epw, 9, text)
            pdf.ln(1)
        elif style == "banner":
            pdf.set_font("Helvetica", "I", 9)
            pdf.set_text_color(170, 70, 0)
            pdf.multi_cell(epw, 5, text)
            pdf.ln(2)
        elif style == "meta":
            pdf.set_font("Helvetica", "", 10)
            pdf.set_text_color(80, 80, 80)
            pdf.multi_cell(epw, 5, text)
            pdf.ln(2)
        elif style == "summary":
            pdf.set_font("Helvetica", "I", 11)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(epw, 6, text)
            pdf.ln(1)
        elif style in ("obs", "framework", "framework_unsupported", "next"):
            pdf.set_font("Helvetica", "", 11)
            pdf.set_text_color(150, 60, 0) if style == "framework_unsupported" else pdf.set_text_color(0, 0, 0)
            label = {"obs": "", "framework": "", "framework_unsupported": "", "next": "Next step: "}[style]
            pdf.multi_cell(epw, 6, label + text)
            pdf.ln(1)
        elif style == "sources_h":
            pdf.ln(2)
            pdf.set_font("Helvetica", "B", 12)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(epw, 7, text)
        elif style == "source":
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(40, 40, 40)
            pdf.multi_cell(epw, 5, text)
        elif style == "attribution":
            pdf.ln(3)
            pdf.set_font("Helvetica", "I", 8)
            pdf.set_text_color(110, 110, 110)
            pdf.multi_cell(epw, 4, text)

    return bytes(pdf.output())


def render_docx(doc: dict[str, Any]) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor

    document = Document()
    for style, text in build_blocks(doc):
        if style == "h1":
            document.add_heading(text, level=1)
        elif style == "banner":
            p = document.add_paragraph()
            run = p.add_run(text)
            run.italic = True
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0xAA, 0x46, 0x00)
        elif style == "meta":
            p = document.add_paragraph()
            run = p.add_run(text)
            run.font.size = Pt(10)
            run.font.color.rgb = RGBColor(0x50, 0x50, 0x50)
        elif style == "summary":
            p = document.add_paragraph()
            p.add_run(text).italic = True
        elif style in ("obs", "framework", "framework_unsupported", "next"):
            p = document.add_paragraph()
            if style == "next":
                p.add_run("Next step: ").bold = True
            run = p.add_run(text)
            if style == "framework_unsupported":
                run.font.color.rgb = RGBColor(0x96, 0x3C, 0x00)
        elif style == "sources_h":
            document.add_heading(text, level=2)
        elif style == "source":
            document.add_paragraph(text, style="List Bullet")
        elif style == "attribution":
            p = document.add_paragraph()
            run = p.add_run(text)
            run.italic = True
            run.font.size = Pt(8)
            run.font.color.rgb = RGBColor(0x6E, 0x6E, 0x6E)

    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()
