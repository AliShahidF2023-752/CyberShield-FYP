"""Campaign model — one simulation run by a manager."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.campaign_template import ApprovalStatus
from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class CampaignStatus(str, enum.Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class DeliveryChannel(str, enum.Enum):
    EMAIL = "email"


class Campaign(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """One simulation run by a manager."""

    __tablename__ = "campaigns"

    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[CampaignStatus] = mapped_column(
        Enum(CampaignStatus, name="campaign_status"), default=CampaignStatus.DRAFT
    )
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus, name="campaign_approval_status"), default=ApprovalStatus.DRAFT
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_policy_version: Mapped[str | None] = mapped_column(String(120))
    delivery_channel: Mapped[DeliveryChannel] = mapped_column(
        Enum(DeliveryChannel, name="delivery_channel"), default=DeliveryChannel.EMAIL
    )
    scheduled_send_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    launched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    target_snapshot_json: Mapped[dict | None] = mapped_column(JSONB)
