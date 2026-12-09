"""Launch gate service (M8, UC-17, US-14).

Audited launch: consent checkbox required, target snapshot, audit fields.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_ip
from app.models.audit_log import AuditLog
from app.models.campaign import Campaign, CampaignStatus
from app.models.campaign_target import CampaignTarget
from app.models.campaign_template import ApprovalStatus, CampaignTemplate
from app.models.employee import Employee


class LaunchGateError(ValueError):
    """Raised when launch gate blocks the launch."""


class LaunchService:
    """Authorise + launch a campaign with full audit trail."""

    def __init__(self, session: AsyncSession, company_id: uuid.UUID):
        self.session = session
        self.company_id = company_id

    async def launch(
        self,
        campaign_id: uuid.UUID,
        *,
        actor_id: uuid.UUID,
        consent_confirmed: bool,
        consent_policy_version: str,
        client_ip: str,
        user_agent: str,
    ) -> Campaign:
        """
        UC-17/US-14: Launch gate.

        Requires:
        - consent_confirmed=true (AC1: missing → blocked)
        - campaign in draft + approved approval_status
        - approved template attached
        - ≥1 eligible target

        Stores: actor, consent_policy_version, target snapshot, timestamp,
        hash_ip(client_ip), UA → audit_logs + campaign fields.
        """
        # AC1: consent checkbox required (spec §2 rule 3)
        if not consent_confirmed:
            raise LaunchGateError("Authorisation checkbox must be confirmed before launch")

        campaign = await self._get_campaign(campaign_id)

        # Status check
        if campaign.status != CampaignStatus.DRAFT:
            raise LaunchGateError("Only draft campaigns can be launched")

        # Approval check
        if campaign.approval_status != ApprovalStatus.APPROVED:
            raise LaunchGateError("Campaign must be approved before launch")

        # Template check (UC-17 3a)
        if campaign.template_id is None:
            raise LaunchGateError("Campaign has no template attached")

        template = await self._get_template(campaign.template_id)
        if template is None or template.approval_status != ApprovalStatus.APPROVED:
            raise LaunchGateError("Attached template is not approved")

        # Target check: ≥1 eligible target
        targets = await self._get_targets(campaign_id)
        if len(targets) == 0:
            raise LaunchGateError("Campaign has no targets")

        # Build target snapshot (employee ids + emails at launch time)
        snapshot = await self._build_target_snapshot(campaign_id)

        now = datetime.now(UTC)

        # Update campaign (audit fields)
        campaign.status = CampaignStatus.ACTIVE
        campaign.consent_confirmed = True
        campaign.consent_policy_version = consent_policy_version
        campaign.launched_at = now
        campaign.target_snapshot_json = snapshot

        # Audit log (spec §2 rule 9: append-only)
        from app.models.audit_log import ActorType

        audit = AuditLog(
            company_id=self.company_id,
            actor_id=actor_id,
            actor_type=ActorType.USER_ACCOUNT,
            action="campaign.launched",
            resource_type="campaign",
            resource_id=campaign_id,
            detail_json={
                "campaign_name": campaign.name,
                "target_count": len(targets),
                "consent_policy_version": consent_policy_version,
                "ip_hash": hash_ip(client_ip),  # hashed, never raw (rule 6)
            },
            ip_hash=hash_ip(client_ip),
            user_agent=user_agent[:255],
            occurred_at=now,
        )
        self.session.add(audit)

        await self.session.flush()
        return campaign

    async def _get_campaign(self, campaign_id: uuid.UUID) -> Campaign:
        result = await self.session.execute(
            select(Campaign).where(
                Campaign.id == campaign_id,
                Campaign.company_id == self.company_id,
            )
        )
        campaign = result.scalar_one_or_none()
        if campaign is None:
            raise LaunchGateError("Campaign not found")
        return campaign

    async def _get_template(self, template_id: uuid.UUID) -> CampaignTemplate | None:
        from app.models.campaign_template import CampaignTemplate

        result = await self.session.execute(
            select(CampaignTemplate).where(
                CampaignTemplate.id == template_id,
                CampaignTemplate.company_id == self.company_id,
            )
        )
        return result.scalar_one_or_none()

    async def _get_targets(self, campaign_id: uuid.UUID) -> list[CampaignTarget]:
        result = await self.session.execute(
            select(CampaignTarget).where(
                CampaignTarget.campaign_id == campaign_id,
                CampaignTarget.company_id == self.company_id,
            )
        )
        return list(result.scalars().all())

    async def _build_target_snapshot(self, campaign_id: uuid.UUID) -> dict:
        """Snapshot employee ids + emails at launch time (immutable record)."""
        result = await self.session.execute(
            select(CampaignTarget.employee_id, Employee.email, Employee.name)
            .join(Employee, Employee.id == CampaignTarget.employee_id)
            .where(
                CampaignTarget.campaign_id == campaign_id,
                CampaignTarget.company_id == self.company_id,
            )
        )
        rows = result.all()
        return {
            "snapshot_at": datetime.now(UTC).isoformat(),
            "targets": [{"employee_id": str(r[0]), "email": r[1], "name": r[2]} for r in rows],
        }
