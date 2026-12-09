"""Dashboard overview API — organisation-wide KPIs for the admin dashboard (W-05).

Provides aggregate metrics: employees tested, click rate, credential submission
rate, reporting rate, and recent campaign summaries. Admin-only access.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.campaign import Campaign, CampaignStatus
from app.models.campaign_target import CampaignTarget
from app.models.security_event import EventType, SecurityEvent
from app.models.user_account import UserAccount, UserRole

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class DashboardKPI(BaseModel):
    total_employees: int
    employees_tested: int
    click_rate: float
    credential_submission_rate: float
    reporting_rate: float
    active_campaigns: int


class RecentCampaign(BaseModel):
    id: str
    name: str
    status: str
    launched_at: str | None
    target_count: int


class DashboardOverview(BaseModel):
    kpi: DashboardKPI
    recent_campaigns: list[RecentCampaign]


def _require_admin(user: UserAccount) -> None:
    if user.role not in (UserRole.COMPANY_ADMIN, UserRole.SUPER_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )


@router.get("/overview", response_model=DashboardOverview)
async def dashboard_overview(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> DashboardOverview:
    """Organisation dashboard KPIs (W-05). Aggregates only, no personal data."""
    _require_admin(user)
    cid = user.company_id

    # Total employees (from user accounts with employee role)
    from app.models.employee import Employee

    total_employees_q = await session.execute(
        select(func.count(Employee.id)).where(Employee.company_id == cid)
    )
    total_employees = total_employees_q.scalar() or 0

    # Employees tested = those with at least one campaign target
    tested_q = await session.execute(
        select(func.count(func.distinct(CampaignTarget.employee_id)))
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(Campaign.company_id == cid)
    )
    employees_tested = tested_q.scalar() or 0

    # Click rate = clicked / sent
    sent_q = await session.execute(
        select(func.count(SecurityEvent.id))
        .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(
            Campaign.company_id == cid,
            SecurityEvent.event_type == EventType.SENT,
        )
    )
    sent_count = sent_q.scalar() or 0

    clicked_q = await session.execute(
        select(func.count(SecurityEvent.id))
        .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(
            Campaign.company_id == cid,
            SecurityEvent.event_type == EventType.CLICKED,
        )
    )
    clicked_count = clicked_q.scalar() or 0

    click_rate = round((clicked_count / sent_count) * 100, 1) if sent_count > 0 else 0.0

    # Credential submission rate
    cred_q = await session.execute(
        select(func.count(SecurityEvent.id))
        .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(
            Campaign.company_id == cid,
            SecurityEvent.event_type == EventType.CREDENTIAL_FORM_SUBMITTED,
        )
    )
    cred_count = cred_q.scalar() or 0
    credential_submission_rate = (
        round((cred_count / sent_count) * 100, 1) if sent_count > 0 else 0.0
    )

    # Reporting rate
    reported_q = await session.execute(
        select(func.count(SecurityEvent.id))
        .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(
            Campaign.company_id == cid,
            SecurityEvent.event_type == EventType.THREAT_REPORTED,
        )
    )
    reported_count = reported_q.scalar() or 0
    reporting_rate = round((reported_count / sent_count) * 100, 1) if sent_count > 0 else 0.0

    # Active campaigns
    active_q = await session.execute(
        select(func.count(Campaign.id)).where(
            Campaign.company_id == cid,
            Campaign.status == CampaignStatus.ACTIVE,
        )
    )
    active_campaigns = active_q.scalar() or 0

    # Recent campaigns (last 5, by created_at desc)
    recent_q = await session.execute(
        select(Campaign)
        .where(Campaign.company_id == cid)
        .order_by(Campaign.created_at.desc())
        .limit(5)
    )
    recent_campaigns_raw = recent_q.scalars().all()

    recent_campaigns = []
    for c in recent_campaigns_raw:
        # Count targets for this campaign
        target_count_q = await session.execute(
            select(func.count(CampaignTarget.id)).where(
                CampaignTarget.campaign_id == c.id
            )
        )
        target_count = target_count_q.scalar() or 0

        recent_campaigns.append(
            RecentCampaign(
                id=str(c.id),
                name=c.name,
                status=c.status.value,
                launched_at=c.launched_at.isoformat() if c.launched_at else None,
                target_count=target_count,
            )
        )

    return DashboardOverview(
        kpi=DashboardKPI(
            total_employees=total_employees,
            employees_tested=employees_tested,
            click_rate=click_rate,
            credential_submission_rate=credential_submission_rate,
            reporting_rate=reporting_rate,
            active_campaigns=active_campaigns,
        ),
        recent_campaigns=recent_campaigns,
    )
