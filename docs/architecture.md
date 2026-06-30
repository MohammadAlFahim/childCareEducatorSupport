# Architecture (Phase 0 record)

Grounded compliance-document SaaS for Australian childcare / ECEC. This file is the
signed-off Phase 0 plan; it is the source of truth for the non-obvious decisions and is
updated as decisions change.

## North star
The **children's-data contract** and the **grounding contract** are the product. Every choice
below is subordinate to those two. Prefer boring, proven, well-documented tech.

## Components
- **web** — Next.js (App Router) + TS + Tailwind + shadcn/ui on Vercel. Renders UI, holds the
  auth session. **Never persists children's data** and never routes it through non-AU edge: all
  children's-data reads/writes go from the authenticated client directly to the AU API.
- **api** — Python + FastAPI on a Sydney-region host. Verifies the JWT, sets the RLS session var,
  owns business logic, retrieval, the single Anthropic call, and export.
- **worker** — same host/region. Consumes a Postgres job queue: parse → chunk → embed (local) →
  write `source_chunks`. Holds the local embedding + reranker models in memory.
- **libs/grounding** — shared Python package imported by both `api` and `worker`: types,
  chunking, embeddings, retrieval ranking, generation, and the deterministic validator. One
  source of truth so the writer and reader of embeddings never drift.
- **Postgres + pgvector** (Sydney) — single DB, shared schema, `service_id` on every tenant
  table, RLS enabled.
- **Object storage** (Sydney) — uploaded sources, exemplars, exported portfolio files; paths
  namespaced per `service_id`, served via short-lived signed URLs.

## The only two egress points (everything else stays in-system, in Australia)
1. **Anthropic generation call** — the one sanctioned egress. Carries **pseudonymised** input
   (child code/initials, never full name by default). No-training on by default; pursue Zero
   Data Retention. Model + prompt version pinned per draft.
2. **Auth emails** (invites / magic links) — educator email only, never children's data.

Embeddings, reranking, retrieval, full-text search, export, logging, and analytics all happen
in-system. This is why embeddings + reranker are **self-hosted local models**, not a hosted API:
the educator's quick notes are children's data, and embedding the query via an external API
would breach "zero children's data leaves the system."

## Non-obvious decisions
| Decision | Choice | Why |
|---|---|---|
| DB / Auth / Storage | **Supabase**, Sydney `ap-southeast-2` (PENDING founder sign-off) | One AU-resident processor; pgvector + Auth + Storage + RLS in one. |
| Embeddings | **self-hosted `bge-base-en-v1.5`** (768-dim, MIT) | Zero egress; good English retrieval on CPU; swappable. |
| Reranker | **self-hosted `bge-reranker-base`** cross-encoder | Zero egress; lifts citation precision. |
| Chunking | structure-aware, hierarchy-preserving, ~250–400 tok, ~15% overlap | Section metadata + `citation_ref` *is* the citation. |
| Retrieval | hybrid (pgvector dense + Postgres FTS) → RRF → rerank → top-k | Hybrid catches regulation/keyword lookups dense misses. |
| Generation | `claude-sonnet-4-6` workhorse, escalate to `claude-opus-4-8`; structured tool output | Strict JSON schema makes grounding enforceable in code. |
| Tenant isolation | app-layer mandatory `service_id` scoping + RLS backstop | Defense-in-depth; a buggy query still can't leak. |
| Compute host | Fly.io `syd` (PENDING) | Process children's data in AU, not only store it. |
| Job queue | Postgres `FOR UPDATE SKIP LOCKED` | No Redis vendor holding data in Phase 1. |
| Export | **fpdf2** (PDF) + python-docx (DOCX), server-side AU | Pure-Python, no native deps → runs on Windows dev + Linux host. (Phase 0 named WeasyPrint; switched to fpdf2 to avoid GTK/Pango native-dep friction. WeasyPrint stays an option on the Linux host if richer HTML/CSS layout is wanted.) |

## Decisions still PENDING founder sign-off (reserved per brief rule #4)
These only bite at deployment (Phase 4/6) and do not block Phase 1:
1. **Data platform**: Supabase (recommended) vs Neon + Clerk + separate storage.
2. **Embeddings/reranker residency**: local (recommended, in use) vs hosted API w/ AU DPA.
3. **Compute host**: Fly.io `syd` (recommended) vs Render vs Railway.
4. **Anthropic egress handling**: pseudonymised + no-train + pursue ZDR (recommended).

## Phasing
`service_id` and versioning tables exist from day one, but Phase 1 is single-tenant: it seeds one
default service and defers RLS/auth enforcement to Phase 4. See README for per-phase status.

## Data model
See [data-model.md](data-model.md). The grounding/citation contract is specified in
[grounding-contract.md](grounding-contract.md).
