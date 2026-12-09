"""Campaign + template API routes (M6).

UC-11: Template library CRUD.
UC-12: Campaign wizard with step validation.
UC-16: Approval flow.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.services.campaign import CampaignService, CampaignServiceError

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


def get_current_user(token: str = Depends(lambda: None)) -> dict:  # noqa: ARG001
    """Dependency: decode JWT and return user claims."""
    # TODO: Replace with proper OAuth2 dependency in M7+
    raise HTTPException(status_code=501, detail="Auth dependency pending")


# ─── Template endpoints ────────────────────────────────────────────────


@router.get("/templates")
async def list_templates(
    approval_status: str | None = None,
    scenario_type: str | None = None,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> list[dict]:
    """List campaign templates (tenant-scoped)."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    from app.models.campaign_template import ApprovalStatus

    status_filter = ApprovalStatus(approval_status) if approval_status else None
    templates = await service.template_repo.list_all(
        approval_status=status_filter,
        scenario_type=scenario_type,
    )

    return [
        {
            "id": str(t.id),
            "name": t.name,
            "scenario_type": t.scenario_type.value,
            "subject": t.subject,
            "approval_status": t.approval_status.value,
            "difficulty": t.difficulty,
            "llm_generated": t.llm_generated,
        }
        for t in templates
    ]


@router.post("/templates", status_code=status.HTTP_201_CREATED)
async def create_template(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    """Create a campaign template (sanitised, DRAFT)."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    try:
        template = await service.create_template(
            name=body.get("name", ""),
            scenario_type=body.get("scenario_type", ""),
            subject=body.get("subject", ""),
            body_html=body.get("body_html", ""),
            body_text=body.get("body_text"),
            difficulty=body.get("difficulty", 3),
            created_by=uuid.UUID(user["sub"]) if user.get("sub") else None,
        )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "status": template.approval_status.value}


@router.put("/templates/{template_id}")
async def update_template(
    template_id: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    """Update template content (UC-12: creates new version)."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    try:
        template = await service.update_template(
            uuid.UUID(template_id),
            subject=body.get("subject"),
            body_html=body.get("body_html"),
            change_reason=body.get("change_reason", "Updated via API"),
            edited_by=uuid.UUID(user["sub"]) if user.get("sub") else None,
        )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "updated": True}


@router.post("/templates/{template_id}/approve")
async def approve_template(
    template_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    """Approve a template (draft → approved)."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    try:
        template = await service.approve_template(uuid.UUID(template_id))
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "approval_status": template.approval_status.value}


@router.post("/templates/{template_id}/archive")
async def archive_template(
    template_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    """Archive a template (US-09 AC2: delete blocked when referenced)."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    try:
        template = await service.archive_template(uuid.UUID(template_id))
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "approval_status": template.approval_status.value}


# ─── Eligibility ───────────────────────────────────────────────────────


@router.post("/eligibility")
async def compute_eligibility(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict[str, list]:
    """UC-13: Compute eligible/ineligible targets for a campaign."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    department_id = body.get("department_id")
    if department_id:
        department_id = uuid.UUID(department_id)

    return await service.compute_eligibility(
        department_id=department_id,
        frequency_policy=body.get("frequency_policy"),
        approved_domains=body.get("approved_domains"),
    )


# ─── Approval flow (UC-16) ────────────────────────────────────────────


@router.post("/{campaign_id}/approve")
async def approve_campaign(
    campaign_id: str,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    """UC-16: Approve campaign (dept manager + dept match required)."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    try:
        campaign = await service.approve_campaign(
            campaign_id=uuid.UUID(campaign_id),
            approver_id=uuid.UUID(user["sub"]),
            approver_role=user.get("role", ""),
            approver_department_id=uuid.UUID(user["department_id"])
            if user.get("department_id")
            else uuid.UUID(int=0),
        )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

    return {"id": str(campaign.id), "approval_status": campaign.approval_status.value}


@router.post("/{campaign_id}/reject")
async def reject_campaign(
    campaign_id: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: dict = Depends(get_current_user),
) -> dict:
    """UC-16: Reject campaign → back to Draft."""
    company_id = uuid.UUID(user["company_id"])
    service = CampaignService(session, company_id)

    try:
        campaign = await service.reject_campaign(
            campaign_id=uuid.UUID(campaign_id),
            approver_id=uuid.UUID(user["sub"]),
            reason=body.get("reason", ""),
        )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(campaign.id), "approval_status": campaign.approval_status.value}
