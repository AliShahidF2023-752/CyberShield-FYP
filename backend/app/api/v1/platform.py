"""Super Admin console API (P2-2, UC-04/31; W-32/33; US-04/33).

Platform-level operations for the super_admin role:
- GET    /platform/overview        — aggregate-only dashboard (US-33 AC1)
- POST   /platform/companies       — create client organisation (US-04 AC1)
- POST   /platform/companies/{id}/suspend     — suspend (AC2: users blocked,
                                                data retained)
- POST   /platform/companies/{id}/reactivate  — reactivate
- POST   /platform/companies/{id}/invite-admin — first-admin invitation

US-04 AC2: duplicate company name → 409.
US-33 AC1: aggregates only — no personal data anywhere in responses.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.core.security import hash_password
from app.models.campaign import Campaign
from app.models.campaign_target import CampaignTarget
from app.models.company import Company
from app.models.department import Department
from app.models.employee import Employee
from app.models.user_account import UserAccount, UserRole

router = APIRouter(prefix="/platform", tags=["super-admin"])


# ── Schemas ────────────────────────────────────────────────────────────


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    country: str = Field(min_length=2, max_length=60)
    timezone: str = Field(default="Asia/Karachi", max_length=60)
    approved_email_domains: list[str] = Field(default_factory=list)


class CompanyResponse(BaseModel):
    id: str
    name: str
    slug: str
    country: str
    timezone: str
    active: bool
    created_at: datetime


class CompanyAggregates(BaseModel):
    id: str
    name: str
    active: bool
    employee_count: int
    campaign_count: int
    click_rate: float | None


class PlatformOverview(BaseModel):
    """US-33 AC1: aggregates only — no personal data."""

    total_companies: int
    active_companies: int
    suspended_companies: int
    total_employees: int
    total_managers: int
    total_campaigns: int
    active_campaigns: int
    avg_click_rate: float | None
    companies: list[CompanyAggregates]


# ── Helpers ────────────────────────────────────────────────────────────


def _require_super_admin(user: UserAccount) -> None:
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super admin access required",
        )


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug or "company"


async def _unique_slug(session: AsyncSession, name: str) -> str:
    base = _slugify(name)
    slug = base
    suffix = 2
    while True:
        result = await session.execute(select(Company).where(Company.slug == slug))
        if result.scalar_one_or_none() is None:
            return slug
        slug = f"{base}-{suffix}"
        suffix += 1


async def _company_aggregates(session: AsyncSession, company: Company) -> CompanyAggregates:
    emp_count = (
        await session.execute(
            select(func.count()).select_from(Employee).where(Employee.company_id == company.id)
        )
    ).scalar() or 0

    camp_count = (
        await session.execute(
            select(func.count()).select_from(Campaign).where(Campaign.company_id == company.id)
        )
    ).scalar() or 0

    # Click rate = clicked / sent across all targets
    sent = (
        await session.execute(
            select(func.count())
            .select_from(CampaignTarget)
            .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
            .where(
                Campaign.company_id == company.id,
                CampaignTarget.sent_at.isnot(None),
            )
        )
    ).scalar() or 0

    clicked = (
        await session.execute(
            select(func.count())
            .select_from(CampaignTarget)
            .join(Campaign, CampaignTarget.campaign_id == Campaign.id)
            .where(
                Campaign.company_id == company.id,
                CampaignTarget.first_clicked_at.isnot(None),
            )
        )
    ).scalar() or 0

    click_rate = round((clicked / sent) * 100, 1) if sent > 0 else None

    return CompanyAggregates(
        id=str(company.id),
        name=company.name,
        active=company.active,
        employee_count=emp_count,
        campaign_count=camp_count,
        click_rate=click_rate,
    )


@router.get("/companies", response_model=list[CompanyAggregates])
async def list_companies(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[CompanyAggregates]:
    """List all client organisations with aggregates (W-21)."""
    _require_super_admin(user)

    companies = (await session.execute(select(Company).order_by(Company.name))).scalars().all()
    return [await _company_aggregates(session, c) for c in companies]


# ── Endpoints ──────────────────────────────────────────────────────────


@router.get("/overview", response_model=PlatformOverview)
async def platform_overview(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> PlatformOverview:
    _require_super_admin(user)

    companies = (await session.execute(select(Company).order_by(Company.name))).scalars().all()

    total_employees = (
        await session.execute(select(func.count()).select_from(Employee))
    ).scalar() or 0

    total_managers = (
        await session.execute(
            select(func.count())
            .select_from(UserAccount)
            .where(UserAccount.role.in_([UserRole.TEAM_MANAGER, UserRole.DEPARTMENT_MANAGER]))
        )
    ).scalar() or 0

    total_campaigns = (
        await session.execute(select(func.count()).select_from(Campaign))
    ).scalar() or 0

    from app.models.campaign import CampaignStatus

    active_campaigns = (
        await session.execute(
            select(func.count())
            .select_from(Campaign)
            .where(Campaign.status == CampaignStatus.ACTIVE)
        )
    ).scalar() or 0

    # Platform-wide click rate
    sent = (
        await session.execute(
            select(func.count())
            .select_from(CampaignTarget)
            .where(CampaignTarget.sent_at.isnot(None))
        )
    ).scalar() or 0
    clicked = (
        await session.execute(
            select(func.count())
            .select_from(CampaignTarget)
            .where(CampaignTarget.first_clicked_at.isnot(None))
        )
    ).scalar() or 0
    avg_click_rate = round((clicked / sent) * 100, 1) if sent > 0 else None

    company_aggs = [await _company_aggregates(session, c) for c in companies]

    return PlatformOverview(
        total_companies=len(companies),
        active_companies=sum(1 for c in companies if c.active),
        suspended_companies=sum(1 for c in companies if not c.active),
        total_employees=total_employees,
        total_managers=total_managers,
        total_campaigns=total_campaigns,
        active_campaigns=active_campaigns,
        avg_click_rate=avg_click_rate,
        companies=company_aggs,
    )


@router.post("/companies", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
async def create_company(
    body: CompanyCreate,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> CompanyResponse:
    """US-04 AC1: create a client organisation. AC2: duplicate name → 409."""
    _require_super_admin(user)

    # Duplicate name check (case-insensitive)
    existing = await session.execute(
        select(Company).where(func.lower(Company.name) == body.name.lower())
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Company '{body.name}' already exists",
        )

    slug = await _unique_slug(session, body.name)
    company = Company(
        name=body.name,
        slug=slug,
        country=body.country,
        timezone=body.timezone,
        approved_email_domains_json=body.approved_email_domains,
        active=True,
    )
    session.add(company)
    await session.commit()
    await session.refresh(company)

    return CompanyResponse(
        id=str(company.id),
        name=company.name,
        slug=company.slug,
        country=company.country,
        timezone=company.timezone,
        active=company.active,
        created_at=company.created_at,
    )


@router.post("/companies/{company_id}/suspend")
async def suspend_company(
    company_id: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """US-04 AC2: suspend → users blocked, data retained (never deleted)."""
    _require_super_admin(user)

    result = await session.execute(select(Company).where(Company.id == uuid.UUID(company_id)))
    company = result.scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    company.active = False
    # Block all users in the company (they cannot log in while suspended)
    users_result = await session.execute(
        select(UserAccount).where(UserAccount.company_id == company.id)
    )
    for u in users_result.scalars().all():
        u.active = False
    await session.commit()

    return {"suspended": True, "company_id": company_id, "users_blocked": True}


@router.post("/companies/{company_id}/reactivate")
async def reactivate_company(
    company_id: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    _require_super_admin(user)

    result = await session.execute(select(Company).where(Company.id == uuid.UUID(company_id)))
    company = result.scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    company.active = True
    # Restore user accounts (admin must re-activate individually if needed)
    users_result = await session.execute(
        select(UserAccount).where(UserAccount.company_id == company.id)
    )
    for u in users_result.scalars().all():
        u.active = True
    await session.commit()

    return {"reactivated": True, "company_id": company_id}


class InviteAdminRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)


@router.post("/companies/{company_id}/invite-admin", status_code=status.HTTP_201_CREATED)
async def invite_first_admin(
    company_id: str,
    body: InviteAdminRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Create the first company_admin for a newly created organisation."""
    _require_super_admin(user)

    result = await session.execute(select(Company).where(Company.id == uuid.UUID(company_id)))
    company = result.scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company not found")

    # Check duplicate email within company
    existing = await session.execute(
        select(UserAccount).where(
            UserAccount.company_id == company.id,
            UserAccount.email == body.email.lower(),
        )
    )
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="User with this email already exists in the company",
        )

    # Create a default department so the admin has a scope
    dept_result = await session.execute(
        select(Department).where(Department.company_id == company.id).limit(1)
    )
    dept = dept_result.scalar_one_or_none()
    if dept is None:
        dept = Department(company_id=company.id, name="General", active=True)
        session.add(dept)
        await session.flush()

    import secrets

    temp_password = secrets.token_urlsafe(16)
    admin = UserAccount(
        company_id=company.id,
        department_id=dept.id,
        role=UserRole.COMPANY_ADMIN,
        name=body.name,
        email=body.email.lower(),
        password_hash=hash_password(temp_password),
        active=True,
    )
    session.add(admin)
    await session.commit()

    # In production this would send an invitation email; here we return the
    # temp password once (super admin delivers it through a secure channel).
    return {
        "admin_id": str(admin.id),
        "email": admin.email,
        "temporary_password": temp_password,
        "note": "Deliver this password through a secure channel; it is shown once.",
    }
