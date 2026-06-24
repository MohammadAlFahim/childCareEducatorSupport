# `evals/` — grounding guardrail harness

The Phase 3 deliverable, seeded early because the guardrails are the product. `run_evals.py` runs
every golden case in `golden/*.json` through the real parser + validator and asserts the expected
grounding outcome. It is pure/offline (no DB, no model, no network) so it runs in CI on every commit.

```
python evals/run_evals.py
```

Each golden case declares the provided source labels, a model-output `payload`, the educator
`notes`, and the `expect`ed result (overall ok, and issue codes that must / must-not appear). This
lets us pin adversarial cases (hallucinated citations, fabricated milestones) and prove the
validator catches them — independent of any live model.

Phase 3 will add: live-model generation cases, a larger golden set, and a check that every
persisted `draft_citations` row resolves to a real `source_chunk`.
