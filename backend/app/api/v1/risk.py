"""Risk analytics API — organisation-wide risk posture (W-11).

Provides aggregate risk data for the admin risk analytics dashboard.
Only company_admin and above may access. No personal data beyond
aggregate counts and tier distributions.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.risk import RiskDimensionScore, RiskProfile, RiskScoreHistory
from app.models.user_account import UserAccount, UserRole

router = APIRouter(prefix="/risk", tags=["risk"])


class TierDistribution(BaseModel):
    tier: str
    count: int


class DimensionAverage(BaseModel):
    dimension: str
    average_score: float


class RiskAnalyticsResponse(BaseModel):
    total_employees: int
    flagged_employees: int
    average_score: float
    tier_distribution: list[TierDistribution]
    dimension_averages: list[DimensionAverage]
    recent_trend: list[dict]


def _require_admin(user: UserAccount) -> None:
    if user.role not in (UserRole.COMPANY_ADMIN, UserRole.SUPER_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )


@router.get("/analytics", response_model=RiskAnalyticsResponse)
async def get_risk_analytics(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> RiskAnalyticsResponse:
    """Organisation-wide risk analytics (US-11, W-11). Aggregates only."""
    _require_admin(user)
    cid = user.company_id

    # Total employees with risk profiles
    total_q = await session.execute(
        select(func.count(RiskProfile.id)).where(RiskProfile.company_id == cid)
    )
    total_employees = total_q.scalar() or 0

    # Flagged count
    flagged_q = await session.execute(
        select(func.count(RiskProfile.id)).where(
            RiskProfile.company_id == cid,
            RiskProfile.flagged.is_(True),
        )
    )
    flagged_employees = flagged_q.scalar() or 0

    # Average score
    avg_q = await session.execute(
        select(func.avg(RiskProfile.overall_score)).where(RiskProfile.company_id == cid)
    )
    average_score = round(float(avg_q.scalar() or 0), 1)

    # Tier distribution
    tier_q = await session.execute(
        select(RiskProfile.tier, func.count(RiskProfile.id))
        .where(RiskProfile.company_id == cid)
        .group_by(RiskProfile.tier)
    )
    tier_distribution = [
        TierDistribution(tier=row[0].value, count=row[1]) for row in tier_q.all()
    ]

    # Dimension averages (org-wide)
    dim_q = await session.execute(
        select(RiskDimensionScore.dimension, func.avg(RiskDimensionScore.score))
        .where(RiskDimensionScore.company_id == cid)
        .group_by(RiskDimensionScore.dimension)
    )
    dimension_averages = [
        DimensionAverage(dimension=row[0].value, average_score=round(float(row[1] or 0), 1))
        for row in dim_q.all()
    ]

    # Recent trend: last 10 org-average score entries (chronological)
    hist_q = await session.execute(
        select(
            RiskScoreHistory.recorded_at,
            func.avg(RiskScoreHistory.overall_score),
        )
        .where(RiskScoreHistory.company_id == cid)
        .group_by(RiskScoreHistory.recorded_at)
        .order_by(RiskScoreHistory.recorded_at.desc())
        .limit(10)
    )
    recent_trend = [
        {"recorded_at": row[0].isoformat(), "avg_score": round(float(row[1] or 0), 1)}
        for row in hist_q.all()
    ]
    recent_trend.reverse()

    return RiskAnalyticsResponse(
        total_employees=total_employees,
        flagged_employees=flagged_employees,
        average_score=average_score,
        tier_distribution=tier_distribution,
        dimension_averages=dimension_averages,
        recent_trend=recent_trend,
    )
