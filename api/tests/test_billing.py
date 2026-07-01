import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import plans
from app.billing import MockStripe, map_subscription_event, plan_key_for_price
from app.plans import Entitlement, BillingError, check_can_add_seat, check_can_generate, plan_for


class Plans(unittest.TestCase):
    def test_plan_lookup_and_fallback(self):
        self.assertEqual(plan_for("pro").key, "pro")
        self.assertEqual(plan_for("nonsense").key, "trial")

    def test_generation_gate(self):
        p = plan_for("trial")
        ok = Entitlement(p, "trialing", 3, generations_used=p.monthly_generation_limit - 1)
        check_can_generate(ok)  # no raise
        over = Entitlement(p, "active", 3, generations_used=p.monthly_generation_limit)
        with self.assertRaises(BillingError):
            check_can_generate(over)
        inactive = Entitlement(p, "canceled", 3, generations_used=0)
        with self.assertRaises(BillingError):
            check_can_generate(inactive)

    def test_seat_gate(self):
        p = plan_for("starter")  # seat_limit 5
        ent = Entitlement(p, "active", seats=5, generations_used=0)
        check_can_add_seat(ent, current_member_count=4)  # ok
        with self.assertRaises(BillingError):
            check_can_add_seat(ent, current_member_count=5)

    def test_seat_cap_honours_plan_limit(self):
        p = plan_for("starter")  # limit 5
        ent = Entitlement(p, "active", seats=99, generations_used=0)  # over-purchased
        self.assertEqual(ent.seat_cap, 5)


class StripeMock(unittest.TestCase):
    def test_mock_client(self):
        c = MockStripe()
        self.assertEqual(c.mode, "mock")
        self.assertTrue(c.create_customer(email="a@b.com", service_id="svc123")["id"].startswith("cus_mock"))
        sess = c.create_checkout_session(customer_id="cus_1", price_id="price_1", seats=3,
                                         success_url="s", cancel_url="c", metadata={})
        self.assertIn("checkout.stripe.test", sess["url"])

    def test_price_to_plan_mapping(self):
        os.environ["STRIPE_PRICE_STARTER"] = "price_starter_123"
        try:
            self.assertEqual(plan_key_for_price("price_starter_123"), "starter")
            self.assertIsNone(plan_key_for_price("price_unknown"))
        finally:
            del os.environ["STRIPE_PRICE_STARTER"]


class WebhookMapping(unittest.TestCase):
    def test_subscription_updated_maps_status_and_seats(self):
        os.environ["STRIPE_PRICE_PRO"] = "price_pro_1"
        try:
            event = {
                "type": "customer.subscription.updated",
                "data": {"object": {
                    "id": "sub_1", "customer": "cus_1", "status": "active",
                    "current_period_end": 1893456000,
                    "items": {"data": [{"quantity": 7, "price": {"id": "price_pro_1"}}]},
                }},
            }
            m = map_subscription_event(event)
            self.assertEqual(m["plan"], "pro")
            self.assertEqual(m["status"], "active")
            self.assertEqual(m["seats"], 7)
            self.assertIsNotNone(m["current_period_end"])
        finally:
            del os.environ["STRIPE_PRICE_PRO"]

    def test_deleted_maps_to_canceled(self):
        event = {"type": "customer.subscription.deleted",
                 "data": {"object": {"id": "sub_1", "customer": "cus_1", "items": {"data": [{}]}}}}
        self.assertEqual(map_subscription_event(event)["status"], "canceled")

    def test_unrelated_event_ignored(self):
        self.assertIsNone(map_subscription_event({"type": "ping", "data": {"object": {}}}))


if __name__ == "__main__":
    unittest.main()
