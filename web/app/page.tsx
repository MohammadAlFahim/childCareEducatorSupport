"use client";

import { useState } from "react";
import type { Draft, IntakeValues } from "@/lib/types";
import { generateDraft } from "@/lib/api";
import { SAMPLE_DRAFT } from "@/lib/sample";
import { IntakeForm } from "@/components/IntakeForm";
import { DraftReview } from "@/components/DraftReview";

const cloneSample = (): Draft => JSON.parse(JSON.stringify(SAMPLE_DRAFT));

export default function Home() {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [mode, setMode] = useState<"live" | "sample">("sample");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  async function handleGenerate(values: IntakeValues) {
    setBusy(true);
    setNotice(null);
    try {
      const result = await generateDraft(values);
      setDraft(result);
      setMode("live");
    } catch {
      setDraft(cloneSample());
      setMode("sample");
      setNotice("Live API unreachable — showing a labelled sample draft so you can try the review flow. Start the API + Postgres for live drafts.");
    } finally {
      setBusy(false);
    }
  }

  function handleLoadSample() {
    setDraft(cloneSample());
    setMode("sample");
    setNotice("Sample draft (no API call).");
  }

  return (
    <main className="mx-auto w-full max-w-6xl px-6 py-8">
      <header className="mb-6">
        <h1 className="text-xl font-bold text-slate-900">Childcare learning observations</h1>
        <p className="text-sm text-slate-500">
          Grounded drafts linked to EYLF / NQS, with inline citations and educator review before export.
        </p>
        <p className="mt-2 inline-block rounded bg-amber-100 px-2 py-1 text-[11px] font-medium text-amber-800">
          ⚠ Development build — grounded in SYNTHETIC framework stand-ins. Not for real records.
        </p>
      </header>

      {!draft ? (
        <div className="max-w-2xl">
          <IntakeForm onGenerate={handleGenerate} onLoadSample={handleLoadSample} busy={busy} />
        </div>
      ) : (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <button
              onClick={() => { setDraft(null); setNotice(null); }}
              className="text-sm text-slate-600 hover:text-slate-900 hover:underline"
            >
              ← New observation
            </button>
            <span className={`rounded-full px-2.5 py-1 text-xs font-medium ${mode === "live" ? "bg-blue-100 text-blue-700" : "bg-slate-100 text-slate-600"}`}>
              {mode === "live" ? "live API" : "sample data"}
            </span>
          </div>
          {notice && <p className="rounded-md bg-slate-100 p-2 text-xs text-slate-600">{notice}</p>}
          <DraftReview draft={draft} setDraft={setDraft} mode={mode} />
        </div>
      )}
    </main>
  );
}
