"""Children's-data protection: parental-consent gating, pseudonymisation, and encrypted identity.

These are pure/offline-testable. The service layer uses them to enforce, before the single LLM
egress, that (1) consent is granted, and (2) the payload carries only the child's pseudonym —
any known identifying name is scrubbed and identity is stored encrypted, separate from the record.
"""

from __future__ import annotations

import os
import re

CONSENT_GRANTED = "granted"


class ConsentError(Exception):
    """Raised when an action requires parental consent that has not been granted."""


def consent_ok(status: str | None) -> bool:
    return status == CONSENT_GRANTED


def assert_consented(status: str | None, *, action: str = "generate") -> None:
    if not consent_ok(status):
        raise ConsentError(f"cannot {action}: parental consent status is '{status}', not 'granted'")


def scrub_name(text: str, full_name: str | None, child_code: str) -> str:
    """Replace a known full name (and its >=3-char parts) with the pseudonym, case-insensitively.

    Defence for free-text notes: even though we work from a child code by default, an educator may
    type a real name. We never let an identifying name reach the generation egress when we know it."""
    if not full_name:
        return text
    parts = [full_name] + [p for p in re.split(r"\s+", full_name.strip()) if len(p) >= 3]
    out = text
    for term in sorted(parts, key=len, reverse=True):  # longest first
        out = re.sub(re.escape(term), child_code, out, flags=re.IGNORECASE)
    return out


def build_pseudonymous_notes(notes: str, full_name: str | None, child_code: str) -> str:
    return scrub_name(notes, full_name, child_code)


# ── Encrypted identity (Fernet) ──────────────────────────────────────────────
def _fernet():
    key = os.environ.get("IDENTITY_ENC_KEY")
    if not key:
        raise RuntimeError("IDENTITY_ENC_KEY not set — identity encryption is disabled")
    from cryptography.fernet import Fernet

    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_identity(plaintext: str) -> bytes:
    return _fernet().encrypt(plaintext.encode("utf-8"))


def decrypt_identity(ciphertext: bytes) -> str:
    return _fernet().decrypt(bytes(ciphertext)).decode("utf-8")


def generate_key() -> str:
    """Mint a new Fernet key (for IDENTITY_ENC_KEY)."""
    from cryptography.fernet import Fernet

    return Fernet.generate_key().decode()
