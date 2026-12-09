"""Security event model — append-only behaviour events."""

import enum
import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, Enum, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, UUIDPrimaryKeyMixin


class EventType(str, enum.Enum):
    SENT = "sent"
    OPENED = "opened"
    CLICKED = "clicked"
    CREDENTIAL_FORM_VIEWED = "credential_form_viewed"
    CREDENTIAL_FORM_SUBMITTED = "credential_form_submitted"
    ATTACHMENT_OPENED = "attachment_opened"
    QR_OPENED = "qr_opened"
    WARNING_IGNORED = "warning_ignored"
    THREAT_REPORTED = "threat_reported"
    SAFE_DECISION = "safe_decision"
    TRAINING_STARTED = "training_started"
    TRAINING_COMPLETED = "training_completed"
    QUIZ_STARTED = "quiz_started"
    QUIZ_PASSED = "quiz_passed"
    QUIZ_FAILED = "quiz_failed"


class EventSource(str, enum.Enum):
    SIMULATION_EMAIL = "simulation_email"
    SIMULATION_PAGE = "simulation_page"
    TRAINING_LINK = "training_link"
    BROWSER_EXTENSION = "browser_extension"
    SYSTEM = "system"


class SecurityEvent(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Append-only behaviour events. No update/delete methods exist."""

    __tablename__ = "security_events"

    campaign_target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    employee_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    event_type: Mapped[EventType] = mapped_column(
        Enum(EventType, name="event_type"), nullable=False
    )
    event_source: Mapped[EventSource] = mapped_column(
        Enum(EventSource, name="event_source"), nullable=False
    )
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_hash: Mapped[str | None] = mapped_column(String(255))  # salted hash; raw IP never stored
    latency_ms: Mapped[int | None] = mapped_column()
    metadata_json: Mapped[dict | None] = mapped_column(JSONB)  # never contains typed credentials
