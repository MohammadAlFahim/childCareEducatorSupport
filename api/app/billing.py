"""Stripe integration: checkout, customer portal, and webhook-driven entitlement sync.

`StripeClient` wraps the real SDK (lazy import). `MockStripe` returns deterministic objects with no
network, so local dev and tests work without keys. `apply_webhook_event` is pure over an event dict
(Stripe is the source of truth for subscription status) and is unit-tested offline.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from . import plans
from . import repository as repo


def plan_key_for_price(price_id: str | None) -> str | None:
    if not price_id:
        return None
    for key, plan in plans.PLANS.items():
        if plan.price_env and os.environ.get(plan.price_env) == price_id:
            return key
    return None


class MockStripe:
    """Offline stand-in. Never contacts Stripe; returns predictable fakes."""

    mode = "mock"

    def create_customer(self, *, email: str, service_id: str) -> dict:
        return {"id": f"cus_mock_{service_id[:8]}"}

    def create_checkout_session(self, *, customer_id: str, price_id: str | None, seats: int,
                                success_url: str, cancel_url: str, metadata: dict) -> dict:
        return {"id": "cs_mock", "url": f"https://checkout.stripe.test/session?customer={customer_id}&price={price_id}&qty={seats}"}

    def create_portal_session(self, *, customer_id: str, return_url: str) -> dict:
        return {"id": "bps_mock", "url": f"https://billing.stripe.test/portal?customer={customer_id}"}

    def construct_event(self, payload: bytes, sig_header: str | None, secret: str | None) -> dict:
        # No signature verification in mock mode — accept the JSON body as the event.
        return json.loads(payload)


class StripeClient:
    mode = "live"

    def __init__(self, api_key: str) -> None:
        import stripe

        stripe.api_key = api_key
        self._stripe = stripe

    def create_customer(self, *, email: str, service_id: str) -> dict:
        return self._stripe.Customer.create(email=email, metadata={"service_id": service_id})

    def create_checkout_session(self, *, customer_id: str, price_id: str | None, seats: int,
                                success_url: str, cancel_url: str, metadata: dict) -> dict:
        return self._stripe.checkout.Session.create(
            mode="subscription", customer=customer_id,
            line_items=[{"price": price_id, "quantity": seats}],
            success_url=success_url, cancel_url=cancel_url, metadata=metadata,
        )

    def create_portal_session(self, *, customer_id: str, return_url: str) -> dict:
        return self._stripe.billing_portal.Session.create(customer=customer_id, return_url=return_url)

    def construct_event(self, payload: bytes, sig_header: str | None, secret: str | None) -> dict:
        return self._stripe.Webhook.construct_event(payload, sig_header, secret)


def get_billing():
    key = os.environ.get("STRIPE_SECRET_KEY")
    return StripeClient(key) if key else MockStripe()


_SUBSCRIPTION_EVENTS = {
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
    "checkout.session.completed",
}


def map_subscription_event(event: dict) -> dict | None:
    """Pure: translate a Stripe event into the fields we persist (or None to ignore). Testable offline."""
    etype = event.get("type", "")
    obj = event.get("data", {}).get("object", {})
    if etype not in _SUBSCRIPTION_EVENTS:
        return None
    customer = obj.get("customer")
    if not customer:
        return None
    if etype == "checkout.session.completed":
        return {"kind": "checkout", "customer": customer}

    status = "canceled" if etype.endswith("deleted") else obj.get("status", "active")
    item = (obj.get("items", {}).get("data") or [{}])[0]
    price_id = (item.get("price") or {}).get("id")
    plan = plan_key_for_price(price_id) or "starter"
    seats = item.get("quantity") or obj.get("quantity") or plans.plan_for(plan).seat_limit
    cpe = obj.get("current_period_end")
    return {
        "kind": "subscription", "customer": customer, "plan": plan, "status": status,
        "seats": int(seats), "subscription_id": obj.get("id"),
        "current_period_end": datetime.fromtimestamp(cpe, tz=timezone.utc) if cpe else None,
    }


def apply_webhook_event(conn, event: dict) -> str:
    """Sync our subscription row from a Stripe event. Returns a short PII-free summary."""
    m = map_subscription_event(event)
    if not m:
        return f"ignored {event.get('type', '')}"
    if m["kind"] == "checkout":
        return f"checkout completed for {m['customer']}"
    n = repo.update_subscription_by_customer(
        conn, customer_id=m["customer"], plan=m["plan"], status=m["status"], seats=m["seats"],
        stripe_subscription_id=m["subscription_id"], current_period_end=m["current_period_end"],
    )
    return f"{event['type']}: set plan={m['plan']} status={m['status']} seats={m['seats']} for {n} service(s)"
