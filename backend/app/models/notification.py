"""Notification model."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class NotificationType(str, enum.Enum):
    CAMPAIGN_COMPLETED = "campaign_completed"
    HIGH_RISK_EMPLOYEE = "high_risk_employee"
    OVERDUE_TRAINING = "overdue_training"
    REPORT_READY = "report_ready"
    POLICY_CHANGED = "policy_changed"
    TRAINING_ASSIGNED = "training_assigned"
    CAMPAIGN_APPROVED = "campaign_approved"
    CAMPAIGN_REJECTED = "campaign_rejected"


class Notification(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """In-app notifications."""

    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    notification_type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, name="notification_type"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resource_type: Mapped[str | None] = mapped_column(String(120))
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
