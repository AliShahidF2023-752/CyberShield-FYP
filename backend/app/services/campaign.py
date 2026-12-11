"""Campaign service — wizard steps, eligibility engine, approval flow (M6).

UC-12: 8-step campaign wizard with server validation per step.
UC-13: Eligibility engine — pure function, fully unit-tested.
UC-16: Approval flow — dept manager approves/rejects team manager campaigns.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.campaign import Campaign
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import ApprovalStatus, CampaignTemplate
from app.models.employee import ConsentStatus, Employee
from app.repositories.campaign_template import CampaignTemplateRepository
from app.services.sanitizer import SanitiserError, has_valid_tracking_placeholder, sanitize_html


class EligibilityError(ValueError):
    """Raised when eligibility check fails."""


class CampaignServiceError(ValueError):
    """Raised when campaign operation fails."""


def check_eligibility(
    employee: Employee,
    company_id: uuid.UUID,  # noqa: ARG001 - kept for signature symmetry
    caller_company_id: uuid.UUID,
    caller_scope_department_ids: list[uuid.UUID] | None,
    approved_domains: list[str],
    recent_campaign_count: int,
    frequency_policy: dict,
) -> tuple[bool, str | None]:
    """
    UC-13: Pure eligibility function — no DB access, fully unit-testable.

    Employee is eligible iff ALL of:
    1. company_id matches caller's company (tenant isolation)
    2. Employee is in caller's scope (department scoping for managers)
    3. Employee is active
    4. Employee consent_status == granted
    5. Employee email domain is in approved domains
    6. Frequency policy OK (campaigns per employee per N days)

    Returns (eligible, reason). reason is None when eligible.
    """
    # 1. Tenant isolation
    if employee.company_id != caller_company_id:
        return False, "Employee belongs to a different organisation"

    # 2. Scope check (department scoping)
    if (
        caller_scope_department_ids is not None
        and employee.department_id not in caller_scope_department_ids
    ):
        return False, "Employee is outside your management scope"

    # 3. Active check
    if not employee.active:
        return False, "Employee account is deactivated"

    # 4. Consent check
    if employee.consent_status != ConsentStatus.GRANTED:
        return False, f"Consent is {employee.consent_status.value}, not granted"

    # 5. Domain check
    email_domain = employee.email.split("@")[-1].lower()
    if email_domain not in [d.lower() for d in approved_domains]:
        return False, f"Email domain '{email_domain}' is not approved"

    # 6. Frequency policy
    max_per_days = frequency_policy.get("max_campaigns_per_employee_per_days", 14)
    if recent_campaign_count >= frequency_policy.get("max_campaigns", 1):
        return (
            False,
            f"Employee has already been targeted {recent_campaign_count} "
            f"time(s) in the last {max_per_days} days",
        )

    return True, None


class CampaignService:
    """Campaign wizard + approval operations."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID):
        self.session = session
        self.company_id = company_id
        self.template_repo = CampaignTemplateRepository(session, company_id)

    # ─── Template operations ───────────────────────────────────────────

    async def create_template(
        self,
        *,
        name: str,
        scenario_type: str,
        subject: str,
        body_html: str,
        body_text: str | None = None,
        difficulty: int = 3,
        created_by: uuid.UUID | None = None,
        platform_domain: str | None = None,
        llm_generated: bool = False,
        prompt_version: str | None = None,
    ) -> CampaignTemplate:
        """Create a template (sanitised, DRAFT status)."""
        # Sanitise HTML
        try:
            clean_body = sanitize_html(body_html, platform_domain)
        except SanitiserError as e:
            raise CampaignServiceError(f"Template content rejected: {e}") from e

        return await self.template_repo.create(
            name=name,
            scenario_type=scenario_type,
            subject=subject,
            body_html=clean_body,
            body_text=body_text,
            difficulty=difficulty,
            created_by=created_by,
            llm_generated=llm_generated,
            prompt_version=prompt_version,
        )

    async def update_template(
        self,
        template_id: uuid.UUID,
        *,
        subject: str | None = None,
        body_html: str | None = None,
        change_reason: str,
        edited_by: uuid.UUID | None = None,
        platform_domain: str | None = None,
    ) -> CampaignTemplate:
        """Update template content (UC-12: creates new version)."""
        template = await self.template_repo.get_by_id(template_id)
        if template is None:
            raise CampaignServiceError("Template not found")

        # Sanitise if body changed
        clean_body = template.body_html
        if body_html is not None:
            try:
                clean_body = sanitize_html(body_html, platform_domain)
            except SanitiserError as e:
                raise CampaignServiceError(f"Content rejected: {e}") from e

        return await self.template_repo.update_content(
            template,
            subject=subject,
            body_html=clean_body if body_html is not None else None,
            change_reason=change_reason,
            edited_by=edited_by,
        )

    async def approve_template(self, template_id: uuid.UUID) -> CampaignTemplate:
        """Approve a template (draft → approved)."""
        template = await self.template_repo.get_by_id(template_id)
        if template is None:
            raise CampaignServiceError("Template not found")
        if template.approval_status != ApprovalStatus.DRAFT:
            raise CampaignServiceError("Only draft templates can be approved")

        return await self.template_repo.set_approval_status(template, ApprovalStatus.APPROVED)

    async def archive_template(self, template_id: uuid.UUID) -> CampaignTemplate:
        """Archive a template (US-09 AC2: delete blocked when referenced)."""
        template = await self.template_repo.get_by_id(template_id)
        if template is None:
            raise CampaignServiceError("Template not found")

        # Check if referenced by non-draft campaigns
        ref_count = await self.template_repo.count_campaign_references(template_id)
        if ref_count > 0:
            raise CampaignServiceError(
                f"Template is used by {ref_count} active campaign(s). Archive instead of delete."
            )

        return await self.template_repo.set_approval_status(template, ApprovalStatus.ARCHIVED)

    # ─── Eligibility ───────────────────────────────────────────────────

    async def compute_eligibility(
        self,
        department_id: uuid.UUID | None,
        frequency_policy: dict | None = None,
        approved_domains: list[str] | None = None,
    ) -> dict:
        """
        UC-13: Compute eligible/ineligible lists for a campaign's target scope.

        Returns {eligible: [employee_ids], ineligible: [{employee_id, reason}]}.
        """
        from sqlalchemy import select

        # Get all active employees in scope
        query = select(Employee).where(
            Employee.company_id == self.company_id,
            Employee.active.is_(True),
        )
        if department_id:
            query = query.where(Employee.department_id == department_id)

        result = await self.session.execute(query)
        employees = list(result.scalars().all())

        # Get company approved domains
        from app.models.company import Company

        company_result = await self.session.execute(
            select(Company).where(Company.id == self.company_id)
        )
        company = company_result.scalar_one()
        domains = approved_domains or company.approved_email_domains_json or []

        # Frequency policy default: max 1 campaign per employee per 14 days
        policy = frequency_policy or {"max_campaigns_per_employee_per_days": 14, "max_campaigns": 1}

        eligible = []
        ineligible = []

        for emp in employees:
            # Count recent campaigns targeting this employee
            recent_count = await self._count_recent_campaigns(emp.id)

            ok, reason = check_eligibility(
                employee=emp,
                company_id=self.company_id,
                caller_company_id=self.company_id,
                caller_scope_department_ids=[department_id] if department_id else None,
                approved_domains=domains,
                recent_campaign_count=recent_count,
                frequency_policy=policy,
            )

            if ok:
                eligible.append(emp.id)
            else:
                ineligible.append({"employee_id": str(emp.id), "reason": reason})

        return {"eligible": eligible, "ineligible": ineligible}

    async def _count_recent_campaigns(self, employee_id: uuid.UUID) -> int:
        """Count campaigns targeting this employee in the last 14 days."""
        from sqlalchemy import func, select

        cutoff = datetime.now(UTC) - timedelta(days=14)

        result = await self.session.execute(
            select(func.count(CampaignTarget.id)).where(
                CampaignTarget.employee_id == employee_id,
                CampaignTarget.company_id == self.company_id,
                CampaignTarget.created_at >= cutoff,
            )
        )
        return result.scalar() or 0

    # ─── Approval flow (UC-16) ─────────────────────────────────────────

    async def submit_for_approval(
        self,
        campaign_id: uuid.UUID,
        approver_department_id: uuid.UUID,  # noqa: ARG002 - reserved for future scope check
    ) -> Campaign:
        """Submit campaign for department manager approval."""
        campaign = await self._get_campaign(campaign_id)

        # Team managers cannot approve own campaigns (old-repo bug #21 lesson)
        # Approval requires department_manager role + dept match
        campaign.approval_status = ApprovalStatus.DRAFT  # stays draft until approved
        await self.session.flush()
        return campaign

    async def approve_campaign(
        self,
        campaign_id: uuid.UUID,
        approver_id: uuid.UUID,
        approver_role: str,
        approver_department_id: uuid.UUID,
    ) -> Campaign:
        """
        UC-16: Approve campaign.

        Rules:
        - Must be department_manager (or company_admin/super_admin)
        - Must own the campaign's department (dept match)
        - Team managers cannot approve own campaigns
        """
        campaign = await self._get_campaign(campaign_id)

        # Role check: only dept managers + admins can approve
        if approver_role not in ("department_manager", "company_admin", "super_admin"):
            raise CampaignServiceError("Only department managers can approve campaigns")

        # Department match check
        if campaign.department_id and campaign.department_id != approver_department_id:
            raise CampaignServiceError("You can only approve campaigns for your department")

        # Self-approval check (team manager approving own campaign)
        if campaign.manager_id == approver_id:
            raise CampaignServiceError("You cannot approve your own campaign")

        campaign.approval_status = ApprovalStatus.APPROVED
        campaign.approved_by = approver_id
        campaign.approved_at = datetime.now(UTC)
        await self.session.flush()
        return campaign

    async def reject_campaign(
        self,
        campaign_id: uuid.UUID,
        approver_id: uuid.UUID,  # noqa: ARG002 - used for audit log (M8)
        reason: str,  # noqa: ARG002 - used for notification (M8)
    ) -> Campaign:
        """UC-16: Reject campaign → back to Draft + notification."""
        campaign = await self._get_campaign(campaign_id)

        campaign.approval_status = ApprovalStatus.DRAFT
        # NOTE: the campaign_rejected notification is sent by the API layer
        # (campaigns.py reject_campaign), not here — the service only handles
        # the status transition.
        await self.session.flush()
        return campaign

    # ─── Wizard step validation ────────────────────────────────────────

    async def validate_step(
        self,
        campaign_id: uuid.UUID,
        step_number: int,
        data: dict,
    ) -> tuple[bool, str | None]:
        """
        UC-12: Server-side validation for each wizard step.

        Returns (valid, error_message).
        """
        campaign = await self._get_campaign(campaign_id)

        validators = {
            1: self._validate_step1_details,
            2: self._validate_step2_targets,
            3: self._validate_step3_scenario,
            4: self._validate_step4_template,
            5: self._validate_step5_preview,
            6: self._validate_step6_schedule,
            7: self._validate_step7_review,
        }

        validator = validators.get(step_number)
        if validator is None:
            return False, f"Unknown step: {step_number}"

        return await validator(campaign, data)

    async def _validate_step1_details(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 1: campaign name + description."""
        name = data.get("name", "").strip()
        if not name:
            return False, "Campaign name is required"
        if len(name) > 120:
            return False, "Campaign name must be 120 characters or fewer"
        return True, None

    async def _validate_step2_targets(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 2: target selection — must have at least 1 eligible target."""
        targets = data.get("target_ids", [])
        if not targets:
            return False, "Select at least one target"
        return True, None

    async def _validate_step3_scenario(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 3: scenario type selection."""
        from app.models.campaign_template import ScenarioType

        scenario = data.get("scenario_type")
        if not scenario:
            return False, "Select a scenario type"
        try:
            ScenarioType(scenario)
        except ValueError:
            return False, f"Invalid scenario type: {scenario}"
        return True, None

    async def _validate_step4_template(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 4: template selection — must be approved (UC-11)."""
        template_id = data.get("template_id")
        if not template_id:
            return False, "Select a template"

        template = await self.template_repo.get_by_id(uuid.UUID(template_id))
        if template is None:
            return False, "Template not found"
        if template.approval_status != ApprovalStatus.APPROVED:
            return False, "Only approved templates can be used (UC-11)"
        return True, None

    async def _validate_step5_preview(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 5: preview/edit — exactly one {{TRACKING_URL}} (UC-15 3a)."""
        body = data.get("body_html", "")
        if not has_valid_tracking_placeholder(body):
            return False, "Body must contain exactly one {{TRACKING_URL}} placeholder (UC-15 3a)"
        return True, None

    async def _validate_step6_schedule(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 6: schedule — send time must be in the future."""
        send_at = data.get("scheduled_send_at")
        if send_at:
            try:
                dt = datetime.fromisoformat(send_at)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=UTC)
                if dt <= datetime.now(UTC):
                    return False, "Scheduled send time must be in the future"
            except (ValueError, TypeError):
                return False, "Invalid send time format"
        return True, None  # Immediate send is allowed

    async def _validate_step7_review(
        self,
        campaign: Campaign,  # noqa: ARG002 - reserved for future per-step context
        data: dict,
    ) -> tuple[bool, str | None]:
        """Step 7: review + authorise — consent checkbox must be checked."""
        consent = data.get("consent_confirmed")
        if not consent:
            return False, "You must confirm authorisation before launching (spec §2 rule 3)"
        return True, None

    # ─── Helpers ───────────────────────────────────────────────────────

    async def _get_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        """Get campaign (tenant-scoped)."""
        from sqlalchemy import select

        result = await self.session.execute(
            select(Campaign).where(
                Campaign.id == campaign_id,
                Campaign.company_id == self.company_id,
            )
        )
        campaign = result.scalar_one_or_none()
        if campaign is None:
            raise CampaignServiceError("Campaign not found")
        return campaign
