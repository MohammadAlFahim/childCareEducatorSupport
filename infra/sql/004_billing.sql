-- Phase 6: Stripe billing. subscriptions + monthly usage counters, one per service.
-- Not under service RLS: the Stripe webhook looks a subscription up by stripe_customer_id (before
-- it knows the service) and must update across services; billing routes are director-only + app-scoped.

CREATE TABLE subscriptions (
    id                      uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id              uuid NOT NULL UNIQUE REFERENCES services(id) ON DELETE CASCADE,
    plan                    text NOT NULL DEFAULT 'trial',       -- trial | starter | pro
    status                  text NOT NULL DEFAULT 'trialing',    -- Stripe status (trialing|active|past_due|canceled|...)
    seats                   int NOT NULL DEFAULT 3,              -- purchased seats (Stripe quantity)
    stripe_customer_id      text,
    stripe_subscription_id  text,
    current_period_end      timestamptz,
    trial_end               timestamptz,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX subscriptions_customer_idx ON subscriptions (stripe_customer_id);

CREATE TABLE usage_counters (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    service_id        uuid NOT NULL REFERENCES services(id) ON DELETE CASCADE,
    period            text NOT NULL,                 -- 'YYYY-MM'
    generations_used  int NOT NULL DEFAULT 0,
    UNIQUE (service_id, period)
);
