"""Company settings model — versioned, tenant-scoped (M15, UC-10).

Versioned: a new version row is inserted per change (US-08 AC1).
The current settings are the row with is_current=true per company.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class CompanySettings(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """
    Versioned company settings (UC-10).

    One row per version; exactly one row per company has is_current=true.
    Every change creates a NEW row (never updates) — audit-logged.
    """

    __tablename__ = "company_settings"
    __table_args__ = (
        UniqueConstraint("company_id", "version", name="uq_company_settings_version"),
        Index(
            "uq_company_settings_current",
            "company_id",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
    )

    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Settings payload (JSONB for flexibility; validated in the service layer)
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, default="Asia/Karachi")
    retention_days: Mapped[int] = mapped_column(Integer, nullable=False, default=365)

    # Risk thresholds (JSONB: {"flag_threshold": 55, "tiers": {...}})
    risk_thresholds: Mapped[dict] = mapped_column(JSONB, default=dict)

    # Approval policy (JSONB: {"require_dual_approval": false, ...})
    approval_policy: Mapped[dict] = mapped_column(JSONB, default=dict)

    # Frequency limits (JSONB: {"max_campaigns_per_week": 2, ...})
    frequency_limits: Mapped[dict] = mapped_column(JSONB, default=dict)

    # Approved domains for simulation links (JSONB array)
    approved_domains: Mapped[list] = mapped_column(JSONB, default=list)

    # Extension policy (JSONB: {"enforce": true, "warning_action": "block"})
    extension_policy: Mapped[dict] = mapped_column(JSONB, default=dict)

    # Feature flags (JSONB: {"browser_extension": true, ...})
    feature_flags: Mapped[dict] = mapped_column(JSONB, default=dict)

    # ── N11: Organisation Security Culture Intelligence settings ────────
    # Member visibility policy (spec tie-break 6):
    #   aggregate_only   — orgs see only k-protected aggregates (default NEW orgs)
    #   manager_individual — direct manager sees that member's org-context outcomes
    #   admin_individual — org admins see individual org-context outcomes
    # Personal-context data is NEVER visible regardless of this setting.
    members_visibility: Mapped[str] = mapped_column(String(32), default="aggregate_only")

    # Optional external lookups (N-5): OFF by default. When on, sends only the
    # minimum (a domain or hash, never message content) with an explicit
    # "External lookup" disclosure before it runs.
    external_lookups_enabled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Org security contact (shown on incident export / "I need professional help"
    # panel). Admins configure their own; no invented phone numbers.
    security_contact_email: Mapped[str | None] = mapped_column(String(254))
    security_contact_name: Mapped[str | None] = mapped_column(String(120))
    # Local emergency / reporting links configured by the org (generic URLs).
    reporting_links: Mapped[list] = mapped_column(JSONB, default=list)

    # k-anonymity threshold for org aggregates (default 5, spec tie-break 5).
    k_threshold: Mapped[int] = mapped_column(Integer, default=5)

    # Audit trail for this version
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    change_reason: Mapped[str | None] = mapped_column(Text)
