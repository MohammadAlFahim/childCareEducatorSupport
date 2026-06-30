-- Phase 2: review lifecycle audit + export/portfolio. Applied after 001 on first boot.

-- Append-only audit log. PII-FREE BY POLICY: store ids, action codes, and metadata only — never
-- child names, quick notes, or draft content. (A trigger blocks UPDATE/DELETE to keep it immutable.)
CREATE TABLE audit_log (
    id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id     uuid REFERENCES services(id),
    actor          text,                 -- educator identifier (Phase 4: from auth)
    action         text NOT NULL,        -- e.g. draft.created, draft.edited, draft.exported
    entity_type    text NOT NULL,        -- e.g. draft, export
    entity_id      uuid,
    metadata       jsonb NOT NULL DEFAULT '{}',  -- PII-free: counts, versions, model ids, flags
    occurred_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_log_service_idx ON audit_log (service_id, occurred_at);

CREATE OR REPLACE FUNCTION audit_log_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER audit_log_no_update BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_immutable();

-- Per-draft review events (who did what to which version).
CREATE TABLE draft_events (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_id    uuid NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    service_id  uuid NOT NULL REFERENCES services(id),
    actor       text,
    action      text NOT NULL,           -- edit | accept_flag | reject_flag | regenerate | export
    segment_index int,
    detail      jsonb NOT NULL DEFAULT '{}',
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX draft_events_draft_idx ON draft_events (draft_id, created_at);

-- Exported files (object storage in Phase 4; local file_ref for now).
CREATE TABLE exports (
    id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_id              uuid NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    service_id            uuid NOT NULL REFERENCES services(id),
    format                text NOT NULL,            -- pdf | docx
    file_ref              text NOT NULL,
    checksum              text NOT NULL,
    attribution_snapshot  jsonb NOT NULL DEFAULT '{}',
    exported_by           text,
    exported_at           timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX exports_draft_idx ON exports (draft_id);

-- A child's portfolio: exported observations attached to a child.
CREATE TABLE portfolio_items (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id  uuid NOT NULL REFERENCES services(id),
    child_code  text NOT NULL,           -- pseudonym (children table arrives in Phase 4)
    draft_id    uuid NOT NULL REFERENCES drafts(id),
    export_id   uuid REFERENCES exports(id),
    title       text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX portfolio_items_child_idx ON portfolio_items (service_id, child_code);
