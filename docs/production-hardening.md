# Production hardening checklist

Because this system holds children's records, treat every item below as a release gate, not a
nice-to-have. Nothing ships to a service handling real children's data until these are green.

## Data residency (Australian Privacy Principles)
- [ ] Postgres + object storage in an **Australian region** (Supabase `ap-southeast-2`).
- [ ] API + worker compute in Australia (Fly.io `syd`) — children's data is *processed* in-country.
- [ ] The **only** egress of children's-adjacent data is the Anthropic generation call. Verify no
      other outbound calls carry notes/child data (embeddings + reranking are self-hosted).
- [ ] Anthropic: no-training is on for the API; pursue **Zero Data Retention**; DPA in place.
- [ ] A signed DPA with every sub-processor (Supabase, host, Stripe, Anthropic); record them.

## Children's-data protection
- [ ] Pseudonymisation enforced: generation uses child code; known names scrubbed from notes.
- [ ] `IDENTITY_ENC_KEY` stored in a secret manager, not env files; plan key rotation.
- [ ] **Zero children's data in logs/analytics** — audit the log output; the logger only emits
      method/path/status/duration/ids. No request bodies, notes, or child fields.
- [ ] Consent enforced before generation; export blocked on unresolved flags.
- [ ] Configurable **retention** + deletion workflow (right to erasure); document defaults.

## Isolation (multi-tenancy)
- [ ] API connects as the **non-owner `app_rw` role** (RLS applies), never the DB owner/superuser.
- [ ] RLS `FORCE`d on children's-data tables; every request sets `app.current_service_id`.
- [ ] Run `python evals/check_tenant_isolation.py` against staging — must pass.
- [ ] Object-storage paths namespaced per service; signed URLs scoped + short-lived.

## Auth
- [ ] `AUTH_MODE=jwt` in production (dev-header auth disabled).
- [ ] JWT verified against the provider secret/JWKS; short token TTL; HTTPS only.
- [ ] Roles enforced on every mutating route (director vs educator).

## API hardening
- [ ] CORS locked to the exact web origin(s); credentials handling reviewed.
- [ ] Rate limiting + request-size limits (reverse proxy or middleware).
- [ ] Security headers (HSTS, X-Content-Type-Options, referrer-policy) at the edge.
- [ ] Errors never leak internals; 4xx/5xx bodies are generic.
- [ ] `audit_log` immutability trigger present; audits written for create/review/export/consent.

## Web (Vercel)
- [ ] Children's data never persisted at the edge and never routed through non-AU SSR — the client
      calls the AU API directly for all children's-data operations.
- [ ] Strict CSP; secure, http-only session cookies; no secrets in the client bundle.

## Billing (Stripe)
- [ ] Webhook signature verification on (`STRIPE_WEBHOOK_SECRET`); handler is idempotent.
- [ ] Restricted API keys (least privilege); test → live key separation.
- [ ] Plan gates verified (seat + monthly-generation limits; trial expiry).

## Reliability / ops
- [ ] Managed Postgres backups + point-in-time recovery; test a restore.
- [ ] DB migrations reviewed and applied in order (001→004); no destructive auto-migrations.
- [ ] Observability: PII-free structured logs shipped; tracing (OpenTelemetry) optional; alerting.
- [ ] CI green (unit tests + `run_evals.py` + `run_generation_evals.py`) required to deploy.
- [ ] `/security-review` (or equivalent) on the release diff; dependency audit.
- [ ] Incident response + breach notification plan (children's data → treat as highest severity).

## Framework/reg sources
- [ ] Replace the SYNTHETIC corpus in `data/` with the **current published** EYLF/MTOP/NQS/Law/
      Regulations before any real use; re-ingest (new versions supersede; drafts keep their pins).
