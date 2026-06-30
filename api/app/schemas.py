"""Request models. Responses are returned as dicts shaped by service.py (see /docs for schema)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateDraftRequest(BaseModel):
    child_code: str = Field(..., description="Pseudonym / initials. Never a full name.", examples=["C-0420"])
    quick_notes: str = Field(..., description="The educator's quick notes — the only source of truth about the child.")
    room: str | None = Field(None, examples=["Possums"])
    activity: str | None = Field(None, examples=["Indoor block play"])
    age_group: str | None = Field(None, examples=["3-5 years"])
    document_type: str = "observation"
    service_id: str | None = Field(None, description="Defaults to the Phase-1 demo service.")
    created_by: str | None = Field(None, description="Educator identifier (Phase 4 fills from auth).")


class RetrieveRequest(BaseModel):
    query: str
    top_k: int | None = None


class ReviewRequest(BaseModel):
    action: str = Field(..., description="edit | accept | reject")
    segment_index: int | None = Field(None, description="target segment (required for all actions)")
    new_text: str | None = Field(None, description="replacement text (required for edit)")
    actor: str | None = Field(None, description="reviewing educator (Phase 4 fills from auth)")


class ExportRequest(BaseModel):
    format: str = Field("both", description="pdf | docx | both")
    actor: str | None = None
