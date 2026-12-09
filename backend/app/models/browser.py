"""Browser extension models — enrolments and security events."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class BrowserEventType(str, enum.Enum):
    WARNING_SHOWN = "warning_shown"
    WARNING_IGNORED = "warning_ignored"
    SAFE_DECISION = "safe_decision"
    THREAT_REPORTED = "threat_reported"


class PolicyAction(str, enum.Enum):
    WARN = "warn"
    BLOCK = "block"
    ALLOW = "allow"


class BrowserEnrollment(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Consent-based extension enrolment."""

    __tablename__ = "browser_enrollments"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    extension_instance_id: Mapped[str] = mapped_column(String(64), nullable=False)
    enrollment_token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    issued_token_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extension_version: Mapped[str | None] = mapped_column(String(120))


class BrowserSecurityEvent(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Append-only extension events with hashed domains only. No update/delete."""

    __tablename__ = "browser_security_events"

    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    extension_instance_id: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[BrowserEventType] = mapped_column(
        Enum(BrowserEventType, name="browser_event_type"), nullable=False
    )
    domain_hash: Mapped[str] = mapped_column(String(255), nullable=False)  # no full URL
    risk_category: Mapped[str | None] = mapped_column(String(120))
    policy_action: Mapped[PolicyAction | None] = mapped_column(
        Enum(PolicyAction, name="policy_action")
    )
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB)
