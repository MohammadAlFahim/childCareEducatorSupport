# `data/` — grounding corpus

> ⚠️ **EVERYTHING HERE IS SYNTHETIC.** These are clearly-labelled stand-ins written for
> development so the app runs end-to-end. They are **not** the real EYLF / MTOP / NQS /
> National Law / National Regulations, and any "child" mentioned is fictional. Replace each
> file with the **current published** document (and real exemplars) before any non-dev use.
> The app never provides legal or regulatory advice.

## Layout
- `frameworks/*.json` — versioned framework/regulation sources. Each file is self-describing
  (`doc_type`, `version_label`, `effective_date`, `citation_short`) and contains `sections`,
  each with a `heading_path`, a human-readable `citation_ref`, an optional `page_ref`, and `text`.
- `exemplars/*.json` — gold-standard example documents used for style guidance.
- `ingest_manifest.json` — the list the worker ingests.

## How citations work
Each section's `citation_ref` becomes the clickable citation surfaced in a draft. Keep regulation
numbers intact inside `heading_path`/`citation_ref` — they are atomic citeable units.

## Adding a new version of a source
Append a new framework file (or new entry) with a new `version_label` and `effective_date`. On
ingest, the previous active version of that `doc_type` is marked `superseded`; existing drafts
keep pointing at the exact version they were grounded in (source versioning, Phase 5).
