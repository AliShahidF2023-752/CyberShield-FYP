"""Refresh session model — server-side refresh-token sessions."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class RefreshSession(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Server-side refresh-token sessions. Token stored hashed only."""

    __tablename__ = "refresh_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    token_hash: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    # Rotation family: all tokens minted from one login share an id, so
    # reuse detection revokes only that chain — not every session the user
    # has open (two devices, an org + personal context) on one replay.
    family_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
