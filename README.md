# Grounded compliance-document SaaS for childcare / ECEC

A vertical SaaS that drafts the documentation early-childhood educators must produce — starting
with a **child learning observation ("learning story")** — grounded in the actual frameworks
(EYLF, NQS, National Regulations). An educator enters quick notes; the app drafts a polished
observation that links the learning to the relevant framework outcomes/quality areas, **cites the
exact source text it relied on**, flags anything it can't support, and never finalises without a
human review + explicit export.

> ⚠️ **All bundled framework/regulation content is SYNTHETIC** (see [`data/`](data/)). It exists so
> the app runs end-to-end before the real published documents are supplied. The app never gives
> legal or regulatory advice.

This repo is currently at **Phase 1: the RAG core** (see [Phase status](#phase-status)).

## The non-negotiables (these are the product)
- **Grounding** — every framework/regulation claim traces to a retrieved source chunk, surfaced as
  a citation. No support → `⚠ unsupported — educator to confirm`, never fabricated.
- **Human-in-the-loop** — nothing is final without educator review/edit + explicit export.
- **Children's-data protection** — pseudonymise by default (work from a child code/initials);
  zero children's data in logs/analytics; **the only data egress is the single LLM generation call**
  (embeddings + reranking are self-hosted, in-system). Australian data residency at deploy.
- **Auditability + source versioning** — every draft pins the inputs, exact source versions, model
  id, and prompt version it was produced from.

See [`docs/architecture.md`](docs/architecture.md), [`docs/grounding-contract.md`](docs/grounding-contract.md),
[`docs/data-model.md`](docs/data-model.md).

## Repo layout
```
web/            Next.js review UI            (Phase 2 — placeholder)
api/            FastAPI: retrieval + grounded-draft endpoints
worker/         ingestion: parse -> chunk -> embed -> store
libs/grounding/ pure RAG + grounding-contract library (+ offline tests)
libs/appcore/   shared settings + DB glue
data/           SYNTHETIC frameworks/regs + exemplars + ingest manifest
evals/          grounding guardrail harness (Phase 3 seed; runs in CI)
infra/sql/      Postgres schema (auto-applied by docker-compose)
docs/           architecture, data model, grounding contract
```

## Prerequisites
- Python 3.11+ (developed on 3.13)
- Docker Desktop (for local Postgres + pgvector) — **not currently on this machine's PATH**, install/start it before the full-stack steps
- Node 18+ (only for Phase 2 web)
- Optional: an Anthropic API key (only needed for live drafts; the stub generator runs without one)

## Quick check — grounding tests (zero setup, no Docker, no network)
The grounding contract and its guardrails are pure-stdlib and tested offline:
```bash
python -m unittest discover -s libs/grounding/tests -p "test_*.py" -v   # 36 tests
python evals/run_evals.py                                               # 7 golden guardrail cases
python evals/run_generation_evals.py                                    # end-to-end contract on generated output
```

See the **whole pipeline + export** with no infra (needs `pip install -e libs/grounding -e libs/appcore fpdf2 python-docx`; add `EMBEDDING_PROVIDER=bge` + `"libs/grounding[bge]"` for real semantic retrieval):
```bash
python scripts/run_demo.py --export      # learning observation; writes _exports/observation.{pdf,docx}
python scripts/run_demo.py --doc-type incident_record   # incident record (Reg 87); completeness flags
python scripts/run_demo.py --doc-type qip_section       # QIP section mapped to an NQS Quality Area
```

## Run the full stack locally

**1. Start Postgres + pgvector** (schema in `infra/sql/` is applied automatically on first boot):
```bash
docker compose up -d
```

**2. Create a virtualenv and install** (from the repo root):
```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate     macOS/Linux:  source .venv/bin/activate

# Real local models (downloads BGE weights on first run) + Anthropic:
pip install -e "libs/grounding[bge,anthropic]" -e libs/appcore -r api/requirements.txt

# …OR fully offline (no downloads, no API key) — see step 3:
pip install -e libs/grounding -e libs/appcore -r api/requirements.txt
```

**3. Configure** — copy the env template and edit:
```bash
cp .env.example .env
```
- **Live mode:** set `ANTHROPIC_API_KEY`. Leave `EMBEDDING_PROVIDER=bge`, `LLM_PROVIDER=anthropic`.
- **Fully offline demo:** set `EMBEDDING_PROVIDER=fake`, `RERANKER_PROVIDER=identity`,
  `LLM_PROVIDER=stub`. No model download, no API key, **no egress** — great for a first run.
  (`EMBEDDING_DIM=768` either way, to match the DB column.)

**4. Ingest the SYNTHETIC corpus** (parse → chunk → embed → store):
```bash
python worker/run_ingest.py --reset
```

**5. Run the API:**
```bash
cd api
uvicorn app.main:app --reload     # http://localhost:8000  — interactive docs at /docs
```

**6. Run the review UI (optional):**
```bash
cd web
npm install      # first time only
npm run dev      # http://localhost:3000
```
The UI calls the API at `NEXT_PUBLIC_API_BASE_URL` (default `http://localhost:8000`). If the API
is unreachable it falls back to a clearly-labelled **sample draft**, so you can try the full review
flow (inline citations, source panel, accept/reject flags, export gate) with no backend at all.

## What to try first (the Phase 1 demo)

**a) Confirm it's up and see the active providers / egress posture:**
```bash
curl -s localhost:8000/health
```

**b) Inspect hybrid retrieval** — what sources a query pulls (dense + sparse + rerank):
```bash
curl -s localhost:8000/retrieve -H 'content-type: application/json' \
  -d '{"query":"child persisted building a block tower and solved a problem"}'
```

