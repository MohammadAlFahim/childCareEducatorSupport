// Sample draft fixture matching the API's /drafts response, so the review UI is fully demoable
// without Docker/Postgres. Mirrors the real bge-grounded demo output, plus two deliberately
// flagged segments (an unsupported framework claim and a fabricated milestone) so the
// accept/reject + "ready to export" gate can be exercised.

import type { Draft } from "./types";

export const SAMPLE_DRAFT: Draft = {
  draft_id: undefined, // sample → no server id
  status: "in_review",
  title: "Learning observation — C-0420",
  summary: "Persisted with a block-building problem and negotiated roles with a peer.",
  segments: [
    {
      index: 0,
      type: "observation",
      text: "C-0420 built a tall block tower with a peer. When it fell, C-0420 said it needed to be fatter at the bottom, rebuilt it with a wider base, then invited a friend to add a roof.",
      citations: [],
    },
    {
      index: 1,
      type: "framework_claim",
      text: "C-0420 showed persistence and problem-solving — testing an idea, noticing why it failed, and adapting their approach.",
      citations: [{ source_id: "S2", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 4: Children are confident and involved learners" }],
    },
    {
      index: 2,
      type: "framework_claim",
      text: "C-0420 used language purposefully to negotiate roles when inviting a friend to add the roof.",
      citations: [{ source_id: "S4", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 5: Children are effective communicators" }],
    },
    {
      index: 3,
      type: "framework_claim",
      text: "This also reflects expected numeracy benchmarks for this age group.",
      unsupported: true,
      citations: [],
    },
    {
      index: 4,
      type: "observation",
      text: "C-0420 can now count to twenty for the first time.",
      citations: [],
    },
    {
      index: 5,
      type: "next_step",
      text: "Offer construction materials of varying weights and ask 'what would happen if...' questions to extend C-0420's hypothesising.",
      citations: [],
    },
  ],
  sources: [
    { label: "S1", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 2: Children are connected with and contribute to their world", doc_type: "eylf", version_label: "SYN-EYLF-v2.0", content: "Children develop a sense of belonging to groups and communities and an understanding of the reciprocal rights and responsibilities necessary for active community participation." },
    { label: "S2", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 4: Children are confident and involved learners", doc_type: "eylf", version_label: "SYN-EYLF-v2.0", content: "Children develop dispositions for learning such as curiosity, cooperation, confidence, creativity, commitment, enthusiasm, persistence, imagination and reflexivity." },
    { label: "S3", citation_ref: "NQS (SYNTHETIC) — Quality Area 3: Physical environment", doc_type: "nqs", version_label: "SYN-NQS-2018", content: "The service environment is inclusive, promotes competence and supports exploration and play-based learning." },
    { label: "S4", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 5: Children are effective communicators", doc_type: "eylf", version_label: "SYN-EYLF-v2.0", content: "Children interact verbally and non-verbally with others for a range of purposes, and use language to communicate and negotiate roles in play." },
    { label: "S5", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 3: Children have a strong sense of wellbeing", doc_type: "eylf", version_label: "SYN-EYLF-v2.0", content: "Children become strong in their social, emotional and mental wellbeing and take increasing responsibility for their own health and physical wellbeing." },
    { label: "S6", citation_ref: "EYLF v2.0 (SYNTHETIC) — Outcome 1: Children have a strong sense of identity", doc_type: "eylf", version_label: "SYN-EYLF-v2.0", content: "Children feel safe, secure and supported, and develop their emerging autonomy, inter-dependence, resilience and sense of agency." },
  ],
  validation: {
    ok: true,
    has_flags: true,
    issues: [
      { code: "unsupported_claim", severity: "flag", message: "Framework claim marked unsupported — educator to confirm.", segment_index: 3 },
      { code: "milestone_unsupported", severity: "flag", message: 'Developmental-milestone claim not traceable to the educator\'s notes: "C-0420 can now count to twenty for the first time." — educator to confirm.', segment_index: 4 },
    ],
  },
  model_id: "sample-fixture",
  prompt_version: "obs-v1",
  source_versions_used: [{ version_label: "SYN-EYLF-v2.0" }, { version_label: "SYN-NQS-2018" }],
};

export const SAMPLE_INTAKE = {
  child_code: "C-0420",
  room: "Possums",
  activity: "Indoor block play",
  age_group: "3-5 years",
  quick_notes:
    "Built a tall block tower with a peer. It fell over. Said it needs to be fatter at the bottom, rebuilt it with a wider base, then invited a friend to add a roof.",
};
