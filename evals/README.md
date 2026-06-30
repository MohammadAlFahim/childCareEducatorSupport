# `evals/` — grounding guardrail harness (Phase 3)

The guardrails are the product, so they run in CI on every commit. The four contract checks from
the build brief:

- **(a)** every citation resolves to a real source chunk
- **(b)** no uncited framework/regulation claims
- **(c)** no fabricated child milestones
- **(d)** output schema valid

## Runners

| Command | What it checks | Infra |
|---|---|---|
| `python evals/run_evals.py` | Fixed model-output payloads (`golden/*.json`) through the real parser + validator. Pins adversarial cases (hallucinated citation, fabricated milestone, schema-invalid) **and** false-positive guards (a grounded milestone must NOT be flagged). | none |
| `python evals/run_generation_evals.py` | The **real pipeline** over intake notes — chunk → retrieve → generate → parse → validate — asserting the contract holds on *generated* output. Offline/deterministic by default (fake embedder + stub generator). | none |
| `python evals/check_db_citations.py` | Check **(a) at rest**: every persisted `draft_citations` row resolves to a real `source_chunk` / `source_version` (no dangling references). | Postgres (`DATABASE_URL`) |

Both offline runners are in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml), so a
regression in the grounding contract fails CI.

## Evaluate live generation
Point the generation eval at the real models + Anthropic to evaluate actual drafts:
```bash
EMBEDDING_PROVIDER=bge RERANKER_PROVIDER=bge LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=... \
  python evals/run_generation_evals.py
```

## Golden case schema
```jsonc
{
  "name": "…", "notes": "…", "provided_labels": ["S1", "S2"],
  "payload": { /* model tool output */ },
  "expect": {
    "parse_error": true,          // (d) payload should fail schema parsing
    "ok": true,                   // expected ValidationResult.ok
    "must_include_codes": ["…"],  // issue codes that must be raised
    "must_exclude_codes": ["…"]   // issue codes that must NOT be raised
  }
}
```
Add a golden case for every new failure mode you find — that's how the harness stays regression-safe.