**c) Generate a grounded, cited observation** — the headline feature:
```bash
curl -s localhost:8000/drafts -H 'content-type: application/json' -d '{
  "child_code": "C-0420",
  "room": "Possums",
  "activity": "Indoor block play",
  "age_group": "3-5 years",
  "quick_notes": "Built a tall block tower with a peer. It fell over. Said it needs to be fatter at the bottom, rebuilt it with a wider base, then invited a friend to add a roof."
}'
```
You'll get back typed `segments` (observation / framework_claim / next_step), each `framework_claim`
carrying `citations` that resolve to entries in the `sources` side-panel, a `validation` block, and
the pinned `model_id` / `prompt_version` / `source_versions_used`.

**d) Watch the guardrails fire** — feed notes that invite a milestone the notes don't support and
confirm the draft comes back with `milestone_unsupported` flags rather than inventing development:
```bash
curl -s localhost:8000/drafts -H 'content-type: application/json' -d '{
  "child_code": "C-0731",
  "quick_notes": "Sat quietly at the table and pushed some beads around for a minute."
}'
```

## Phase status
| Phase | Scope | Status |
|---|---|---|
| 0 | Plan / architecture / schema | ✅ ([docs/architecture.md](docs/architecture.md)) |
| 1 | **RAG core**: ingest → hybrid retrieve → grounded cited draft + flags (single-tenant) | ✅ |
| 2 | Review + export + audit trail | ✅ export PDF/DOCX, review/version/export-gate API + audit, **Next.js review UI** (intake, inline citations, source panel, accept/reject flags, export gate) |
| 3 | Evaluation + guardrail harness in CI | ✅ golden set (7) + end-to-end generation eval + DB citation-integrity check; runs in CI ([evals/](evals/)) |
| 4 | Auth + multi-tenancy + roles + pseudonymisation/consent | ✅ JWT auth + services/invites/roles, RLS + app-layer isolation, encrypted identity, **consent-gated + pseudonymised** generation (live multi-tenant run needs Postgres) |
| 5 | Source versioning + Incident/QIP doc types + admin/observability | ✅ 3 document types (observation, incident record, QIP section) w/ per-type prompts + completeness guardrails; `/admin/sources` (versions) + `/admin/audit` |
| 6 | Stripe billing + deployment + production hardening | ✅ per-seat plans + trial, Checkout/portal/webhook, plan-gated generation + seats (402), usage metering; Docker/Fly configs + [hardening checklist](docs/production-hardening.md). Live Stripe needs test keys; mock billing runs offline |

## Decisions still pending your sign-off (reserved per brief rule #4)
Phase 4 is built on the **Supabase-shaped assumption** (JWT auth + Postgres RLS) against local
Postgres — portable and not yet committed to a vendor. The final platform commitment + provider
keys are only needed to connect hosted auth / deploy:
1. **Data platform** — Supabase (recommended; auth/RLS built to fit) vs Neon + Clerk + separate storage.
2. **Embeddings/reranker residency** — local (in use) vs hosted API w/ AU DPA.
3. **Compute host** — Fly.io Sydney (recommended) vs Render vs Railway.
4. **Anthropic egress handling** — pseudonymised + no-train + pursue Zero Data Retention.
