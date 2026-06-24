# Data model

Tenant tables all carry `service_id NOT NULL`. `*_ref` = object-storage pointer. Embedding column
is `vector(768)` (matches `bge-base-en-v1.5`). HNSW index `vector_cosine_ops`; FTS via `tsvector` +
GIN. Tables marked **(P1)** are created/used in Phase 1; the rest are designed now, enforced later.

## Tenancy & people
- `services` **(P1, single default row)** — id, name, slug, settings, stripe_customer_id, plan,
  seats, subscription_status, region
- `users` — id (= auth uid), email, display_name *(minimal PII)*
- `memberships` — user_id, service_id, role (`owner_director` | `educator`), status
- `invitations` — service_id, email, role, token, status, expires_at, invited_by
- `rooms` — service_id, name, age_group

## Children (pseudonymisable)
- `children` — service_id, room_id, **child_code**, consent_status, created_at
- `child_identities` — child_id, **encrypted_full_name**, **encrypted_dob** *(tighter access path)*
- `consents` — child_id, type, status, granted_at, revoked_at, evidence_ref, recorded_by

## Grounding corpus (versioned)
- `source_documents` **(P1)** — name, doc_type (`eylf|mtop|nqs|national_law|national_regulations|
  service_policy|exemplar`), **is_synthetic** bool, owner_service_id *(null = global framework)*
- `source_versions` **(P1)** — source_document_id, version_label, effective_date,
  status (`active|superseded|draft`), checksum, file_ref
- `source_chunks` **(P1)** — source_version_id, ordinal, **heading_path**, **citation_ref**,
  content, token_count, page_ref, **embedding vector(768)**, **tsv tsvector**
- `exemplars` **(P1)** — service_id (nullable), doc_type, title, content, file_ref

## Documents & drafting
- `document_types` — enum: `observation | incident_record | qip_section`
- `cases` **(P1)** *(intake)* — service_id, document_type, child_id, room_id, educator_id,
  activity_context, **quick_notes** *(children's data)*
- `drafts` **(P1)** — case_id, version_no, status (`draft|in_review|ready|exported|archived`),
  **content_json** (segments + citations + flags), rendered_markdown, **model_id, prompt_version,
  retrieval_config, source_versions_used (jsonb)**, created_by
- `draft_citations` **(P1)** — draft_id, segment_ref, source_chunk_id, source_version_id,
  citation_ref *(persisted for the validator + audit)*
- `draft_events` — draft_id, editor_id, action (`edit|accept_flag|reject_flag|regenerate`),
  snapshot, created_at
- `exports` — draft_id, format (`pdf|docx`), file_ref, exported_by, exported_at,
  attribution_snapshot, checksum
- `portfolio_items` — child_id, draft_id, export_id, title

## Audit & billing
- `audit_log` *(append-only)* — service_id, actor_user_id, action, entity_type, entity_id,
  metadata (jsonb, **PII-free**), occurred_at
- `subscriptions` — service_id, stripe_subscription_id, plan, status, seats, current_period_end
- `usage_counters` — service_id, period, generations_used
