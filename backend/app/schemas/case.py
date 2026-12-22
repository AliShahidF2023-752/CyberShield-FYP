"""API schemas for the Threat-to-Resilience Engine (N7 — Part 6.1)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.twin import normalize_origin


class CaseCreateRequest(BaseModel):
    """DISCOVER: submit a suspicious experience."""

    input_type: str = Field(
        ..., description="email | url | sms | message | incident_description | qr_text"
    )
    content: str = Field(..., description="The pasted/uploaded content (text only)")
    context: str = Field(default="personal", description="personal | org:<company_id>")
    summary: str | None = Field(default=None, max_length=300)

    @field_validator("context")
    @classmethod
    def _validate_context(cls, value: str) -> str:
        """Only ``personal`` or a canonical ``org:<uuid>`` are valid contexts."""
        return normalize_origin(value)


class CaseResponse(BaseModel):
    """A resilience case."""

    id: uuid.UUID
    owner_user_id: uuid.UUID
    context: str
    input_type: str
    stage: str
    status: str
    summary: str | None
    created_at: datetime
    closed_at: datetime | None

    model_config = {"from_attributes": True}


class StageAdvanceRequest(BaseModel):
    """Advance to the next stage (server enforces order)."""

    target_stage: str = Field(..., description="Next stage in the journey")
    note: str | None = Field(default=None, max_length=300)


class AnalysisResponse(BaseModel):
    """The structured analyser result stored for a case."""

    id: uuid.UUID
    case_id: uuid.UUID
    result: dict
    analyzer_version: str

    model_config = {"from_attributes": True}


class StepResponse(BaseModel):
    """One audited stage transition."""

    id: uuid.UUID
    stage: str
    actor: str
    note: str | None
    recorded_at: datetime

    model_config = {"from_attributes": True}


class RecommendationResponse(BaseModel):
    """An explainable recommendation."""

    id: uuid.UUID
    kind: str
    reference_id: str | None
    reason: str
    caused_by: str | None

    model_config = {"from_attributes": True}


class JourneyResponse(BaseModel):
    """Full journey view: case + steps + analysis + recommendations."""

    case: CaseResponse
    steps: list[StepResponse]
    analysis: AnalysisResponse | None = None
    recommendations: list[RecommendationResponse] = Field(default_factory=list)


class DefenceRequest(BaseModel):
    """DEFEND: record defensive guidance."""

    guidance_type: str = Field(..., description="prevention | incident_handoff")
    steps: list[str] = Field(default_factory=list)
