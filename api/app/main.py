"""FastAPI app — childcare grounded-documents API.

Phase 4: every children's-data route is authenticated (JWT, Supabase-shaped) and scoped to the
caller's service via the AuthContext; the repository filters by service_id (primary guard) and the
request runs under the RLS GUC (backstop). Roles: owner_director (manage service/people/children)
and educator (create + review observations). Generation enforces parental consent and pseudonymises
the payload before the single LLM egress.

Set AUTH_MODE=dev locally to use X-Dev-User / X-Dev-Service / X-Dev-Role headers instead of JWTs.
"""

from __future__ import annotations

import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from appcore.db import connect, set_tenant
from appcore.settings import get_settings
from grounding.prompt import DOC_SPECS

from . import privacy
from . import repository as repo
from . import service
from .auth import EDUCATOR, OWNER_DIRECTOR, AuthContext, get_auth, get_user_id, require_role
from .logging_config import configure_logging, request_log_middleware
from .schemas import (
    AcceptInviteRequest,
    ConsentRequest,
    CreateChildRequest,
    CreateDraftRequest,
    CreateRoomRequest,
    CreateServiceRequest,
    ExportRequest,
    InviteRequest,
    RetrieveRequest,
    ReviewRequest,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    app.state.settings = settings
    app.state.embedder = settings.build_embedder()
    app.state.reranker = settings.build_reranker()
    app.state.generator = settings.build_generator()
    yield


app = FastAPI(title="Childcare grounded-documents API", version="0.4.0 (Phase 4)", lifespan=lifespan)
app.middleware("http")(request_log_middleware)

_origins = os.environ.get("WEB_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


# ── Health + retrieval (no children's data) ──────────────────────────────────
@app.get("/health")
def health() -> dict:
    s = app.state.settings
    return {
        "status": "ok",
        "phase": 5,
        "auth_mode": os.environ.get("AUTH_MODE", "jwt"),
        "document_types": list(DOC_SPECS),
        "embedding_model": app.state.embedder.model_id,
        "reranker": app.state.reranker.model_id,
        "generator": app.state.generator.model_id,
        "egress": "generation only" if app.state.generator.model_id != "stub-generator" else "none (stub)",
    }


@app.post("/retrieve")
def retrieve(req: RetrieveRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    s = app.state.settings
    with connect(s) as conn:
        top = service.retrieve(conn, app.state.embedder, app.state.reranker,
                               query=req.query, candidates=s.retrieve_candidates, top_k=req.top_k or s.rerank_top_k)
    return {"query": req.query, "results": [
        {"label": rc.label, "citation_ref": rc.chunk.citation_ref, "doc_type": rc.chunk.doc_type,
         "version_label": rc.chunk.version_label, "content": rc.chunk.content,
         "fused_score": rc.fused_score, "rerank_score": rc.rerank_score} for rc in top]}


# ── Accounts / tenancy ───────────────────────────────────────────────────────
@app.get("/me")
def me(user_id: str = Depends(get_user_id)) -> dict:
    with connect(app.state.settings) as conn:
        return {"user_id": user_id, "memberships": repo.list_memberships(conn, user_id)}


@app.post("/services", status_code=201)
def create_service(req: CreateServiceRequest, user_id: str = Depends(get_user_id)) -> dict:
    """Bootstrap a new service; the creating user becomes its owner/director."""
    with connect(app.state.settings) as conn:
        try:
            service_id = repo.bootstrap_service(conn, name=req.name, slug=req.slug,
                                                owner_user_id=user_id, owner_email=req.owner_email)
            repo.insert_audit(conn, service_id=service_id, actor=user_id, action="service.created",
                              entity_type="service", entity_id=service_id, metadata={"slug": req.slug})
            conn.commit()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"could not create service: {exc}")
    return {"service_id": service_id, "role": OWNER_DIRECTOR}


@app.post("/invitations", status_code=201)
def create_invitation(req: InviteRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    require_role(ctx, OWNER_DIRECTOR)
    if req.role not in (OWNER_DIRECTOR, EDUCATOR):
        raise HTTPException(status_code=400, detail="invalid role")
    token = secrets.token_urlsafe(24)
    expires = datetime.now(timezone.utc) + timedelta(days=7)
    with connect(app.state.settings) as conn:
        inv_id = repo.create_invitation(conn, service_id=ctx.service_id, email=req.email, role=req.role,
                                        token=token, invited_by=ctx.user_id, expires_at=expires)
        repo.insert_audit(conn, service_id=ctx.service_id, actor=ctx.user_id, action="invitation.created",
                          entity_type="invitation", entity_id=inv_id, metadata={"role": req.role})
        conn.commit()
    # Token is returned for dev; in production it is emailed by the auth provider (never logged).
    return {"invitation_id": inv_id, "token": token, "expires_at": expires.isoformat()}


@app.post("/invitations/accept")
def accept_invitation(req: AcceptInviteRequest, user_id: str = Depends(get_user_id)) -> dict:
    with connect(app.state.settings) as conn:
        try:
            result = repo.accept_invitation(conn, token=req.token, user_id=user_id, email=req.email)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        if not result:
            raise HTTPException(status_code=404, detail="invitation not found")
        conn.commit()
    return result


# ── Rooms / children / consent (director-managed) ────────────────────────────
@app.post("/rooms", status_code=201)
def create_room(req: CreateRoomRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    require_role(ctx, OWNER_DIRECTOR)
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        room_id = repo.create_room(conn, service_id=ctx.service_id, name=req.name, age_group=req.age_group)
        conn.commit()
    return {"room_id": room_id}


@app.post("/children", status_code=201)
def create_child(req: CreateChildRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    require_role(ctx, OWNER_DIRECTOR)
    name_ct = None
    if req.full_name:
        try:
            name_ct = privacy.encrypt_identity(req.full_name)
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc))  # IDENTITY_ENC_KEY not set
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        child_id = repo.create_child(conn, service_id=ctx.service_id, child_code=req.child_code, room_id=req.room_id)
        if name_ct is not None:
            repo.set_child_identity(conn, child_id=child_id, service_id=ctx.service_id, name_ct=name_ct, dob_ct=None)
        repo.insert_audit(conn, service_id=ctx.service_id, actor=ctx.user_id, action="child.created",
                          entity_type="child", entity_id=child_id, metadata={"has_identity": name_ct is not None})
        conn.commit()
    return {"child_id": child_id, "child_code": req.child_code, "consent_status": "pending"}


@app.get("/children")
def list_children(ctx: AuthContext = Depends(get_auth)) -> dict:
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        return {"children": repo.list_children(conn, ctx.service_id)}


@app.post("/children/{child_id}/consent")
def set_consent(child_id: str, req: ConsentRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    require_role(ctx, OWNER_DIRECTOR)
    if req.status not in ("granted", "revoked", "pending"):
        raise HTTPException(status_code=400, detail="invalid consent status")
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        if not repo.get_child(conn, service_id=ctx.service_id, child_id=child_id):
            raise HTTPException(status_code=404, detail="child not found")
        repo.set_consent(conn, service_id=ctx.service_id, child_id=child_id, ctype=req.type,
                         status=req.status, recorded_by=ctx.user_id)
        repo.insert_audit(conn, service_id=ctx.service_id, actor=ctx.user_id, action="consent.updated",
                          entity_type="child", entity_id=child_id, metadata={"status": req.status, "type": req.type})
        conn.commit()
    return {"child_id": child_id, "consent_status": req.status}


# ── Drafts (consent-gated, pseudonymised, service-scoped) ────────────────────
@app.post("/drafts")
def create_draft(req: CreateDraftRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    s = app.state.settings
    try:
        with connect(s) as conn:
            return service.generate_grounded_draft(
                conn, s, app.state.embedder, app.state.reranker, app.state.generator,
                service_id=ctx.service_id, document_type=req.document_type, child_id=req.child_id,
                quick_notes=req.quick_notes, room=req.room, activity=req.activity,
                age_group=req.age_group, created_by=ctx.user_id, focus=req.focus,
            )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except privacy.ConsentError as exc:
        raise HTTPException(status_code=409, detail={"error": "consent required", "message": str(exc)})


@app.get("/drafts/{draft_id}")
def get_draft(draft_id: str, ctx: AuthContext = Depends(get_auth)) -> dict:
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        draft = repo.get_draft(conn, draft_id, ctx.service_id)
    if not draft:
        raise HTTPException(status_code=404, detail="draft not found")
    return draft


@app.patch("/drafts/{draft_id}/review")
def review_draft(draft_id: str, req: ReviewRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    try:
        with connect(app.state.settings) as conn:
            return service.review_draft(conn, service_id=ctx.service_id, draft_id=draft_id, action=req.action,
                                        segment_index=req.segment_index, new_text=req.new_text, actor=ctx.user_id)
    except LookupError:
        raise HTTPException(status_code=404, detail="draft not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/drafts/{draft_id}/versions")
def draft_versions(draft_id: str, ctx: AuthContext = Depends(get_auth)) -> dict:
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        versions = repo.list_versions(conn, draft_id, ctx.service_id)
    if not versions:
        raise HTTPException(status_code=404, detail="draft not found")
    return {"versions": versions}


@app.post("/drafts/{draft_id}/export")
def export_draft(draft_id: str, req: ExportRequest, ctx: AuthContext = Depends(get_auth)) -> dict:
    try:
        with connect(app.state.settings) as conn:
            return service.export_draft(conn, service_id=ctx.service_id, draft_id=draft_id, fmt=req.format, actor=ctx.user_id)
    except LookupError:
        raise HTTPException(status_code=404, detail="draft not found")
    except service.ExportGateError as exc:
        raise HTTPException(status_code=409, detail={"error": "not ready to export", "reasons": exc.reasons})


# ── Admin / observability (director-only) ────────────────────────────────────
@app.get("/admin/sources")
def admin_sources(ctx: AuthContext = Depends(get_auth)) -> dict:
    """Framework/regulation documents + versions (active/superseded) + chunk counts."""
    require_role(ctx, OWNER_DIRECTOR)
    with connect(app.state.settings) as conn:
        return {"sources": repo.list_sources(conn)}


@app.get("/admin/audit")
def admin_audit(limit: int = 100, ctx: AuthContext = Depends(get_auth)) -> dict:
    """Recent audit-log entries for your service (PII-free: ids, actions, counts)."""
    require_role(ctx, OWNER_DIRECTOR)
    with connect(app.state.settings) as conn:
        set_tenant(conn, ctx.service_id)
        return {"audit": repo.list_audit(conn, ctx.service_id, min(limit, 500))}
