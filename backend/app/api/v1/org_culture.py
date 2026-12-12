"""Organisation Security Culture Intelligence API (N11 — Part 6.6).

Readiness-language dashboards (org / department / team), participation, assessment
performance, weak knowledge areas, reporting behaviour, improvement trends,
outstanding assignments, intervention recommendations, and org settings — all with
k-anonymity suppression (N-1, tie-break 6).

Org-context only. Personal-context data is NEVER exposed here regardless of the
visibility policy. Managers see aggregates; individual-level views are gated by
the org's members_visibility policy.

Endpoints:
- GET /org-culture/dashboard            — org readiness dashboard
- GET /org-culture/departments          — list departments
- GET /org-culture/department/{id}      — department dashboard
- GET /org-culture/interventions        — department intervention recommendations
- GET /org-culture/settings             — org culture settings (read)
- PUT /org-culture/settings             — update org culture settings (admin)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin, require_manager_or_above
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.services.org_culture_service import OrgCultureError, OrgCultureService

router = APIRouter(prefix="/org-culture", tags=["org-culture"])


class OrgCultureSettingsIn(BaseModel):
    members_visibility: str | None = Field(
        default=None, pattern="^(aggregate_only|manager_individual|admin_individual)$"
    )
    external_lookups_enabled: bool | None = None
    security_contact_email: str | None = Field(default=None, max_length=254)
    security_contact_name: str | None = Field(default=None, max_length=120)
    reporting_links: list[str] | None = None
    k_threshold: int | None = Field(default=None, ge=2, le=50)


async def _service(user: UserAccount, session: AsyncSession) -> OrgCultureService:
    if user.company_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User has no organisation context",
        )
    return OrgCultureService(session, user.company_id)


@router.get("/dashboard")
async def org_dashboard(
    user: UserAccount = Depends(require_manager_or_above),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Org-wide readiness dashboard (k-suppressed aggregates)."""
    svc = await _service(user, session)
    try:
        return await svc.org_dashboard()
    except OrgCultureError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/departments")
async def list_departments(
    user: UserAccount = Depends(require_manager_or_above),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    svc = await _service(user, session)
    return await svc.list_departments()


@router.get("/department/{department_id}")
async def department_dashboard(
    department_id: str,
    user: UserAccount = Depends(require_manager_or_above),
    session: AsyncSession = Depends(get_session),
) -> dict:
    svc = await _service(user, session)
    try:
        return await svc.department_dashboard(uuid.UUID(department_id))
    except (OrgCultureError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/interventions")
async def intervention_recommendations(
    user: UserAccount = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    """Department intervention recommendations (admin only)."""
    svc = await _service(user, session)
    return await svc.intervention_recommendations()


@router.get("/settings")
async def get_org_settings(
    user: UserAccount = Depends(require_manager_or_above),
    session: AsyncSession = Depends(get_session),
) -> dict:
    svc = await _service(user, session)
    try:
        return await svc.get_org_settings()
    except OrgCultureError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.put("/settings")
async def update_org_settings(
    body: OrgCultureSettingsIn,
    user: UserAccount = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Update org culture settings (admin only). Creates a new settings version."""
    from app.models.company_settings import CompanySettings

    if user.company_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No org context")

    # Get current version.
    from sqlalchemy import select

    result = await session.execute(
        select(CompanySettings).where(
            CompanySettings.company_id == user.company_id,
            CompanySettings.is_current == True,  # noqa: E712
        )
    )
    current = result.scalar_one_or_none()
    if current is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Settings not found")

    # Apply updates.
    updates = body.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(current, key, value)

    # Bump version + mark not current, then insert a new current row.
    from datetime import UTC, datetime

    current.is_current = False
    session.add(current)
    new_version = CompanySettings(
        id=uuid.uuid4(),
        company_id=user.company_id,
        version=current.version + 1,
        is_current=True,
        timezone=current.timezone,
        retention_days=current.retention_days,
        risk_thresholds=current.risk_thresholds,
        approval_policy=current.approval_policy,
        frequency_limits=current.frequency_limits,
        approved_domains=current.approved_domains,
        extension_policy=current.extension_policy,
        feature_flags=current.feature_flags,
        members_visibility=current.members_visibility,
        external_lookups_enabled=current.external_lookups_enabled,
        security_contact_email=current.security_contact_email,
        security_contact_name=current.security_contact_name,
        reporting_links=current.reporting_links,
        k_threshold=current.k_threshold,
        changed_by=user.id,
        changed_at=datetime.now(UTC),
        change_reason="org-culture settings update",
    )
    session.add(new_version)
    await session.commit()

    return {
        "members_visibility": new_version.members_visibility,
        "external_lookups_enabled": new_version.external_lookups_enabled,
        "security_contact_email": new_version.security_contact_email,
        "security_contact_name": new_version.security_contact_name,
        "reporting_links": new_version.reporting_links,
        "k_threshold": new_version.k_threshold,
        "version": new_version.version,
    }
