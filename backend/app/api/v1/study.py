"""Study Mode API (N14 — direction update Part 7, N14).

Endpoints for study protocols, informed consent, pseudonymous participant
registration, measurement recording, and (super-admin) anonymised export.

N-10: participant records carry no direct identifiers; exports use only the
participant code. Synthetic demo studies are clearly labelled.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.user_account import UserAccount, UserRole
from app.services.study_service import CONSENT_TEXT, StudyError, StudyService

router = APIRouter(prefix="/study", tags=["study"])


class ProtocolCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    slug: str = Field(min_length=3, max_length=200, pattern=r"^[a-z0-9-]+$")
    research_question: str = Field(min_length=10)
    retention_days: int = Field(default=14, ge=1, le=365)
    random_seed: int | None = None
    is_synthetic: bool = False


class ProtocolResponse(BaseModel):
    id: uuid.UUID
    title: str
    slug: str
    research_question: str
    status: str
    random_seed: int
    retention_days: int
    is_synthetic: bool

    model_config = {"from_attributes": True}


class ParticipantResponse(BaseModel):
    id: uuid.UUID
    participant_code: str
    arm: str
    consent_status: str
    block_number: int | None

    model_config = {"from_attributes": True}


class ConsentRequest(BaseModel):
    policy_version: str = Field(min_length=1, max_length=120)


class MeasurementRequest(BaseModel):
    measure: str
    value: float
    instrument: str | None = None


@router.get("/consent-text")
async def get_consent_text() -> dict:
    """The informed-consent text (public, shown before joining)."""
    return {"consent_text": CONSENT_TEXT}


@router.get("/protocols", response_model=list[ProtocolResponse])
async def list_protocols(
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[ProtocolResponse]:
    """List study protocols (super-admin only)."""
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super-admin only")
    from sqlalchemy import select

    from app.models.study import StudyProtocol

    result = await db.execute(select(StudyProtocol).order_by(StudyProtocol.created_at.desc()))
    return [ProtocolResponse.model_validate(p) for p in result.scalars().all()]


@router.post("/protocols", response_model=ProtocolResponse)
async def create_protocol(
    body: ProtocolCreate,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ProtocolResponse:
    """Create a study protocol (super-admin only)."""
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super-admin only")
    service = StudyService(db)
    try:
        protocol = await service.create_protocol(
            title=body.title,
            slug=body.slug,
            research_question=body.research_question,
            retention_days=body.retention_days,
            random_seed=body.random_seed,
            is_synthetic=body.is_synthetic,
        )
        await db.commit()
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ProtocolResponse.model_validate(protocol)


@router.post("/protocols/{protocol_id}/activate", response_model=ProtocolResponse)
async def activate_protocol(
    protocol_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ProtocolResponse:
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super-admin only")
    service = StudyService(db)
    try:
        protocol = await service.activate_protocol(protocol_id)
        await db.commit()
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ProtocolResponse.model_validate(protocol)


@router.post("/protocols/{protocol_id}/participants", response_model=ParticipantResponse)
async def register_participant(
    protocol_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ParticipantResponse:
    """Register a pseudonymous participant for the current user."""
    service = StudyService(db)
    try:
        participant = await service.register_participant(
            protocol_id, owner_user_id=user.id
        )
        await db.commit()
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ParticipantResponse.model_validate(participant)


@router.post("/participants/{participant_id}/consent", response_model=ParticipantResponse)
async def record_consent(
    participant_id: uuid.UUID,
    body: ConsentRequest,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001 — auth dependency
) -> ParticipantResponse:
    """Record informed consent and assign the arm (blocked randomisation)."""
    service = StudyService(db)
    try:
        participant = await service.record_consent(participant_id, body.policy_version)
        await db.commit()
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return ParticipantResponse.model_validate(participant)


@router.post("/participants/{participant_id}/withdraw")
async def withdraw_consent(
    participant_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001 — auth dependency
) -> dict:
    service = StudyService(db)
    try:
        await service.withdraw_consent(participant_id)
        await db.commit()
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "withdrawn"}


@router.post("/participants/{participant_id}/measurements")
async def record_measurement(
    participant_id: uuid.UUID,
    body: MeasurementRequest,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001 — auth dependency
) -> dict:
    service = StudyService(db)
    try:
        await service.record_measurement(
            participant_id, body.measure, body.value, body.instrument
        )
        await db.commit()
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"status": "recorded"}


@router.get("/protocols/{protocol_id}/export")
async def export_study(
    protocol_id: uuid.UUID,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict]:
    """Anonymised export (super-admin only). No direct identifiers (N-10)."""
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Super-admin only")
    service = StudyService(db)
    return await service.anonymised_export(protocol_id)
