"""Dashboard overview API — organisation-wide KPIs for the admin dashboard (W-05).

Provides aggregate metrics: employees tested, click rate, credential submission
rate, reporting rate, and recent campaign summaries. Admin-only access.

Also provides manager-scoped dashboards (W-05): department managers see their
department's KPIs, team managers see their team's KPIs. Scope is derived from
the signed-in user's role and department_id — no scope parameters are accepted.
"""

import uuid
from typing import Any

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

    # Employees tested = those with at least one delivered campaign target
    # (sent_at set by the delivery task; draft/unsent targets don't count).
    tested_q = await session.execute(
        select(func.count(func.distinct(CampaignTarget.employee_id)))
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(Campaign.company_id == cid, CampaignTarget.sent_at.isnot(None))
    )
    employees_tested = tested_q.scalar() or 0

    # Denominator for rates = delivered campaign targets (the population that
    # actually received a simulation).
    sent_q = await session.execute(
        select(func.count(CampaignTarget.id))
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(Campaign.company_id == cid, CampaignTarget.sent_at.isnot(None))
    )
    sent_count = sent_q.scalar() or 0

    clicked_q = await session.execute(
        select(func.count(SecurityEvent.id))
        .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
        .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
        .where(
            Campaign.company_id == cid,
            CampaignTarget.sent_at.isnot(None),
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
            CampaignTarget.sent_at.isnot(None),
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
            CampaignTarget.sent_at.isnot(None),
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
            select(func.count(CampaignTarget.id)).where(CampaignTarget.campaign_id == c.id)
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


# ---------------------------------------------------------------------------
# Manager-scoped dashboards (W-05) — department manager & team manager
# ---------------------------------------------------------------------------


class ScopedOverview(BaseModel):
    scope: str  # "department", "team" or "company"
    scope_name: str
    total_employees: int
    employees_tested: int
    flagged_employees: int
    average_score: float
    click_rate: float
    credential_submission_rate: float
    reporting_rate: float
    pending_approvals: int


def _employee_scope(user: UserAccount) -> tuple[str, uuid.UUID, Any]:
    """Return (scope_kind, scope_value, employee_filter_column).

    Department managers scope by department_id; team managers by manager_id.
    Company admins / super admins see the whole company (scope_value = the
    company id, filtered by company_id). Raises 403 for roles that should not
    use this endpoint.
    """
    from app.models.employee import Employee

    if user.role in (UserRole.COMPANY_ADMIN, UserRole.SUPER_ADMIN):
        # Whole-company scope: filter by company_id only.
        if user.company_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No organisation context for this account",
            )
        return "company", user.company_id, Employee.company_id
    if user.role == UserRole.DEPARTMENT_MANAGER:
        if user.department_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No department assigned to this account",
            )
        return "department", user.department_id, Employee.department_id
    if user.role == UserRole.TEAM_MANAGER:
        return "team", user.id, Employee.manager_id
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Manager access required",
    )


@router.get("/overview-scoped", response_model=ScopedOverview)
async def dashboard_overview_scoped(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ScopedOverview:
    """Manager-scoped dashboard KPIs (W-05). Scope derived from role — no params."""
    from app.models.department import Department
    from app.models.employee import Employee
    from app.models.risk import RiskProfile

    scope_kind, scope_value, scope_col = _employee_scope(user)

    # Scope name for display
    if scope_kind == "department":
        dept_q = await session.execute(select(Department.name).where(Department.id == scope_value))
        scope_name = dept_q.scalar() or "Department"
    elif scope_kind == "company":
        scope_name = "Whole organisation"
    else:
        scope_name = user.name or "Team"

    # Employees in scope
    total_q = await session.execute(
        select(func.count(Employee.id)).where(
            Employee.company_id == user.company_id, scope_col == scope_value
        )
    )
    total_employees = total_q.scalar() or 0

    emp_ids_q = await session.execute(
        select(Employee.id).where(Employee.company_id == user.company_id, scope_col == scope_value)
    )
    emp_ids = list(emp_ids_q.scalars().all())

    # Employees tested (have campaign targets)
    if emp_ids:
        tested_q = await session.execute(
            select(func.count(func.distinct(CampaignTarget.employee_id))).where(
                CampaignTarget.employee_id.in_(emp_ids)
            )
        )
        employees_tested = tested_q.scalar() or 0
    else:
        employees_tested = 0

    # Risk aggregates for scoped employees
    flagged_employees = 0
    average_score = 0.0
    if emp_ids:
        risk_q = await session.execute(
            select(RiskProfile).where(RiskProfile.employee_id.in_(emp_ids))
        )
        profiles = risk_q.scalars().all()
        if profiles:
            average_score = round(sum(p.overall_score for p in profiles) / len(profiles), 1)
            flagged_employees = sum(1 for p in profiles if p.flagged)

    # Event rates within scope (join events -> targets -> scoped employees)
    click_rate = 0.0
    credential_submission_rate = 0.0
    reporting_rate = 0.0
    if emp_ids:
        # Denominator = campaign targets sent to scoped employees (delivery is
        # tracked on CampaignTarget.sent_at, not via a SENT security event).
        sent_q = await session.execute(
            select(func.count(CampaignTarget.id)).where(
                CampaignTarget.employee_id.in_(emp_ids),
                CampaignTarget.sent_at.isnot(None),
            )
        )
        sent_count = sent_q.scalar() or 0
        if sent_count > 0:
            for etype, key in [
                (EventType.CLICKED, "click"),
                (EventType.CREDENTIAL_FORM_SUBMITTED, "cred"),
                (EventType.THREAT_REPORTED, "report"),
            ]:
                cnt_q = await session.execute(
                    select(func.count(SecurityEvent.id))
                    .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
                    .where(
                        CampaignTarget.employee_id.in_(emp_ids),
                        SecurityEvent.event_type == etype,
                    )
                )
                cnt = cnt_q.scalar() or 0
                rate = round((cnt / sent_count) * 100, 1)
                if key == "click":
                    click_rate = rate
                elif key == "cred":
                    credential_submission_rate = rate
                else:
                    reporting_rate = rate

    # Pending campaign approvals in scope (department managers only)
    pending_approvals = 0
    if scope_kind == "department":
        pending_q = await session.execute(
            select(func.count(Campaign.id)).where(
                Campaign.company_id == user.company_id,
                Campaign.department_id == scope_value,
                Campaign.status == CampaignStatus.DRAFT,
            )
        )
        pending_approvals = pending_q.scalar() or 0

    return ScopedOverview(
        scope=scope_kind,
        scope_name=scope_name,
        total_employees=total_employees,
        employees_tested=employees_tested,
        flagged_employees=flagged_employees,
        average_score=average_score,
        click_rate=click_rate,
        credential_submission_rate=credential_submission_rate,
        reporting_rate=reporting_rate,
        pending_approvals=pending_approvals,
    )
