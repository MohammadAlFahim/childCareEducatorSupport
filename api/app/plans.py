"""Plans + entitlements + plan-gating (pure, offline-testable).

Per-seat subscriptions mapped to a Service. Each plan caps seats and monthly generations; a new
service starts on a free trial. Gating is enforced in the API before the metered action; Stripe is
the source of truth for subscription status (synced via webhooks).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    seat_limit: int
    monthly_generation_limit: int
    price_env: str  # env var holding the Stripe price id (empty for trial)


PLANS: dict[str, Plan] = {
    "trial": Plan("trial", "Free trial", seat_limit=3, monthly_generation_limit=50, price_env=""),
    "starter": Plan("starter", "Starter", seat_limit=5, monthly_generation_limit=300, price_env="STRIPE_PRICE_STARTER"),
    "pro": Plan("pro", "Pro", seat_limit=20, monthly_generation_limit=2000, price_env="STRIPE_PRICE_PRO"),
}
DEFAULT_PLAN = "trial"

# Stripe subscription statuses we treat as entitling use.
ACTIVE_STATUSES = frozenset({"trialing", "active"})


class BillingError(Exception):
    """Raised when a plan limit blocks an action (mapped to HTTP 402)."""


def plan_for(key: str | None) -> Plan:
    return PLANS.get(key or DEFAULT_PLAN, PLANS[DEFAULT_PLAN])


def price_id_for(plan: Plan) -> str | None:
    return os.environ.get(plan.price_env) if plan.price_env else None


def current_period(now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    return now.strftime("%Y-%m")


@dataclass
class Entitlement:
    plan: Plan
    status: str
    seats: int             # seats purchased (Stripe quantity); trial uses the plan's seat_limit
    generations_used: int  # in the current period

    @property
    def active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    @property
    def seat_cap(self) -> int:
        # Never exceed the plan's hard limit even if more seats were somehow purchased.
        return min(self.seats or self.plan.seat_limit, self.plan.seat_limit)


def check_can_generate(ent: Entitlement) -> None:
    if not ent.active:
        raise BillingError(f"subscription is '{ent.status}', not active — please update billing")
    if ent.generations_used >= ent.plan.monthly_generation_limit:
        raise BillingError(
            f"monthly generation limit reached ({ent.plan.monthly_generation_limit} on the "
            f"{ent.plan.name} plan) — upgrade to continue this month"
        )


def check_can_add_seat(ent: Entitlement, current_member_count: int) -> None:
    if not ent.active:
        raise BillingError(f"subscription is '{ent.status}', not active — please update billing")
    if current_member_count >= ent.seat_cap:
        raise BillingError(
            f"seat limit reached ({ent.seat_cap} on the {ent.plan.name} plan) — add seats or upgrade"
        )
