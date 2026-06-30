// Thin API client. Children's data goes straight from the authenticated client to the AU API
// (never through web SSR/edge) — see docs/architecture.md. Phase 1/2 is unauthenticated locally.

import type { Draft, IntakeValues } from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL || "http://localhost:8000";

export async function generateDraft(values: IntakeValues): Promise<Draft> {
  const res = await fetch(`${API_BASE}/drafts`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(values),
  });
  if (!res.ok) throw new Error(`generate failed: ${res.status}`);
  return res.json();
}

export interface ExportResult {
  draft_id: string;
  status: string;
  exports: { export_id: string; format: string; file_ref: string; checksum: string }[];
  portfolio_item_id: string;
}

export async function exportDraft(draftId: string, format: "pdf" | "docx" | "both"): Promise<ExportResult> {
  const res = await fetch(`${API_BASE}/drafts/${draftId}/export`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ format }),
  });
  if (res.status === 409) {
    const body = await res.json();
    throw new Error(`Not ready to export: ${(body?.detail?.reasons || []).join("; ")}`);
  }
  if (!res.ok) throw new Error(`export failed: ${res.status}`);
  return res.json();
}

export { API_BASE };
