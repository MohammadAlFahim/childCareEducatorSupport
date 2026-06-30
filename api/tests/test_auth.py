import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jwt
from fastapi import HTTPException

from app.auth import EDUCATOR, OWNER_DIRECTOR, AuthContext, AuthError, decode_jwt, require_role

SECRET = "test-secret"


class DecodeJwt(unittest.TestCase):
    def test_valid_token_returns_claims(self):
        tok = jwt.encode({"sub": "user-1", "exp": int(time.time()) + 3600}, SECRET, algorithm="HS256")
        claims = decode_jwt(tok, SECRET)
        self.assertEqual(claims["sub"], "user-1")

    def test_expired_token_raises(self):
        tok = jwt.encode({"sub": "user-1", "exp": int(time.time()) - 10}, SECRET, algorithm="HS256")
        with self.assertRaises(AuthError):
            decode_jwt(tok, SECRET)

    def test_wrong_secret_raises(self):
        tok = jwt.encode({"sub": "user-1", "exp": int(time.time()) + 3600}, SECRET, algorithm="HS256")
        with self.assertRaises(AuthError):
            decode_jwt(tok, "other-secret")

    def test_missing_sub_raises(self):
        tok = jwt.encode({"exp": int(time.time()) + 3600}, SECRET, algorithm="HS256")
        with self.assertRaises(AuthError):
            decode_jwt(tok, SECRET)

    def test_no_secret_raises(self):
        with self.assertRaises(AuthError):
            decode_jwt("whatever", "")


class Roles(unittest.TestCase):
    def test_director_passes_director_only(self):
        ctx = AuthContext("u", "s", OWNER_DIRECTOR)
        require_role(ctx, OWNER_DIRECTOR)  # no raise
        self.assertTrue(ctx.is_director())

    def test_educator_blocked_from_director_only(self):
        ctx = AuthContext("u", "s", EDUCATOR)
        with self.assertRaises(HTTPException) as cm:
            require_role(ctx, OWNER_DIRECTOR)
        self.assertEqual(cm.exception.status_code, 403)

    def test_both_roles_allowed(self):
        for role in (OWNER_DIRECTOR, EDUCATOR):
            require_role(AuthContext("u", "s", role), OWNER_DIRECTOR, EDUCATOR)


if __name__ == "__main__":
    unittest.main()
