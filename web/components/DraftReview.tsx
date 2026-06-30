"use client";

import { useMemo, useState } from "react";
import type { Draft } from "@/lib/types";
import { canExport, issuesForSegment } from "@/lib/gate";
import { exportDraft, type ExportResult } from "@/lib/api";
import { SegmentCard } from "./SegmentCard";
import { SourcePanel } from "./SourcePanel";

export function DraftReview({ draft, setDraft, mode }: { draft: Draft; setDraft: (d: Draft) => void; mode: "live" | "sample" }) {
  const [highlighted, setHighlighted] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [exportMsg, setExportMsg] = useState<{ kind: "ok" | "err"; text: string; result?: ExportResult } | null>(null);

  const gate = useMemo(() => canExport(draft.validation, draft.segments), [draft]);

  const mutate = (index: number, fn: (segs: Draft["segments"]) => Draft["segments"]) => {
    setExportMsg(null);
    setDraft({ ...draft, segments: fn(draft.segments.map((s) => ({ ...s }))) });
  };
  const accept = (i: number) => mutate(i, (s) => ((s[i].reviewed = true), s));
  const reject = (i: number) => mutate(i, (s) => ((s[i].reviewed = true), (s[i].removed = true), s));
  const edit = (i: number, text: string) => mutate(i, (s) => ((s[i].text = text), (s[i].reviewed = true), s));

  async function handleExport() {
    setExporting(true);
    setExportMsg(null);
    try {
      if (mode === "live" && draft.draft_id) {
        const result = await exportDraft(draft.draft_id, "both");
        setExportMsg({ kind: "ok", text: `Exported ${result.exports.length} file(s) into the portfolio.`, result });
      } else {
        await new Promise((r) => setTimeout(r, 400));
        setExportMsg({
          kind: "ok",
          text: "Ready to export. In live mode (API + Postgres) this files a branded PDF + DOCX into the child's portfolio with educator attribution and pinned source versions.",
        });
      }
      setDraft({ ...draft, status: "exported" });
    } catch (e) {
      setExportMsg({ kind: "err", text: (e as Error).message });
    } finally {
      setExporting(false);
    }
  }

  const visibleSegments = draft.segments;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1fr_22rem]">
      <section className="space-y-3">
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">{draft.title}</h2>
              {draft.summary && <p className="mt-0.5 text-sm text-slate-500">{draft.summary}</p>}
            </div>
            <StatusBadge status={draft.status} />
          </div>
          <ValidationSummary validation={draft.validation} segments={draft.segments} />
        </div>

        {visibleSegments.map((seg) => (
          <SegmentCard
            key={seg.index}
            segment={seg}
            issues={issuesForSegment(draft.validation, seg.index)}
            highlighted={highlighted}
            onAccept={accept}
            onReject={reject}
            onEdit={edit}
            onHoverCitation={setHighlighted}
          />
        ))}

        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-slate-800">Ready to export?</h3>
              {gate.ready ? (
                <p className="text-xs text-emerald-600">All checks resolved — this can be exported.</p>
              ) : (
                <ul className="mt-1 list-inside list-disc text-xs text-amber-700">
                  {gate.reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}
            </div>
            <button
              onClick={handleExport}
              disabled={!gate.ready || exporting}
              className="shrink-0 rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-500 disabled:cursor-not-allowed disabled:bg-slate-300"
            >
              {exporting ? "Exporting…" : "Export to portfolio"}
            </button>
          </div>
          {exportMsg && (
            <p className={`mt-3 rounded-md p-2 text-xs ${exportMsg.kind === "ok" ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>
              {exportMsg.text}
              {exportMsg.result?.exports?.map((e) => (
                <span key={e.export_id} className="mt-1 block font-mono text-[10px] text-emerald-600">
                  {e.format.toUpperCase()} · {e.file_ref} · sha256:{e.checksum.slice(0, 12)}…
                </span>
              ))}
            </p>
          )}
          <p className="mt-3 border-t border-slate-100 pt-2 text-[11px] text-slate-400">
            Grounded in {(draft.source_versions_used ?? []).map((v) => v.version_label).join(", ") || "—"} · model{" "}
            {draft.model_id ?? "—"} · prompt {draft.prompt_version ?? "—"}. Nothing is final without educator review + explicit export.
          </p>
        </div>
      </section>

      <div className="lg:sticky lg:top-4 lg:self-start">
        <SourcePanel sources={draft.sources} highlighted={highlighted} onHover={setHighlighted} />
      </div>
    </div>
  );
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    in_review: "bg-amber-100 text-amber-700",
    ready: "bg-blue-100 text-blue-700",
    exported: "bg-emerald-100 text-emerald-700",
    draft: "bg-slate-100 text-slate-600",
  };
  return <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${map[status] ?? map.draft}`}>{status.replace("_", " ")}</span>;
}

function ValidationSummary({ validation, segments }: { validation: Draft["validation"]; segments: Draft["segments"] }) {
  const errors = validation.issues.filter((i) => i.severity === "error").length;
  const flags = validation.issues.filter((i) => i.severity === "flag").length;
  const unresolved = validation.issues.filter(
    (i) => i.severity === "flag" && i.segment_index !== null && !segments[i.segment_index]?.reviewed,
  ).length;
  const flagClass = unresolved ? "bg-amber-100 text-amber-700" : "bg-slate-100 text-slate-600";
  const flagText = unresolved ? `${unresolved} flag(s) to review` : flags ? "flags resolved ✓" : "no flags";
  return (
    <div className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3 text-xs">
      <span className={`rounded px-2 py-1 ${errors ? "bg-red-100 text-red-700" : "bg-emerald-100 text-emerald-700"}`}>
        {errors ? `${errors} error(s)` : "citations resolve ✓"}
      </span>
      <span className={`rounded px-2 py-1 ${flagClass}`}>{flagText}</span>
    </div>
  );
}
