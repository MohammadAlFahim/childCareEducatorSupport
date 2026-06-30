-- Phase 4: multi-tenancy people/children/consent + Row-Level Security.
--
-- Isolation model (defense in depth):
--   PRIMARY  — the API derives service_id from the verified JWT and every query is service-scoped
--              in the repository layer (no default service).
--   BACKSTOP — RLS below. The API runs each request inside a transaction that sets the
--              `app.current_service_id` GUC (via set_config), so even a query that forgot its
--              WHERE clause cannot cross tenants. Policies default-deny when the GUC is unset.
--
-- RLS is FORCED on children's-data tables so it applies even to the table owner. memberships /
-- invitations / services are intentionally NOT under service RLS (their access patterns are
-- bootstrap/cross-service: "which services does this user belong to", "accept invite by token");
-- those rely on the app-layer scoping + explicit user checks.

-- ── People ───────────────────────────────────────────────────────────────────
CREATE TABLE users (
    id            uuid PRIMARY KEY,          -- = auth provider uid (Supabase auth.users.id)
    email         text UNIQUE NOT NULL,
    display_name  text,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE memberships (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    service_id  uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    role        text NOT NULL CHECK (role IN ('owner_director', 'educator')),
    status      text NOT NULL DEFAULT 'active',   -- active | invited | revoked
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (user_id, service_id)
);
CREATE INDEX memberships_user_idx ON memberships (user_id);

CREATE TABLE invitations (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id  uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    email       text NOT NULL,
    role        text NOT NULL CHECK (role IN ('owner_director', 'educator')),
    token       text UNIQUE NOT NULL,
    status      text NOT NULL DEFAULT 'pending',  -- pending | accepted | revoked
    expires_at  timestamptz NOT NULL,
    invited_by  uuid REFERENCES users(id),
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- ── Rooms / children / consent ────────────────────────────────────────────────
CREATE TABLE rooms (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id  uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    name        text NOT NULL,
    age_group   text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE children (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id      uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    room_id         uuid REFERENCES rooms(id),
    child_code      text NOT NULL,            -- pseudonym / initials; used everywhere by default
    consent_status  text NOT NULL DEFAULT 'pending',  -- pending | granted | revoked
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (service_id, child_code)
);

-- Identifying data kept separate + ENCRYPTED at the application layer (ciphertext stored here).
-- Loaded only on explicit need; never enters a generation prompt (pseudonymisation by default).
CREATE TABLE child_identities (
    child_id            uuid PRIMARY KEY REFERENCES children(id) ON DELETE CASCADE,
    service_id          uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    full_name_encrypted bytea,
    dob_encrypted       bytea,
    created_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE consents (
    id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    child_id     uuid NOT NULL REFERENCES children(id) ON DELETE CASCADE,
    service_id   uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    type         text NOT NULL DEFAULT 'documentation',  -- documentation | media | ...
    status       text NOT NULL DEFAULT 'pending',         -- pending | granted | revoked
    granted_at   timestamptz,
    revoked_at   timestamptz,
    evidence_ref text,
    recorded_by  uuid REFERENCES users(id),
    created_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX consents_child_idx ON consents (child_id);

-- Link a case to a child (kept child_code too, as the pseudonymous snapshot used in the prompt).
ALTER TABLE cases ADD COLUMN child_id uuid REFERENCES children(id);

-- ── Row-Level Security (backstop) ─────────────────────────────────────────────
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'rooms', 'children', 'child_identities', 'consents',
        'cases', 'drafts', 'exports', 'portfolio_items', 'draft_events', 'audit_log'
    ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format($f$
            CREATE POLICY tenant_isolation ON %I
            USING (service_id = current_setting('app.current_service_id', true)::uuid)
            WITH CHECK (service_id = current_setting('app.current_service_id', true)::uuid)
        $f$, t);
    END LOOP;
END $$;

-- A non-owner role the API can connect as so RLS actually applies (the owner role used for
-- migrations + ingestion bypasses RLS, matching the Supabase service_role vs authenticated split).
-- Use this in the API's DATABASE_URL in production for true defense-in-depth.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_rw') THEN
        CREATE ROLE app_rw LOGIN PASSWORD 'app_rw';
    END IF;
END $$;
GRANT USAGE ON SCHEMA public TO app_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO app_rw;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_rw;
