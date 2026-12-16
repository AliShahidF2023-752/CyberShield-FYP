"""Public simulation page service (M9, UC-19).

Token validation: lookup by prefix → compare SHA-256 → expiry check.
Invalid/expired: neutral invalid page, nothing recorded (UC-19 2a).
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.campaign import Campaign
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import CampaignTemplate
from app.models.employee import Employee
from app.services.tracking import verify_tracking_token


class TokenValidationResult:
    """Result of tracking token validation."""

    def __init__(
        self,
        valid: bool,
        target: CampaignTarget | None = None,
        campaign: Campaign | None = None,
        template: CampaignTemplate | None = None,
        employee: Employee | None = None,
        reason: str = "",
    ):
        self.valid = valid
        self.target = target
        self.campaign = campaign
        self.template = template
        self.employee = employee
        self.reason = reason


class PublicSimService:
    """Validate tracking tokens and load simulation context."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def validate_token(self, prefix: str, token: str) -> TokenValidationResult:
        """
        UC-19: Validate a tracking token from a simulation link.

        Steps:
        1. Lookup target by prefix (index)
        2. Compare SHA-256 hash (constant-time)
        3. Check expiry (campaign_targets.expires_at, default launch+14d)

        Invalid/expired → neutral result, NOTHING recorded (2a).
        """
        # Step 1: lookup by prefix
        result = await self.session.execute(
            select(CampaignTarget).where(
                CampaignTarget.tracking_token_prefix == prefix,
            )
        )
        candidates = list(result.scalars().all())

        if not candidates:
            return TokenValidationResult(valid=False, reason="unknown_prefix")

        # Step 2: verify hash (constant-time compare). Prefixes are only a
        # lookup hint, not unique identifiers; collisions must not become 500s.
        target = next(
            (
                candidate
                for candidate in candidates
                if verify_tracking_token(token, candidate.tracking_token_hash)
            ),
            None,
        )
        if target is None:
            return TokenValidationResult(valid=False, reason="hash_mismatch")

        # Step 3: expiry check
        if target.expires_at and target.expires_at < datetime.now(UTC):
            return TokenValidationResult(valid=False, reason="expired")

        # Load campaign + template + employee
        camp_result = await self.session.execute(
            select(Campaign).where(
                Campaign.id == target.campaign_id,
                Campaign.company_id == target.company_id,
            )
        )
        campaign = camp_result.scalar_one_or_none()
        if campaign is None:
            return TokenValidationResult(valid=False, reason="campaign_missing")

        tmpl_result = await self.session.execute(
            select(CampaignTemplate).where(
                CampaignTemplate.id == campaign.template_id,
                CampaignTemplate.company_id == target.company_id,
            )
        )
        template = tmpl_result.scalar_one_or_none()

        emp_result = await self.session.execute(
            select(Employee).where(
                Employee.id == target.employee_id,
                Employee.company_id == target.company_id,
            )
        )
        employee = emp_result.scalar_one_or_none()

        return TokenValidationResult(
            valid=True,
            target=target,
            campaign=campaign,
            template=template,
            employee=employee,
        )
