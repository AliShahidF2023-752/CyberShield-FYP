"""Gamification + Certificates API (N10 — Parts 5.4, 5.5).

Points, streaks, levels, badges, challenges and certificates. Everything is
PERSONAL-scoped (owner_user_id) except badge/level/challenge definitions and the
opt-in, k-suppressed leaderboard. Certificates have public verification by code.

Endpoints:
- GET  /gamification/summary            — points, level, streak, badges, challenges
- POST /gamification/points             — award points (server-enforced cap)
- GET  /gamification/points             — the point ledger
- GET  /gamification/levels             — level definitions
- GET  /gamification/badges             — badge definitions + earned state
- GET  /gamification/challenges         — challenges + progress
- POST /gamification/challenges/{key}/bump — increment challenge progress
- POST /gamification/certificates       — issue a certificate (criteria verified)
- GET  /gamification/certificates       — the user's certificates
- POST /gamification/certificates/{id}/revoke — revoke a certificate
- GET  /verify/{code}                   — PUBLIC certificate verification (no auth)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.gamification import CertificateType, PointReason
from app.models.user_account import UserAccount
from app.services.gamification_service import CertificateService, GamificationError

router = APIRouter(tags=["gamification"])


class PointsIn(BaseModel):
    reason: PointReason
    points: int = Field(ge=1, le=500)
    source_ref: str | None = None
    idempotency_key: str | None = None


class CertificateIn(BaseModel):
    type: CertificateType
    reference_title: str = Field(min_length=1, max_length=200)
    # Optional explicit target (course/path/assessment id). When omitted the
    # title or slug is matched. Eligibility is always verified server-side.
    reference_id: str | None = None
    # Deprecated + ignored: client-supplied criteria never grant a certificate.
    criteria: dict | None = None
    allow_public_name: bool = False


class RevokeIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


async def _service(session: AsyncSession) -> CertificateService:
    return CertificateService(session)


@router.get("/gamification/summary")
async def gamification_summary(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    svc = await _service(session)
    level = await svc.current_level(user.id)
    streak = await svc.get_streak(user.id)
    badges = await svc.list_badges(user.id)
    challenges = await svc.list_challenges(user.id)
    earned = sum(1 for b in badges if b["earned"])
    return {
        "points": level["points"],
        "level": level,
        "streak": streak,
        "badges_earned": earned,
        "badges_total": len(badges),
        "challenges": challenges,
    }


@router.post("/gamification/points", status_code=status.HTTP_201_CREATED)
async def award_points(
    body: PointsIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    svc = await _service(session)
    row = await svc.award_points(
        user.id,
        body.reason,
        body.points,
        source_ref=body.source_ref,
        idempotency_key=body.idempotency_key,
    )
    if row is None:
        # Suppressed by the daily cap or idempotency — not an error.
        return {"awarded": False, "reason": "suppressed (daily cap or already awarded)"}
    await session.commit()
    return {
        "awarded": True,
        "points": row.points,
        "reason": row.reason.value,
        "id": str(row.id),
    }


@router.get("/gamification/points")
async def point_ledger(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    from sqlalchemy import select

    from app.models.gamification import PointLedger

    result = await session.execute(
        select(PointLedger)
        .where(PointLedger.owner_user_id == user.id)
        .order_by(PointLedger.created_at.desc())
        .limit(200)
    )
    return [
        {
            "id": str(r.id),
            "points": r.points,
            "reason": r.reason.value,
            "source_ref": r.source_ref,
            "created_at": r.created_at.isoformat(),
        }
        for r in result.scalars().all()
    ]


@router.get("/gamification/levels")
async def list_levels(
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    from sqlalchemy import select

    from app.models.gamification import Level

    result = await session.execute(select(Level).order_by(Level.level_number))
    return [
        {
            "level": lv.level_number,
            "name": lv.name,
            "threshold_points": lv.threshold_points,
        }
        for lv in result.scalars().all()
    ]


@router.get("/gamification/badges")
async def list_badges(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    svc = await _service(session)
    return await svc.list_badges(user.id)


@router.get("/gamification/challenges")
async def list_challenges(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    svc = await _service(session)
    return await svc.list_challenges(user.id)


@router.post("/gamification/challenges/{challenge_key}/bump")
async def bump_challenge(
    challenge_key: str,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    svc = await _service(session)
    try:
        prog = await svc.bump_challenge(user.id, challenge_key)
    except GamificationError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    await session.commit()
    return {
        "key": challenge_key,
        "progress": prog.progress_count if prog else 0,
        "target": prog.target_count if prog else 0,
        "completed": prog.completed if prog else False,
    }


@router.post("/gamification/certificates", status_code=status.HTTP_201_CREATED)
async def issue_certificate(
    body: CertificateIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    import uuid as _uuid

    svc = await _service(session)
    reference_id: _uuid.UUID | None = None
    if body.reference_id:
        try:
            reference_id = _uuid.UUID(body.reference_id)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="reference_id must be a UUID",
            ) from exc
    try:
        cert = await svc.issue_certificate(
            user.id,
            body.type,
            body.reference_title,
            reference_id,
            allow_public_name=body.allow_public_name,
        )
    except GamificationError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    await session.commit()
    # Award the "first_certificate" badge on the first certificate.
    await svc.award_badge(user.id, "first_certificate")
    await session.commit()
    return {
        "id": str(cert.id),
        "type": cert.type.value,
        "title": cert.reference_title,
        "verification_code": cert.verification_code,
        "issued_at": cert.issued_at.isoformat(),
    }


@router.get("/gamification/certificates")
async def list_certificates(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    svc = await _service(session)
    return await svc.list_certificates(user.id)


@router.post("/gamification/certificates/{cert_id}/revoke")
async def revoke_certificate(
    cert_id: str,
    body: RevokeIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    import uuid

    svc = await _service(session)
    try:
        cert = await svc.revoke_certificate(user.id, uuid.UUID(cert_id), body.reason)
    except (GamificationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    await session.commit()
    return {"id": str(cert.id), "revoked": True, "reason": cert.revoked_reason}


@router.get("/verify/{code}")
async def verify_certificate_public(
    code: str,
    session: AsyncSession = Depends(get_session),
) -> dict:
    """PUBLIC certificate verification — no authentication required."""
    svc = await _service(session)
    result = await svc.verify_certificate(code)
    if not result.get("valid") and result.get("reason") == "not_found":
        # Still 200 with valid:false (the page shows "not found" gracefully).
        pass
    return result
