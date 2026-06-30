"use client";

import { useState } from "react";
import type { IntakeValues } from "@/lib/types";
import { SAMPLE_INTAKE } from "@/lib/sample";

const field = "w-full rounded-md border border-slate-300 px-3 py-2 text-sm focus:border-slate-500 focus:outline-none";
const label = "block text-xs font-medium text-slate-600 mb-1";

export function IntakeForm({
  onGenerate,
  onLoadSample,
  busy,
}: {
  onGenerate: (v: IntakeValues) => void;
  onLoadSample: () => void;
  busy: boolean;
}) {
  const [v, setV] = useState<IntakeValues>(SAMPLE_INTAKE);
  const set = (k: keyof IntakeValues) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
    setV({ ...v, [k]: e.target.value });

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onGenerate(v);
      }}
      className="space-y-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
    >
      <h2 className="text-sm font-semibold text-slate-800">New observation</h2>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={label}>Child code (pseudonym)</label>
          <input className={field} value={v.child_code} onChange={set("child_code")} required />
        </div>
        <div>
          <label className={label}>Room</label>
          <input className={field} value={v.room} onChange={set("room")} />
        </div>
        <div>
          <label className={label}>Activity</label>
          <input className={field} value={v.activity} onChange={set("activity")} />
        </div>
        <div>
          <label className={label}>Age group</label>
          <input className={field} value={v.age_group} onChange={set("age_group")} />
        </div>
      </div>
      <div>
        <label className={label}>Quick notes (the only source of truth about the child)</label>
        <textarea className={`${field} h-28 resize-none`} value={v.quick_notes} onChange={set("quick_notes")} required />
      </div>
      <div className="flex items-center gap-2">
        <button
          type="submit"
          disabled={busy}
          className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 disabled:opacity-50"
        >
          {busy ? "Generating…" : "Generate draft"}
        </button>
        <button
          type="button"
          onClick={onLoadSample}
          disabled={busy}
          className="rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50"
        >
          Load sample
        </button>
      </div>
      <p className="text-xs text-slate-400">
        Pseudonymised by default — use a child code/initials, never a full name. Generate calls the
        AU API; if it&apos;s unreachable, a labelled sample draft is shown.
      </p>
    </form>
  );
}
