"""FastAPI app — Phase 1 RAG core.

Endpoints:
  GET  /health           liveness + which models/providers are active
  POST /retrieve         debug: see what hybrid retrieval returns for a query
  POST /drafts           intake -> grounded, cited learning observation (+ flags)
  GET  /drafts/{id}      fetch a persisted draft

Single-tenant for now: everything attaches to the default demo service. Auth + per-service
isolation + RLS land in Phase 4.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from appcore.db import connect
from appcore.settings import get_settings

from . import repository as repo
from . import service
from .logging_config import configure_logging, request_log_middleware
from .schemas import CreateDraftRequest, RetrieveRequest


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    app.state.settings = settings
    # Built once; heavy model weights load lazily on first use.
    app.state.embedder = settings.build_embedder()
    app.state.reranker = settings.build_reranker()
    app.state.generator = settings.build_generator()
    yield


app = FastAPI(title="Childcare grounded-documents API", version="0.1.0 (Phase 1)", lifespan=lifespan)
app.middleware("http")(request_log_middleware)

_origins = os.environ.get("WEB_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    s = app.state.settings
    return {
        "status": "ok",
        "phase": 1,
        "embedding_provider": s.embedding_provider,
        "embedding_model": app.state.embedder.model_id,
        "reranker": app.state.reranker.model_id,
        "generator": app.state.generator.model_id,
        "egress": "generation only" if app.state.generator.model_id != "stub-generator" else "none (stub)",
    }


@app.post("/retrieve")
def retrieve(req: RetrieveRequest) -> dict:
    s = app.state.settings
    top_k = req.top_k or s.rerank_top_k
    with connect(s) as conn:
        top = service.retrieve(
            conn, app.state.embedder, app.state.reranker,
            query=req.query, candidates=s.retrieve_candidates, top_k=top_k,
        )
    return {
        "query": req.query,
        "results": [
            {
                "label": rc.label,
                "citation_ref": rc.chunk.citation_ref,
                "doc_type": rc.chunk.doc_type,
                "version_label": rc.chunk.version_label,
                "content": rc.chunk.content,
                "fused_score": rc.fused_score,
                "rerank_score": rc.rerank_score,
            }
            for rc in top
        ],
    }


@app.post("/drafts")
def create_draft(req: CreateDraftRequest) -> dict:
    s = app.state.settings
    service_id = req.service_id or repo.DEFAULT_SERVICE_ID
    with connect(s) as conn:
        return service.generate_grounded_draft(
            conn, s, app.state.embedder, app.state.reranker, app.state.generator,
            service_id=service_id, document_type=req.document_type, child_code=req.child_code,
            quick_notes=req.quick_notes, room=req.room, activity=req.activity,
            age_group=req.age_group, created_by=req.created_by,
        )


@app.get("/drafts/{draft_id}")
def get_draft(draft_id: str) -> dict:
    s = app.state.settings
    with connect(s) as conn:
        draft = repo.get_draft(conn, draft_id)
    if not draft:
        raise HTTPException(status_code=404, detail="draft not found")
    return draft
