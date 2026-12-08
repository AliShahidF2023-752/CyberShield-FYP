"""User account model (staff who sign in)."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class UserRole(str, enum.Enum):
    COMPANY_ADMIN = "company_admin"
    DEPARTMENT_MANAGER = "department_manager"
    TEAM_MANAGER = "team_manager"
    EMPLOYEE = "employee"
    SUPER_ADMIN = "super_admin"


class UserAccount(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Staff who sign in: company admin, department manager, team manager."""

    __tablename__ = "user_accounts"
    __table_args__ = (UniqueConstraint("company_id", "email", name="uq_user_company_email"),)

    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    role: Mapped[UserRole] = mapped_column(Enum(UserRole, name="user_role"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
