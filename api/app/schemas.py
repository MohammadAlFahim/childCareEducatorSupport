"""Request models. Responses are returned as dicts shaped by service.py (see /docs for schema)."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CreateDraftRequest(BaseModel):
    child_id: str = Field(..., description="The child (must exist in your service and have consent granted).")
    quick_notes: str = Field(..., description="The educator's quick notes — the only source of truth about the child.")
    room: str | None = Field(None, examples=["Possums"])
    activity: str | None = Field(None, examples=["Indoor block play"])
    age_group: str | None = Field(None, examples=["3-5 years"])
    document_type: str = Field("observation", description="observation | incident_record | qip_section")
    focus: str | None = Field(None, description="For qip_section: the target NQS Quality Area, e.g. 'Quality Area 2'.")


class CreateServiceRequest(BaseModel):
    name: str = Field(..., examples=["Sunshine Early Learning"])
    slug: str = Field(..., examples=["sunshine"])
    owner_email: str = Field(..., description="Email of the owner/director creating the service.")


class InviteRequest(BaseModel):
    email: str
    role: str = Field("educator", description="owner_director | educator")


class AcceptInviteRequest(BaseModel):
    token: str
    email: str = Field(..., description="Must match the invited email.")


class CreateRoomRequest(BaseModel):
    name: str
    age_group: str | None = None


class CreateChildRequest(BaseModel):
    child_code: str = Field(..., description="Pseudonym / initials — never a full name.", examples=["C-0420"])
    room_id: str | None = None
    full_name: str | None = Field(None, description="Optional. Stored encrypted, separate from records; never sent to the LLM.")


class ConsentRequest(BaseModel):
    status: str = Field(..., description="granted | revoked | pending")
    type: str = Field("documentation", description="documentation | media | ...")


class CheckoutRequest(BaseModel):
    plan: str = Field("starter", description="starter | pro")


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
