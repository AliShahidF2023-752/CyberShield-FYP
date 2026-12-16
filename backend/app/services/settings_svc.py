"""Settings service (M15, UC-10/US-08) — versioned, validated, audit-logged.

AC1: every change creates a NEW version row (never updates), audit-logged.
AC2: invalid values → validation error, nothing stored.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import ActorType, AuditLog
from app.models.company_settings import CompanySettings
from app.schemas.settings import SettingsUpdate

logger = logging.getLogger(__name__)

# Default settings values (spec Part G / M15 contract)
DEFAULT_SETTINGS = {
    "timezone": "Asia/Karachi",
    "retention_days": 365,
    "risk_thresholds": {"flag_threshold": 55},
    "approval_policy": {"require_dual_approval": False},
    "frequency_limits": {"max_campaigns_per_week": 2},
    "approved_domains": [],
    "extension_policy": {"enforce": True, "warning_action": "block"},
    "feature_flags": {"browser_extension": True, "rag_assistant": True},
}


class SettingsValidationError(Exception):
    """Raised when settings validation fails (US-08 AC2 → 422)."""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__(f"Settings validation failed: {errors}")


class SettingsService:
    """Tenant-scoped versioned settings."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_current(self, company_id: uuid.UUID) -> CompanySettings | None:
        """Get the current settings row for a company."""
        result = await self.session.execute(
            select(CompanySettings).where(
                CompanySettings.company_id == company_id,
                CompanySettings.is_current == True,  # noqa: E712
            )
        )
        return result.scalar_one_or_none()

    async def get_or_create_defaults(self, company_id: uuid.UUID) -> CompanySettings:
        """Get current settings, creating defaults if none exist."""
        current = await self.get_current(company_id)
        if current:
            return current

        # Create version 1 with defaults
        settings = CompanySettings(
            company_id=company_id,
            version=1,
            is_current=True,
            **DEFAULT_SETTINGS,
        )
        self.session.add(settings)
        await self.session.flush()
        return settings

    async def update(
        self,
        company_id: uuid.UUID,
        updates: SettingsUpdate,
        actor_id: uuid.UUID,
        reason: str | None = None,
    ) -> CompanySettings:
        """
        Update settings (US-08 AC1: new version row, never update).

        Raises SettingsValidationError on invalid values (AC2 → nothing stored).
        """
        # Validate via pydantic (raises ValidationError → 422)
        try:
            validated = updates.model_dump(exclude_unset=True)
        except ValidationError as e:
            raise SettingsValidationError([dict(err) for err in e.errors()]) from e

        # Extra validation: retention_days bounds
        if "retention_days" in validated:
            rd = validated["retention_days"]
            if not (30 <= rd <= 2555):  # 30 days to 7 years
                raise SettingsValidationError(
                    [{"loc": ["retention_days"], "msg": "Must be between 30 and 2555"}]
                )

        # Get current to determine next version
        current = await self.get_or_create_defaults(company_id)
        next_version = current.version + 1

        # Mark current as not-current
        await self.session.execute(
            update(CompanySettings)
            .where(
                CompanySettings.company_id == company_id,
                CompanySettings.is_current == True,  # noqa: E712
            )
            .values(is_current=False)
        )

        # Create new version row
        new_settings = CompanySettings(
            company_id=company_id,
            version=next_version,
            is_current=True,
            timezone=validated.get("timezone", current.timezone),
            retention_days=validated.get("retention_days", current.retention_days),
            risk_thresholds=validated.get("risk_thresholds", current.risk_thresholds),
            approval_policy=validated.get("approval_policy", current.approval_policy),
            frequency_limits=validated.get("frequency_limits", current.frequency_limits),
            approved_domains=validated.get("approved_domains", current.approved_domains),
            extension_policy=validated.get("extension_policy", current.extension_policy),
            feature_flags=validated.get("feature_flags", current.feature_flags),
            members_visibility=current.members_visibility,
            external_lookups_enabled=current.external_lookups_enabled,
            security_contact_email=current.security_contact_email,
            security_contact_name=current.security_contact_name,
            reporting_links=current.reporting_links,
            k_threshold=current.k_threshold,
            changed_by=actor_id,
            changed_at=datetime.now(UTC),
            change_reason=reason,
        )
        self.session.add(new_settings)

        # Keep Company table's approved_email_domains_json / timezone / retention_days
        # in sync with versioned CompanySettings so employee creation & org pages match.
        from app.models.company import Company

        company = await self.session.get(Company, company_id)
        if company is not None:
            if "approved_domains" in validated:
                company.approved_email_domains_json = validated["approved_domains"]
            if "timezone" in validated:
                company.timezone = validated["timezone"]
            if "retention_days" in validated:
                company.retention_days = validated["retention_days"]

        # Audit log (AC1: every change is audit-logged)
        audit = AuditLog(
            company_id=company_id,
            actor_type=ActorType.USER_ACCOUNT,
            actor_id=actor_id,
            action="settings.updated",
            resource_type="company_settings",
            resource_id=new_settings.id,
            detail_json={
                "version": next_version,
                "changed_fields": list(validated.keys()),
            },
            occurred_at=datetime.now(UTC),
        )
        self.session.add(audit)

        await self.session.flush()
        logger.info(
            "Settings updated for company %s → version %d",
            company_id,
            next_version,
        )
        return new_settings

    async def get_history(self, company_id: uuid.UUID, limit: int = 20) -> list[CompanySettings]:
        """Get settings version history (newest first)."""
        result = await self.session.execute(
            select(CompanySettings)
            .where(CompanySettings.company_id == company_id)
            .order_by(CompanySettings.version.desc())
            .limit(limit)
        )
        return list(result.scalars().all())
