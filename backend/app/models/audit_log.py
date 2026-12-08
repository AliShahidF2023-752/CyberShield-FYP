"""Audit log model — append-only trail."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, UUIDPrimaryKeyMixin


class ActorType(str, enum.Enum):
    USER_ACCOUNT = "user_account"
    EMPLOYEE = "employee"
    SYSTEM = "system"
    SUPER_ADMIN = "super_admin"


class AuditLog(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Append-only audit trail. No update/delete methods exist."""

    __tablename__ = "audit_logs"

    actor_type: Mapped[ActorType] = mapped_column(
        Enum(ActorType, name="actor_type"), nullable=False
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(120))
    resource_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    detail_json: Mapped[dict | None] = mapped_column(JSONB)
    ip_hash: Mapped[str | None] = mapped_column(String(255))  # salted hash; raw IP never stored
    user_agent: Mapped[str | None] = mapped_column(String(255))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
