"""Campaign + template API routes (M6).

UC-11: Template library CRUD.
UC-12: Campaign wizard with step validation.
UC-16: Approval flow.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, parse_uuid, require_admin
from app.core.db import get_session
from app.models.user_account import UserAccount, UserRole
from app.services.campaign import CampaignService, CampaignServiceError
from app.services.notifications import create_notification

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


# ─── Template endpoints ────────────────────────────────────────────────


@router.get("/templates")
async def list_templates(
    approval_status: str | None = None,
    scenario_type: str | None = None,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict]:
    """List campaign templates (tenant-scoped)."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    from app.models.campaign_template import ApprovalStatus

    if approval_status:
        try:
            status_filter = ApprovalStatus(approval_status)
        except ValueError as exc:
            valid = [item.value for item in ApprovalStatus]
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid approval_status '{approval_status}'. Valid values: {valid}",
            ) from exc
    else:
        status_filter = None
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
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Create a campaign template (sanitised, DRAFT)."""
    from app.models.campaign_template import ScenarioType

    company_id = user.company_id
    service = CampaignService(session, company_id)

    # Validate scenario_type — must be a valid enum value (empty string is
    # rejected by the DB enum and would 500). Default to credential_harvest.
    raw_scenario = body.get("scenario_type") or "credential_harvest"
    try:
        scenario_type = ScenarioType(raw_scenario).value
    except ValueError as e:
        valid = [s.value for s in ScenarioType]
        raise HTTPException(
            status_code=422,
            detail=f"Invalid scenario_type '{raw_scenario}'. Valid values: {valid}",
        ) from e

    try:
        template = await service.create_template(
            name=body.get("name", ""),
            scenario_type=scenario_type,
            subject=body.get("subject", ""),
            body_html=body.get("body_html", ""),
            body_text=body.get("body_text"),
            difficulty=body.get("difficulty", 3),
            created_by=user.id,
        )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "status": template.approval_status.value}


@router.put("/templates/{template_id}")
async def update_template(
    template_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Update template content (UC-12: creates new version)."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    try:
        template = await service.update_template(
            template_id,
            subject=body.get("subject"),
            body_html=body.get("body_html"),
            change_reason=body.get("change_reason", "Updated via API"),
            edited_by=user.id,
        )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "updated": True}


@router.post("/templates/{template_id}/approve")
async def approve_template(
    template_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Approve a template (draft → approved)."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    try:
        template = await service.approve_template(template_id)
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "approval_status": template.approval_status.value}


@router.post("/templates/{template_id}/archive")
async def archive_template(
    template_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Archive a template (US-09 AC2: delete blocked when referenced)."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    try:
        template = await service.archive_template(template_id)
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return {"id": str(template.id), "approval_status": template.approval_status.value}


# ─── Eligibility ───────────────────────────────────────────────────────


@router.post("/eligibility")
async def compute_eligibility(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict[str, list]:
    """UC-13: Compute eligible/ineligible targets for a campaign."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    department_id = body.get("department_id")
    if department_id:
        department_id = parse_uuid(department_id, "department_id")

    return await service.compute_eligibility(
        department_id=department_id,
        frequency_policy=body.get("frequency_policy"),
        approved_domains=body.get("approved_domains"),
    )


# ─── Approval flow (UC-16) ────────────────────────────────────────────


async def _audit_campaign(
    session: AsyncSession,
    *,
    company_id: uuid.UUID,
    actor_id: uuid.UUID,
    action: str,
    campaign_id: uuid.UUID,
    detail: dict | None = None,
) -> None:
    """Append an audit entry for a campaign approval action (best-effort)."""
    try:
        from datetime import UTC, datetime

        from app.models.audit_log import ActorType, AuditLog

        session.add(
            AuditLog(
                company_id=company_id,
                actor_id=actor_id,
                actor_type=ActorType.USER_ACCOUNT,
                action=action,
                resource_type="campaign",
                resource_id=campaign_id,
                detail_json=detail,
                occurred_at=datetime.now(UTC),
            )
        )
        await session.commit()
    except Exception:  # nosec B110 - pragma: no cover - audit must never break the action
        pass


