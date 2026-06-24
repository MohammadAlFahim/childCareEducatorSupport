-- Phase 1 schema (single-tenant subset). Applied automatically on first boot of an empty
-- docker volume. service_id and versioning columns exist now; RLS + auth enforcement land in
-- Phase 4. Embedding dim is 768 to match BAAI/bge-base-en-v1.5 (and FakeEmbedder configured to 768).

CREATE EXTENSION IF NOT EXISTS vector;

-- ── Tenancy ────────────────────────────────────────────────────────────────
CREATE TABLE services (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL,
    slug        text UNIQUE NOT NULL,
    region      text NOT NULL DEFAULT 'ap-southeast-2',
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- Fixed-id default service so Phase 1 (single-tenant) has a stable tenant to attach to.
INSERT INTO services (id, name, slug)
VALUES ('00000000-0000-0000-0000-000000000001', 'Demo Service (SYNTHETIC)', 'demo');

-- ── Grounding corpus (versioned) ─────────────────────────────────────────────
CREATE TABLE source_documents (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_service_id  uuid REFERENCES services(id),  -- NULL = global framework/reg
    doc_type          text NOT NULL,                 -- eylf|mtop|nqs|national_law|national_regulations|service_policy
    name              text NOT NULL,
    is_synthetic      boolean NOT NULL DEFAULT true,
    created_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE source_versions (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_document_id  uuid NOT NULL REFERENCES source_documents(id) ON DELETE CASCADE,
    version_label       text NOT NULL,
    effective_date      date,
    status              text NOT NULL DEFAULT 'active',  -- active|superseded|draft
    checksum            text,
    created_at          timestamptz NOT NULL DEFAULT now(),
    UNIQUE (source_document_id, version_label)
);

CREATE TABLE source_chunks (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    source_version_id   uuid NOT NULL REFERENCES source_versions(id) ON DELETE CASCADE,
    ordinal             int NOT NULL,
    heading_path        text[] NOT NULL DEFAULT '{}',
    citation_ref        text NOT NULL,
    content             text NOT NULL,
    token_count         int NOT NULL DEFAULT 0,
    page_ref            text,
    embedding           vector(768),
    tsv                 tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX source_chunks_embedding_idx ON source_chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX source_chunks_tsv_idx ON source_chunks USING gin (tsv);
CREATE INDEX source_chunks_version_idx ON source_chunks (source_version_id);

CREATE TABLE exemplars (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id  uuid REFERENCES services(id),  -- NULL = global exemplar
    doc_type    text NOT NULL DEFAULT 'exemplar',
    title       text NOT NULL,
    content     text NOT NULL,
    age_group   text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- ── Intake + drafts ──────────────────────────────────────────────────────────
CREATE TABLE cases (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id     uuid NOT NULL REFERENCES services(id),
    document_type  text NOT NULL DEFAULT 'observation',
    child_code     text NOT NULL,        -- pseudonym by default; never a full name
    room           text,
    activity       text,
    quick_notes    text NOT NULL,        -- children's data
    age_group      text,
    created_by     text,
    created_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE drafts (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    case_id               uuid NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    service_id            uuid NOT NULL REFERENCES services(id),
    version_no            int NOT NULL DEFAULT 1,
    status                text NOT NULL DEFAULT 'draft',  -- draft|in_review|ready|exported|archived
    content_json          jsonb NOT NULL,                 -- typed segments + citations + flags
    validation_json       jsonb NOT NULL DEFAULT '{}',
    model_id              text,
    prompt_version        text,
    retrieval_config      jsonb NOT NULL DEFAULT '{}',
    source_versions_used  jsonb NOT NULL DEFAULT '[]',     -- pinned versions (audit/provenance)
    created_by            text,
    created_at            timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX drafts_case_idx ON drafts (case_id);

CREATE TABLE draft_citations (
    id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_id           uuid NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    segment_index      int NOT NULL,
    label              text NOT NULL,                 -- the in-prompt label, e.g. 'S1'
    source_chunk_id    uuid REFERENCES source_chunks(id),
    source_version_id  uuid REFERENCES source_versions(id),
    citation_ref       text NOT NULL
);
CREATE INDEX draft_citations_draft_idx ON draft_citations (draft_id);
