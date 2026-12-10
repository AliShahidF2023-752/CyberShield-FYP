"""Settings API (M15, UC-10/US-08).

GET /settings — current settings.
PUT /settings — update (versioned, audit-logged; AC1).
GET /settings/history — version history.

AC2: invalid values → 422 with field detail, nothing stored.
"""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_manager_or_above
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.schemas.settings import SettingsUpdate
from app.services.settings_svc import SettingsService, SettingsValidationError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsResponse(BaseModel):
    id: uuid.UUID
    version: int
    timezone: str
    retention_days: int
    risk_thresholds: dict
    approval_policy: dict
    frequency_limits: dict
    approved_domains: list
    extension_policy: dict
    feature_flags: dict
    changed_at: object
    change_reason: str | None

    model_config = {"from_attributes": True}


@router.get("", response_model=SettingsResponse)
async def get_settings(
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_manager_or_above),
) -> SettingsResponse:
    """Get current company settings (manager or above only)."""
    service = SettingsService(db)
    settings = await service.get_or_create_defaults(user.company_id)
    await db.commit()

    return SettingsResponse(
        id=settings.id,
        version=settings.version,
        timezone=settings.timezone,
        retention_days=settings.retention_days,
        risk_thresholds=settings.risk_thresholds,
        approval_policy=settings.approval_policy,
        frequency_limits=settings.frequency_limits,
        approved_domains=settings.approved_domains,
        extension_policy=settings.extension_policy,
        feature_flags=settings.feature_flags,
        changed_at=settings.changed_at,
        change_reason=settings.change_reason,
    )


@router.put("", response_model=SettingsResponse)
async def update_settings(
    body: SettingsUpdate,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> SettingsResponse:
    """
    Update settings (US-08 AC1: new version row, audit-logged).

    AC2: invalid values → 422, nothing stored.
    """
    if user.role not in ("company_admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin only")

    service = SettingsService(db)

    try:
        settings = await service.update(
            company_id=user.company_id,
            updates=body,
            actor_id=user.id,
            reason=body.change_reason,
        )
    except SettingsValidationError as e:
        # AC2: 422 with field detail, nothing stored
        await db.rollback()
        raise HTTPException(
            status_code=422,
            detail={"errors": e.errors},
        ) from e

    await db.commit()

    # Notify company admins that policy/settings changed (UC-10).
    from app.models.user_account import UserAccount as UAModel
    from app.services.notifications import create_notification

    admin_result = await db.execute(
        select(UAModel.id).where(
            UAModel.company_id == user.company_id,
            UAModel.role.in_(["company_admin", "super_admin"]),
        )
    )
    for admin_id in admin_result.scalars().all():
        await create_notification(
            db,
            user_id=admin_id,
            company_id=user.company_id,
            notification_type="policy_changed",
            title="Organisation settings updated",
            body=f"Settings were updated to version {settings.version}.",
            resource_type="settings",
            resource_id=settings.id,
        )
    await db.commit()

    return SettingsResponse(
        id=settings.id,
        version=settings.version,
        timezone=settings.timezone,
        retention_days=settings.retention_days,
        risk_thresholds=settings.risk_thresholds,
        approval_policy=settings.approval_policy,
        frequency_limits=settings.frequency_limits,
        approved_domains=settings.approved_domains,
        extension_policy=settings.extension_policy,
        feature_flags=settings.feature_flags,
        changed_at=settings.changed_at,
        change_reason=settings.change_reason,
    )


@router.get("/history", response_model=list[SettingsResponse])
async def get_settings_history(
    limit: int = 20,
    db: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[SettingsResponse]:
    """Get settings version history."""
    if user.role not in ("company_admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Admin only")

    service = SettingsService(db)
    history = await service.get_history(user.company_id, limit)

    return [
        SettingsResponse(
            id=s.id,
            version=s.version,
            timezone=s.timezone,
            retention_days=s.retention_days,
            risk_thresholds=s.risk_thresholds,
            approval_policy=s.approval_policy,
            frequency_limits=s.frequency_limits,
            approved_domains=s.approved_domains,
            extension_policy=s.extension_policy,
            feature_flags=s.feature_flags,
            changed_at=s.changed_at,
            change_reason=s.change_reason,
        )
        for s in history
    ]