@router.post("/{campaign_id}/approve")
async def approve_campaign(
    campaign_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """UC-16: Approve campaign (dept manager + dept match required)."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    try:
        campaign = await service.approve_campaign(
            campaign_id=campaign_id,
            approver_id=user.id,
            approver_role=user.role.value,
            approver_department_id=user.department_id or uuid.UUID(int=0),
        )
        # UC-33: notify the campaign's manager (creator) in-app.
        if campaign.manager_id and campaign.manager_id != user.id:
            await create_notification(
                session,
                user_id=campaign.manager_id,
                company_id=company_id,
                notification_type="campaign_approved",
                title=f"Campaign approved: {campaign.name}",
                body="Your campaign has been approved and is ready to launch.",
                resource_type="campaign",
                resource_id=campaign.id,
            )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=403, detail=str(e)) from e

    await _audit_campaign(
        session,
        company_id=company_id,
        actor_id=user.id,
        action="campaign.approved",
        campaign_id=campaign.id,
        detail={"campaign_name": campaign.name},
    )

    return {"id": str(campaign.id), "approval_status": campaign.approval_status.value}


@router.post("/{campaign_id}/reject")
async def reject_campaign(
    campaign_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """UC-16: Reject campaign → back to Draft."""
    company_id = user.company_id
    service = CampaignService(session, company_id)

    try:
        campaign = await service.reject_campaign(
            campaign_id=campaign_id,
            approver_id=user.id,
            reason=body.get("reason", ""),
        )
        # UC-33: notify the campaign's manager (creator) in-app.
        if campaign.manager_id and campaign.manager_id != user.id:
            await create_notification(
                session,
                user_id=campaign.manager_id,
                company_id=company_id,
                notification_type="campaign_rejected",
                title=f"Campaign rejected: {campaign.name}",
                body=(
                    "Your campaign was sent back to draft."
                    + (f" Reason: {body.get('reason')}" if body.get("reason") else "")
                ),
                resource_type="campaign",
                resource_id=campaign.id,
            )
        await session.commit()
    except CampaignServiceError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    await _audit_campaign(
        session,
        company_id=company_id,
        actor_id=user.id,
        action="campaign.rejected",
        campaign_id=campaign.id,
        detail={"campaign_name": campaign.name, "reason": body.get("reason", "")},
    )

    return {"id": str(campaign.id), "approval_status": campaign.approval_status.value}


# ─── Campaign CRUD (W-06/W-07) ─────────────────────────────────────────


@router.get("")
async def list_campaigns(
    status: str | None = None,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict]:
    """List campaigns (tenant-scoped, manager-scoped for managers). W-06.

    Company admins see all org campaigns. Department managers see campaigns in
    their department. Team managers see campaigns that targeted their team's
    employees (via campaign_targets.manager-scoped membership).
    """
    from sqlalchemy import func, select

    from app.models.campaign import Campaign, CampaignStatus
    from app.models.campaign_target import CampaignTarget
    from app.models.employee import Employee

    query = select(Campaign).where(Campaign.company_id == user.company_id)

    # Role-based scoping for managers
    if user.role == UserRole.EMPLOYEE:
        # Employees do not manage or administer campaigns — no campaign list access.
        raise HTTPException(
            status_code=403,
            detail="Campaign list is not available to employee accounts.",
        )
    if user.role == UserRole.DEPARTMENT_MANAGER:
        # Department managers oversee their own department AND company-wide
        # campaigns (no department filter), which they may approve.
        if user.department_id is not None:
            query = query.where(
                (Campaign.department_id == user.department_id) | (Campaign.department_id.is_(None))
            )
    elif user.role == UserRole.TEAM_MANAGER:
        # Campaigns whose targets include employees managed by this team manager
        managed_emp = select(Employee.id).where(
            Employee.company_id == user.company_id,
            Employee.manager_id == user.id,
        )
        target_subq = select(CampaignTarget.campaign_id).where(
            CampaignTarget.employee_id.in_(managed_emp)
        )
        query = query.where(Campaign.id.in_(target_subq))

    if status:
        query = query.where(Campaign.status == CampaignStatus(status))
    query = query.order_by(Campaign.created_at.desc())

    result = await session.execute(query)
    campaigns = list(result.scalars().all())

    # Count targets per campaign
    out = []
    for c in campaigns:
        count_result = await session.execute(
            select(func.count())
            .select_from(CampaignTarget)
            .where(CampaignTarget.campaign_id == c.id)
        )
        target_count = count_result.scalar() or 0
        out.append(
            {
                "id": str(c.id),
                "name": c.name,
                "description": c.description,
                "status": c.status.value,
                "approval_status": c.approval_status.value,
                "target_count": target_count,
                "created_at": c.created_at.isoformat() if c.created_at else None,
                "launched_at": c.launched_at.isoformat() if c.launched_at else None,
            }
        )
    return out


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_campaign(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Create a draft campaign. W-07 create campaign. Admin only."""
    from app.models.campaign import Campaign, CampaignStatus
    from app.models.campaign_template import ApprovalStatus, CampaignTemplate

    # Validate template exists + is approved
    template_id = body.get("template_id")
    if not template_id:
        raise HTTPException(status_code=400, detail="template_id is required")

    template_result = await session.execute(
        select(CampaignTemplate).where(
            CampaignTemplate.id == template_id,
            CampaignTemplate.company_id == user.company_id,
        )
    )
    template = template_result.scalar_one_or_none()
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if template.approval_status != ApprovalStatus.APPROVED:
        raise HTTPException(status_code=400, detail="Template must be approved first")

    # Validate department if provided
    department_id = body.get("department_id")
    dept_uuid = None
    if department_id:
        from app.models.department import Department

        dept_uuid = parse_uuid(department_id, "department_id")
        dept_result = await session.execute(
            select(Department).where(
                Department.id == dept_uuid,
                Department.company_id == user.company_id,
            )
        )
        if not dept_result.scalar_one_or_none():
            raise HTTPException(status_code=404, detail="Department not found")

    campaign = Campaign(
        company_id=user.company_id,
        department_id=dept_uuid,
        manager_id=user.id,
        template_id=template.id,
        name=body.get("name", "Untitled campaign"),
        description=body.get("description"),
        status=CampaignStatus.DRAFT,
        approval_status=ApprovalStatus.DRAFT,
    )
    session.add(campaign)
    await session.commit()
    await session.refresh(campaign)

    return {
        "id": str(campaign.id),
        "name": campaign.name,
        "status": campaign.status.value,
        "approval_status": campaign.approval_status.value,
    }


@router.post("/{campaign_id}/targets")
async def add_campaign_targets(
    campaign_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Add targets to a campaign (eligibility-checked). W-07 step 2. Admin only."""
    from app.models.campaign import Campaign
    from app.models.campaign_target import CampaignTarget
    from app.models.employee import Employee
    from app.services.tracking import generate_tracking_token

    # Verify campaign belongs to tenant
    campaign_result = await session.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.company_id == user.company_id,
        )
    )
    campaign = campaign_result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    employee_ids = body.get("employee_ids", [])
    if not employee_ids:
        raise HTTPException(status_code=400, detail="employee_ids is required")

    added = 0
    skipped = 0
    for emp_id in employee_ids:
        # Verify employee belongs to tenant (skip malformed IDs)
        try:
            emp_uuid = uuid.UUID(str(emp_id))
        except (ValueError, AttributeError, TypeError):
            skipped += 1
            continue
        emp_result = await session.execute(
            select(Employee).where(
                Employee.id == emp_uuid,
                Employee.company_id == user.company_id,
            )
        )
        employee = emp_result.scalar_one_or_none()
        if not employee:
            skipped += 1
            continue

        # Check duplicate
        existing = await session.execute(
            select(CampaignTarget).where(
                CampaignTarget.campaign_id == campaign.id,
                CampaignTarget.employee_id == employee.id,
            )
        )
        if existing.scalar_one_or_none():
            skipped += 1
            continue

        # Generate tracking token
        raw_token, token_hash, prefix = generate_tracking_token()
        target = CampaignTarget(
            company_id=user.company_id,
            campaign_id=campaign.id,
            employee_id=employee.id,
            tracking_token_hash=token_hash,
            tracking_token_prefix=prefix,
        )
        session.add(target)
        added += 1

    await session.commit()
    return {"added": added, "skipped": skipped}


@router.post("/{campaign_id}/launch")
async def launch_campaign(
    campaign_id: uuid.UUID,
    body: dict,
    request: Request,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Launch a campaign with consent gate. W-07 final step.

    Spec §2 rule 3: mandatory authorisation checkbox before launch.
    """
    from app.services.launch import LaunchGateError, LaunchService

    consent_confirmed = body.get("consent_confirmed", False)
    if not consent_confirmed:
        raise HTTPException(
            status_code=400,
            detail="Authorisation checkbox must be confirmed before launch",
        )

    service = LaunchService(session, user.company_id)
    client_ip = request.client.host if request.client else "unknown"
    user_agent = request.headers.get("user-agent", "unknown")

    try:
        campaign = await service.launch(
            campaign_id=campaign_id,
            actor_id=user.id,
            consent_confirmed=True,
            consent_policy_version=body.get("consent_policy_version", "v1"),
            client_ip=client_ip,
            user_agent=user_agent,
        )
        await session.commit()
    except LaunchGateError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    # Trigger email delivery via Celery task (US-16)
    from app.tasks.delivery import send_campaign_emails

    send_campaign_emails.delay(str(campaign.id), str(user.company_id))

    return {
        "id": str(campaign.id),
        "status": campaign.status.value,
        "launched_at": campaign.launched_at.isoformat() if campaign.launched_at else None,
    }


@router.post("/{campaign_id}/complete")
async def complete_campaign(
    campaign_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> dict:
    """Mark an active campaign as completed and notify its manager (UC-33).

    Campaigns run draft -> active -> completed. Completing fires the
    campaign_completed in-app notification to the campaign's manager.
    """
    from app.models.campaign import Campaign, CampaignStatus

    result = await session.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.company_id == user.company_id,
        )
    )
    campaign = result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.status.value != "active":
        raise HTTPException(
            status_code=400,
            detail=f"Only active campaigns can be completed (current: {campaign.status.value})",
        )

    campaign.status = CampaignStatus.COMPLETED

    # Notify the campaign's manager that it has completed.
    if campaign.manager_id:
        await create_notification(
            session,
            user_id=campaign.manager_id,
            company_id=user.company_id,
            notification_type="campaign_completed",
            title=f"Campaign completed: {campaign.name}",
            body="The campaign has been marked complete. View the results report.",
            resource_type="campaign",
            resource_id=campaign.id,
        )

    await session.commit()

    return {
        "id": str(campaign.id),
        "status": campaign.status.value,
        "completed": True,
    }


@router.get("/{campaign_id}/results")
async def campaign_results(
    campaign_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Campaign results funnel. W-08 campaign results."""
    from sqlalchemy import func, select

    from app.models.campaign import Campaign
    from app.models.campaign_target import CampaignTarget
    from app.models.security_event import SecurityEvent

    # Verify campaign belongs to tenant
    campaign_result = await session.execute(
        select(Campaign).where(
            Campaign.id == campaign_id,
            Campaign.company_id == user.company_id,
        )
    )
    campaign = campaign_result.scalar_one_or_none()
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    # Count targets
    targets_result = await session.execute(
        select(func.count())
        .select_from(CampaignTarget)
        .where(CampaignTarget.campaign_id == campaign.id)
    )
    total_targets = targets_result.scalar() or 0

    # Count delivered targets (sent_at set by the delivery task — campaigns
    # track delivery on the target row, not via a SENT security event).
    sent_result = await session.execute(
        select(func.count())
        .select_from(CampaignTarget)
        .where(
            CampaignTarget.campaign_id == campaign.id,
            CampaignTarget.sent_at.isnot(None),
        )
    )
    sent_count = sent_result.scalar() or 0

    # Count events by type
    events_result = await session.execute(
        select(SecurityEvent.event_type, func.count())
        .join(CampaignTarget, SecurityEvent.campaign_target_id == CampaignTarget.id)
        .where(CampaignTarget.campaign_id == campaign.id)
        .group_by(SecurityEvent.event_type)
    )
    event_counts = {row[0].value: row[1] for row in events_result.all()}

    return {
        "campaign_id": str(campaign.id),
        "campaign_name": campaign.name,
        "status": campaign.status.value,
        "approval_status": campaign.approval_status.value,
        "manager_id": str(campaign.manager_id) if campaign.manager_id else None,
        "department_id": str(campaign.department_id) if campaign.department_id else None,
        "total_targets": total_targets,
        "sent": sent_count,
        "opened": event_counts.get("opened", 0),
        "clicked": event_counts.get("clicked", 0),
        "credential_submitted": event_counts.get("credential_form_submitted", 0),
        "reported": event_counts.get("threat_reported", 0),
        "safe_decisions": event_counts.get("safe_decision", 0),
    }
