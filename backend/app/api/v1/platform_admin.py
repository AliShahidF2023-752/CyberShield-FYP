"""Platform Administration Portal API (N12 — Part 6.7).

Super-admin only. Subscription stub (plans, no payments), AI configuration
(provider/endpoints/models/connection test/feature flags), security settings,
content review workflow, and platform analytics (aggregates only — no personal
data, US-33 AC1).

Endpoints:
- GET  /platform-admin/plans               — list subscription plans (stub)
- POST /platform-admin/companies/{id}/subscribe — subscribe a company to a plan
- GET  /platform-admin/companies/{id}/subscription — a company's subscription
- GET  /platform-admin/ai-config           — AI configuration
- PUT  /platform-admin/ai-config           — update AI configuration
- POST /platform-admin/ai-config/test      — connection test (never blocks)
- GET  /platform-admin/security-settings   — security settings
- PUT  /platform-admin/security-settings   — update security settings
- GET  /platform-admin/review-queue        — content review queue
- POST /platform-admin/review-queue        — submit content for review
- POST /platform-admin/review-queue/{id}/review — approve / request changes / reject
- GET  /platform-admin/analytics           — platform analytics (aggregates only)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.platform_admin import PlanTier, ReviewItemType, ReviewStatus
from app.models.user_account import UserAccount
from app.services.platform_admin_service import PlatformAdminError, PlatformAdminService

router = APIRouter(prefix="/platform-admin", tags=["platform-admin"])


class SubscribeIn(BaseModel):
    tier: PlanTier
    seats: int = Field(ge=1, le=100000)


class AIConfigIn(BaseModel):
    provider: str | None = None
    base_url: str | None = Field(default=None, max_length=300)
    chat_model: str | None = Field(default=None, max_length=120)
    embed_model: str | None = Field(default=None, max_length=120)
    feature_flags: dict | None = None


class SecuritySettingsIn(BaseModel):
    allow_individual_registration: bool | None = None
    require_email_verification: bool | None = None
    mfa_required_for_admins: bool | None = None
    rate_limit_per_minute: int | None = Field(default=None, ge=1, le=10000)
    external_lookups_default: bool | None = None


class ReviewSubmitIn(BaseModel):
    item_type: ReviewItemType
    content_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)


class ReviewDecisionIn(BaseModel):
    status: ReviewStatus
    note: str | None = Field(default=None, max_length=1000)


async def _require_super_admin(user: UserAccount) -> None:
    if user.role.value != "super_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Super admin access required",
        )


async def _service(session: AsyncSession) -> PlatformAdminService:
    return PlatformAdminService(session)


@router.get("/plans")
async def list_plans(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    await _require_super_admin(user)
    svc = await _service(session)
    return await svc.list_plans()


@router.post("/companies/{company_id}/subscribe")
async def subscribe_company(
    company_id: str,
    body: SubscribeIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    try:
        sub = await svc.subscribe_company(uuid.UUID(company_id), body.tier, body.seats)
        await session.commit()
    except (PlatformAdminError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return {
        "company_id": company_id,
        "plan": body.tier.value,
        "seats": sub.seats,
        "status": sub.status.value,
    }


@router.get("/companies/{company_id}/subscription")
async def get_subscription(
    company_id: str,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict | None:
    await _require_super_admin(user)
    svc = await _service(session)
    return await svc.get_subscription(uuid.UUID(company_id))


@router.get("/ai-config")
async def get_ai_config(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    return await svc.get_ai_config()


@router.put("/ai-config")
async def update_ai_config(
    body: AIConfigIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    try:
        result = await svc.update_ai_config(
            provider=body.provider,
            base_url=body.base_url,
            chat_model=body.chat_model,
            embed_model=body.embed_model,
            feature_flags=body.feature_flags,
        )
        await session.commit()
    except PlatformAdminError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return result


@router.post("/ai-config/test")
async def test_ai_connection(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    result = await svc.test_ai_connection()
    await session.commit()
    return result


@router.get("/security-settings")
async def get_security_settings(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    return await svc.get_security_settings()


@router.put("/security-settings")
async def update_security_settings(
    body: SecuritySettingsIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    updates = body.model_dump(exclude_unset=True)
    result = await svc.update_security_settings(**updates)
    await session.commit()
    return result


@router.get("/review-queue")
async def list_review_queue(
    status_filter: ReviewStatus | None = None,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    await _require_super_admin(user)
    svc = await _service(session)
    return await svc.list_review_queue(status_filter)


@router.post("/review-queue", status_code=status.HTTP_201_CREATED)
async def submit_for_review(
    body: ReviewSubmitIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    item = await svc.submit_for_review(
        body.item_type, body.content_id, body.title, user.name or user.email
    )
    await session.commit()
    return {
        "id": str(item.id),
        "item_type": item.item_type.value,
        "title": item.title,
        "status": item.status.value,
    }


@router.post("/review-queue/{item_id}/review")
async def review_item(
    item_id: str,
    body: ReviewDecisionIn,
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    try:
        item = await svc.review_item(
            uuid.UUID(item_id), body.status, user.name or user.email, body.note
        )
        await session.commit()
    except (PlatformAdminError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return {"id": str(item.id), "status": item.status.value, "reviewed_by": item.reviewed_by}


@router.get("/analytics")
async def platform_analytics(
    user: UserAccount = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    await _require_super_admin(user)
    svc = await _service(session)
    return await svc.platform_analytics()
