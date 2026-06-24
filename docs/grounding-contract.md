# The grounding & citation contract

This is the core of the product. It is enforced by code, not by prompt wording alone.

## Structured generation
The model is given the reranked chunks, each tagged with a stable ID (`S1`, `S2`, …) plus its
`citation_ref` (e.g. *"EYLF v2.0 — Outcome 4: Children are confident and involved learners"*) and
its `source_version`. The model must return JSON via a strict tool schema (see
`grounding/schema.py`). The observation is an array of **segments**, each typed:

- `observation` — what the child actually did/said. Sourced from the educator's notes.
  Must NOT introduce developmental milestones that aren't in the notes.
- `framework_claim` — links the learning to EYLF/MTOP/NQS. **Must** carry ≥1 `citation` whose
  `source_id` is drawn ONLY from the provided chunk set.
- `next_step` — suggested next steps for the educator (not a framework claim).

Any framework claim the model wants to make but cannot ground → `unsupported: true`. Rendered as
**"⚠ unsupported — educator to confirm"**, never silently dropped, never fabricated.

## Deterministic validation (runs in code, after generation)
Implemented in `grounding/validator.py`; this is also the Phase 3 harness, built early.

1. **Citations resolve** — every `citation.source_id` exists in the provided chunk set. A
   hallucinated ID is a hard failure.
2. **No uncited framework claims** — every `framework_claim` segment has ≥1 citation OR is marked
   `unsupported`. Otherwise flagged.
3. **No fabricated child milestones** — `observation`/`next_step` text is scanned for
   developmental-milestone language; any milestone claim that doesn't trace (token-overlap) to the
   educator's notes is flagged "⚠ unsupported — educator to confirm." We never invent a child's
   development.
4. **Schema valid** — output parses into the typed `Draft`.

A draft with any failed/flagged check is surfaced to the educator with the flags visible. Nothing
is final without human review + explicit export (the "ready to export" gate, Phase 2).

## Audit / provenance (per draft, immutable)
Each draft snapshots: the inputs, the exact `source_version` IDs used, the retrieval config, the
model ID, and the `prompt_version`. Citations are also persisted relationally (`draft_citations`)
so resolution can be re-verified later even if the prompt changes.

## Pseudonymisation
The generation call uses the child's code/initials by default — never the full name. This is the
single sanctioned egress and it must not carry identifying data.
