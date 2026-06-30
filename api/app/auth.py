"""Authentication + tenant context.

Supabase-shaped: the web client sends a JWT (HS256, signed with the project's JWT secret); we
verify it, take the user id from `sub`, and resolve the active service + role from `memberships`
(the active service is named by the `X-Service-Id` header, since a user may belong to several).

A `dev` mode (AUTH_MODE=dev) accepts `X-Dev-*` headers so the UI and manual testing work locally
without minting JWTs or a hosted auth provider. It is refused unless explicitly enabled.

The pure pieces (decode_jwt, role checks) are import-light and unit-tested offline; the request
dependency additionally hits the DB to resolve membership.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import jwt  # PyJWT
from fastapi import HTTPException, Request

OWNER_DIRECTOR = "owner_director"
EDUCATOR = "educator"
ALL_ROLES = (OWNER_DIRECTOR, EDUCATOR)


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    service_id: str
    role: str

    def is_director(self) -> bool:
        return self.role == OWNER_DIRECTOR


def decode_jwt(token: str, secret: str) -> dict:
    """Verify an HS256 JWT and return its claims. Raises AuthError on any problem."""
    if not secret:
        raise AuthError("server JWT secret not configured")
    try:
        return jwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            options={"require": ["sub"], "verify_exp": True},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise AuthError(f"invalid token: {exc}") from exc


def require_role(ctx: AuthContext, *allowed: str) -> None:
    """Raise 403 unless ctx.role is one of `allowed`."""
    if ctx.role not in allowed:
        raise HTTPException(status_code=403, detail=f"requires role in {allowed}; you are '{ctx.role}'")


def _bearer(request: Request) -> str:
    authz = request.headers.get("authorization", "")
    if not authz.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="missing bearer token")
    return authz[7:].strip()


def resolve_role(conn, user_id: str, service_id: str) -> str | None:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT role FROM memberships WHERE user_id = %s AND service_id = %s AND status = 'active'",
            (user_id, service_id),
        )
        row = cur.fetchone()
        return row[0] if row else None


def get_user_id(request: Request) -> str:
    """Authenticated user id WITHOUT requiring a membership — for bootstrap (creating the first
    service) and accepting an invitation, where no membership exists yet."""
    if os.environ.get("AUTH_MODE", "jwt") == "dev":
        uid = request.headers.get("x-dev-user")
        if not uid:
            raise HTTPException(status_code=401, detail="dev auth: set X-Dev-User")
        return uid
    try:
        claims = decode_jwt(_bearer(request), os.environ.get("SUPABASE_JWT_SECRET", ""))
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    return claims["sub"]


def get_auth(request: Request) -> AuthContext:
    """FastAPI dependency: build the tenant-scoped AuthContext for this request."""
    from appcore.db import connect
    from appcore.settings import get_settings

    mode = os.environ.get("AUTH_MODE", "jwt")

    if mode == "dev":
        user_id = request.headers.get("x-dev-user")
        service_id = request.headers.get("x-dev-service")
        role = request.headers.get("x-dev-role", EDUCATOR)
        if not user_id or not service_id:
            raise HTTPException(status_code=401, detail="dev auth: set X-Dev-User and X-Dev-Service")
        if role not in ALL_ROLES:
            raise HTTPException(status_code=400, detail=f"invalid role {role!r}")
        return AuthContext(user_id=user_id, service_id=service_id, role=role)

    settings = get_settings()
    try:
        claims = decode_jwt(_bearer(request), os.environ.get("SUPABASE_JWT_SECRET", ""))
    except AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc))

    user_id = claims["sub"]
    service_id = request.headers.get("x-service-id")
    if not service_id:
        raise HTTPException(status_code=400, detail="missing X-Service-Id header")
    with connect(settings) as conn:
        role = resolve_role(conn, user_id, service_id)
    if not role:
        raise HTTPException(status_code=403, detail="no active membership for this service")
    return AuthContext(user_id=user_id, service_id=service_id, role=role)
