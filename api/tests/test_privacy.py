import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.privacy import (
    ConsentError,
    assert_consented,
    build_pseudonymous_notes,
    consent_ok,
    scrub_name,
)


class Consent(unittest.TestCase):
    def test_granted_ok(self):
        self.assertTrue(consent_ok("granted"))
        assert_consented("granted")  # no raise

    def test_pending_and_revoked_block(self):
        for status in ("pending", "revoked", None):
            self.assertFalse(consent_ok(status))
            with self.assertRaises(ConsentError):
                assert_consented(status, action="generate")


class Pseudonymisation(unittest.TestCase):
    def test_scrub_replaces_full_name_and_parts(self):
        notes = "Jordan Smith built a tower. Later Jordan invited a friend."
        out = scrub_name(notes, "Jordan Smith", "C-0420")
        self.assertNotIn("Jordan", out)
        self.assertNotIn("Smith", out)
        self.assertIn("C-0420", out)

    def test_case_insensitive(self):
        out = scrub_name("jordan played outside", "Jordan", "C-9")
        self.assertNotIn("jordan", out.lower().replace("c-9", ""))
        self.assertIn("C-9", out)

    def test_no_identity_returns_unchanged(self):
        notes = "C-0420 built a tower."
        self.assertEqual(build_pseudonymous_notes(notes, None, "C-0420"), notes)


class Encryption(unittest.TestCase):
    def test_round_trip(self):
        from app.privacy import decrypt_identity, encrypt_identity, generate_key

        os.environ["IDENTITY_ENC_KEY"] = generate_key()
        try:
            ct = encrypt_identity("Jordan Smith")
            self.assertNotIn(b"Jordan", ct)  # ciphertext, not plaintext
            self.assertEqual(decrypt_identity(ct), "Jordan Smith")
        finally:
            del os.environ["IDENTITY_ENC_KEY"]


if __name__ == "__main__":
    unittest.main()
