# `web/` — Next.js review UI (Phase 2, not yet built)

Reserved for the Phase 2 frontend: Next.js (App Router) + TypeScript + Tailwind + shadcn/ui.

Phase 2 scope (per the build brief):
- Intake form (child code, room, activity, quick notes)
- Draft view with **inline citations** + a **source side-panel** (fed by the API's `sources` array)
- Edit, accept/reject flagged sections, version history
- "Ready to export" gate → branded PDF/DOCX into the child's portfolio

Privacy rule for this app (see [docs/architecture.md](../docs/architecture.md)): the web tier never
persists children's data and never routes it through non-AU edge — all children's-data calls go from
the authenticated client directly to the AU API.
