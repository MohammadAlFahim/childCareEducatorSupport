"use client";

import type { Source } from "@/lib/types";

export function SourcePanel({
  sources,
  highlighted,
  onHover,
}: {
  sources: Source[];
  highlighted: string | null;
  onHover: (label: string | null) => void;
}) {
  return (
    <aside className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
      <h3 className="mb-1 text-sm font-semibold text-slate-800">Sources</h3>
      <p className="mb-3 text-xs text-slate-400">What the model was given to cite. Click a [S#] citation to highlight.</p>
      <ol className="space-y-2">
        {sources.map((s) => {
          const active = highlighted === s.label;
          return (
            <li
              key={s.label}
              id={`source-${s.label}`}
              onMouseEnter={() => onHover(s.label)}
              onMouseLeave={() => onHover(null)}
              className={`rounded-md border p-2 text-xs transition-colors ${
                active ? "border-blue-400 bg-blue-50" : "border-slate-200 bg-slate-50"
              }`}
            >
              <div className="flex items-center gap-2">
                <span className="rounded bg-blue-600 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                  {s.label}
                </span>
                <span className="font-medium text-slate-700">{s.citation_ref}</span>
              </div>
              <div className="mt-1 text-slate-500">
                <span className="font-mono text-[10px] uppercase text-slate-400">{s.version_label}</span> — {s.content}
              </div>
            </li>
          );
        })}
      </ol>
    </aside>
  );
}
