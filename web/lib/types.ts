// Mirrors the API draft response shape (api/app/service.py). `reviewed`/`removed` are
// client-only review state used by the gate; the backend tracks the same via versions.

export type SegmentType = "observation" | "framework_claim" | "next_step";

export interface Citation {
  source_id: string;
  citation_ref?: string | null;
  source_version_id?: string | null;
  chunk_id?: string | null;
}

export interface Segment {
  index: number;
  type: SegmentType;
  text: string;
  unsupported?: boolean;
  citations: Citation[];
  // client-only review state
  reviewed?: boolean;
  removed?: boolean;
}

export interface Source {
  label: string;
  citation_ref: string;
  doc_type?: string;
  version_label?: string;
  heading_path?: string[];
  content: string;
  page_ref?: string | null;
}

export interface Issue {
  code: string;
  severity: "error" | "flag";
  message: string;
  segment_index: number | null;
}

export interface Validation {
  ok: boolean;
  has_flags: boolean;
  issues: Issue[];
}

export interface Draft {
  draft_id?: string;
  case_id?: string;
  status: string;
  title: string;
  summary?: string | null;
  segments: Segment[];
  sources: Source[];
  validation: Validation;
  model_id?: string | null;
  prompt_version?: string | null;
  source_versions_used?: { source_version_id?: string; version_label: string }[];
}

export interface IntakeValues {
  child_code: string;
  room: string;
  activity: string;
  age_group: string;
  quick_notes: string;
}
