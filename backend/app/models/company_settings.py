"""Company settings model — versioned, tenant-scoped (M15, UC-10).

Versioned: a new version row is inserted per change (US-08 AC1).
The current settings are the row with is_current=true per company.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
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

    # Audit trail for this version
    changed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    change_reason: Mapped[str | None] = mapped_column(Text)
