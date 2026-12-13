"""Personal Cybersecurity Twin API (direction update N4 — Part 4).

PERSONAL scope: a user sees their OWN Twin only. There is no owner-id parameter,
so cross-user access is structurally impossible. Every score screen carries the
illustrative-index disclaimer (Part 1.4). verified_technical findings appear only
in their own section, never in the readiness index.

Endpoints:
- GET  /twin                       — current profile (overall + per-dimension)
- GET  /twin/dimensions/{dim}      — one dimension's detail (evidence, history)
- GET  /twin/recommendations       — explainable next actions
- GET  /twin/evidence              — the user's raw evidence (exportable)
- POST /twin/snapshot              — record a new snapshot (recompute)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.twin import TWIN_DIMENSIONS, TwinEvidence
from app.models.user_account import UserAccount
from app.services import recommendations as rec_service
from app.services import twin as twin_service

router = APIRouter(prefix="/twin", tags=["twin"])

# Part 1.4 mandatory disclaimer on every score screen.
DISCLAIMER = (
    "Illustrative readiness index based on your training and practice. "
    "It is not a verified security rating."
)


class DimensionOut(BaseModel):
    dimension: str
    score: int | None
    confidence: str
    trend: float | None
    evidence_count: int
    kinds_observed: list
    kinds_missing: list
    status: str
    top_evidence: list
    kind_scores: dict | None = None


class TwinProfileOut(BaseModel):
    overall_index: int
    assessed_dimensions: int
    total_dimensions: int
    evidence_count: int
    calc_version: str
    disclaimer: str
    per_dimension: list[DimensionOut]


class RecommendationOut(BaseModel):
    dimension: str
    kind: str
    title: str
    reason: str
    priority: float
    target_id: str | None = None
    href: str | None = None


class EvidenceOut(BaseModel):
    id: uuid.UUID
    dimension: str
    kind: str
    source_type: str
    value: int
    weight: float
    occurred_at: str
    explanation: str | None


def _dim_out(dim: str, data: dict) -> DimensionOut:
    return DimensionOut(
        dimension=dim,
        score=data.get("score"),
        confidence=data.get("confidence", "none"),
        trend=data.get("trend"),
        evidence_count=data.get("evidence_count", 0),
        kinds_observed=data.get("kinds_observed", []),
        kinds_missing=data.get("kinds_missing", []),
        status=data.get("status", "not_assessed"),
        top_evidence=data.get("top_evidence", []),
        kind_scores=data.get("kind_scores"),
    )


@router.get("", response_model=TwinProfileOut)
async def get_twin(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> TwinProfileOut:
    profile = await twin_service.compute_twin(session, user.id)
    per_dim = [_dim_out(d, profile["per_dimension"][d]) for d in TWIN_DIMENSIONS]
    return TwinProfileOut(
        overall_index=profile["overall_index"],
        assessed_dimensions=profile["assessed_dimensions"],
        total_dimensions=profile["total_dimensions"],
        evidence_count=profile["evidence_count"],
        calc_version=profile["calc_version"],
        disclaimer=DISCLAIMER,
        per_dimension=per_dim,
    )


@router.get("/dimensions/{dimension}", response_model=DimensionOut)
async def get_dimension(
    dimension: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> DimensionOut:
    if dimension not in TWIN_DIMENSIONS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown dimension")
    profile = await twin_service.compute_twin(session, user.id)
    return _dim_out(dimension, profile["per_dimension"][dimension])


@router.get("/recommendations", response_model=list[RecommendationOut])
async def get_recommendations(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[RecommendationOut]:
    profile = await twin_service.compute_twin(session, user.id)
    recs = await rec_service.recommend(session, user.id, profile)
    return [RecommendationOut(**r) for r in recs]


@router.get("/evidence", response_model=list[EvidenceOut])
async def get_evidence(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[EvidenceOut]:
    result = await session.execute(
        select(TwinEvidence)
        .where(TwinEvidence.owner_user_id == user.id)
        .order_by(TwinEvidence.occurred_at.desc())
    )
    return [
        EvidenceOut(
            id=ev.id,
            dimension=ev.dimension,
            kind=ev.kind.value,
            source_type=ev.source_type.value,
            value=ev.value,
            weight=ev.weight,
            occurred_at=ev.occurred_at.isoformat(),
            explanation=ev.explanation,
        )
        for ev in result.scalars()
    ]


@router.post("/snapshot", response_model=TwinProfileOut)
async def record_snapshot(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> TwinProfileOut:
    profile = await twin_service.compute_twin(session, user.id)
    await twin_service.record_snapshot(session, user.id, profile, reason="manual")
    await session.commit()
    per_dim = [_dim_out(d, profile["per_dimension"][d]) for d in TWIN_DIMENSIONS]
    return TwinProfileOut(
        overall_index=profile["overall_index"],
        assessed_dimensions=profile["assessed_dimensions"],
        total_dimensions=profile["total_dimensions"],
        evidence_count=profile["evidence_count"],
        calc_version=profile["calc_version"],
        disclaimer=DISCLAIMER,
        per_dimension=per_dim,
    )
