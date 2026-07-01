"""Generation adapters — the ONLY component that performs the sanctioned external egress.

`AnthropicGenerator` makes the single grounded-generation call using forced tool use so output
conforms to the schema. `StubGenerator` produces a deterministic, grounded draft from the case +
retrieved chunks with no network and no API key — used by tests/CI and offline demos.

Both return the raw tool-input payload (a dict); callers parse it with schema.parse_draft and then
run validator.validate_draft. Pseudonymisation is the caller's responsibility (we pass child_code).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .prompt import CaseInput, build_user_message, get_spec, system_prompt
from .schema import TOOL_DESCRIPTION, TOOL_INPUT_SCHEMA, TOOL_NAME
from .types import RetrievedChunk

_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


@runtime_checkable
class Generator(Protocol):
    model_id: str

    def generate_observation(
        self, case: CaseInput, chunks: Sequence[RetrievedChunk], exemplars: Sequence[str] = ()
    ) -> dict: ...


class StubGenerator:
    """Offline, deterministic generator. Builds a grounded draft directly from inputs.

    By construction it (a) only describes content drawn from the educator's notes, and (b) only
    cites labels that were actually provided — so it exercises the full validate/persist/render
    path without any egress. It is intentionally simple, not a quality model."""

    model_id = "stub-generator"

    def generate_observation(
        self, case: CaseInput, chunks: Sequence[RetrievedChunk], exemplars: Sequence[str] = ()
    ) -> dict:
        notes = case.quick_notes.strip()
        sentences = [s.strip() for s in _SENTENCE_RE.split(notes) if s.strip()]
        observation_text = " ".join(sentences[:3]) if sentences else notes

        segments: list[dict] = [
            {"type": "observation", "text": observation_text}
        ]
        # Cite the top retrieved chunks as framework links.
        for rc in list(chunks)[:2]:
            segments.append(
                {
                    "type": "framework_claim",
                    "text": f"This learning connects to {rc.chunk.citation_ref}.",
                    "citations": [{"source_id": rc.label}],
                }
            )
        segments.append(
            {
                "type": "next_step",
                "text": "Offer further opportunities that extend on what was observed, and document the child's response.",
            }
        )
        spec = get_spec(case.document_type)
        return {
            "title": f"{spec.title} — {case.child_code}",
            "summary": observation_text[:160],
            "segments": segments,
        }


class AnthropicGenerator:
    """The single sanctioned egress: one forced-tool-use call to the Anthropic API."""

    def __init__(self, api_key: str, model_id: str = "claude-sonnet-4-6", max_tokens: int = 2048) -> None:
        self.model_id = model_id
        self.max_tokens = max_tokens
        self._api_key = api_key
        self._client = None

    def _ensure(self):
        if self._client is None:
            import anthropic  # lazy

            self._client = anthropic.Anthropic(api_key=self._api_key)
        return self._client

    def generate_observation(
        self, case: CaseInput, chunks: Sequence[RetrievedChunk], exemplars: Sequence[str] = ()
    ) -> dict:
        client = self._ensure()
        user_message = build_user_message(case, chunks, exemplars)
        resp = client.messages.create(
            model=self.model_id,
            max_tokens=self.max_tokens,
            system=system_prompt(get_spec(case.document_type)),
            tools=[
                {
                    "name": TOOL_NAME,
                    "description": TOOL_DESCRIPTION,
                    "input_schema": TOOL_INPUT_SCHEMA,
                }
            ],
            tool_choice={"type": "tool", "name": TOOL_NAME},
            messages=[{"role": "user", "content": user_message}],
        )
        for block in resp.content:
            if getattr(block, "type", None) == "tool_use" and block.name == TOOL_NAME:
                return dict(block.input)
        raise RuntimeError("model did not return the expected tool call")
