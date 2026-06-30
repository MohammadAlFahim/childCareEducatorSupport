"use client";

import { useState } from "react";
import type { Issue, Segment } from "@/lib/types";

const TYPE_META: Record<string, { label: string; accent: string }> = {
  observation: { label: "Observation", accent: "border-l-slate-300" },
  framework_claim: { label: "Framework link", accent: "border-l-blue-400" },
  next_step: { label: "Next step", accent: "border-l-emerald-400" },
};

export function SegmentCard({
  segment,
  issues,
  highlighted,
  onAccept,
  onReject,
  onEdit,
  onHoverCitation,
}: {
  segment: Segment;
  issues: Issue[];
  highlighted: string | null;
  onAccept: (i: number) => void;
  onReject: (i: number) => void;
  onEdit: (i: number, text: string) => void;
  onHoverCitation: (label: string | null) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draftText, setDraftText] = useState(segment.text);
  const meta = TYPE_META[segment.type] ?? TYPE_META.observation;
  const flags = issues;
  const needsReview = flags.length > 0 && !segment.reviewed;

  if (segment.removed) {
    return (
      <div className="rounded-md border border-dashed border-slate-200 bg-slate-50 p-3 text-sm text-slate-400 line-through">
        {meta.label}: removed from record
      </div>
    );
  }

  return (
    <div className={`rounded-md border border-slate-200 border-l-4 ${meta.accent} bg-white p-3`}>
      <div className="mb-1 flex items-center justify-between">
        <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">{meta.label}</span>
        <div className="flex items-center gap-2">
          {segment.reviewed && (
            <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">reviewed</span>
          )}
          {!editing && (
            <button onClick={() => { setDraftText(segment.text); setEditing(true); }} className="text-xs text-slate-500 hover:text-slate-800 hover:underline">
              Edit
            </button>
          )}
        </div>
      </div>

      {editing ? (
        <div className="space-y-2">
          <textarea
            className="w-full resize-none rounded-md border border-slate-300 p-2 text-sm focus:border-slate-500 focus:outline-none"
            rows={3}
            value={draftText}
            onChange={(e) => setDraftText(e.target.value)}
          />
          <div className="flex gap-2">
            <button onClick={() => { onEdit(segment.index, draftText); setEditing(false); }} className="rounded bg-slate-900 px-3 py-1 text-xs font-medium text-white hover:bg-slate-700">
              Save
            </button>
            <button onClick={() => setEditing(false)} className="rounded border border-slate-300 px-3 py-1 text-xs text-slate-600 hover:bg-slate-50">
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <p className="text-sm leading-relaxed text-slate-800">
          {segment.text}{" "}
          {segment.citations.map((c) => {
            const active = highlighted === c.source_id;
            return (
              <button
                key={c.source_id}
                title={c.citation_ref ?? c.source_id}
                onMouseEnter={() => onHoverCitation(c.source_id)}
                onMouseLeave={() => onHoverCitation(null)}
                onClick={() => onHoverCitation(active ? null : c.source_id)}
                className={`mx-0.5 rounded px-1.5 py-0.5 align-middle font-mono text-[10px] font-semibold ${
                  active ? "bg-blue-600 text-white" : "bg-blue-100 text-blue-800 hover:bg-blue-200"
                }`}
              >
                {c.source_id}
              </button>
            );
          })}
        </p>
      )}

      {needsReview && !editing && (
        <div className="mt-2 rounded-md border border-amber-300 bg-amber-50 p-2">
          {flags.map((f, i) => (
            <p key={i} className="text-xs text-amber-800">⚠ {f.message}</p>
          ))}
          <div className="mt-2 flex gap-2">
            <button onClick={() => onAccept(segment.index)} className="rounded bg-amber-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-amber-500">
              Accept (I confirm)
            </button>
            <button onClick={() => onReject(segment.index)} className="rounded border border-amber-400 px-2.5 py-1 text-xs font-medium text-amber-700 hover:bg-amber-100">
              Reject &amp; remove
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
