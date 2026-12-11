"""Employee model — simulation targets with consent tracking."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ConsentStatus(str, enum.Enum):
    PENDING = "pending"
    GRANTED = "granted"
    REVOKED = "revoked"


class EnrollmentStatus(str, enum.Enum):
    NOT_ENROLLED = "not_enrolled"
    ENROLLED = "enrolled"


class Employee(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Simulation targets with consent tracking; each has one team manager."""

    __tablename__ = "employees"
    __table_args__ = (UniqueConstraint("company_id", "email", name="uq_employee_company_email"),)

    department_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    employee_code: Mapped[str | None] = mapped_column(String(64))
    job_title: Mapped[str | None] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    enrollment_status: Mapped[EnrollmentStatus] = mapped_column(
        Enum(EnrollmentStatus, name="enrollment_status"), default=EnrollmentStatus.NOT_ENROLLED
    )
    consent_status: Mapped[ConsentStatus] = mapped_column(
        Enum(ConsentStatus, name="consent_status"), default=ConsentStatus.PENDING
    )
    consent_recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_policy_version: Mapped[str | None] = mapped_column(String(120))
    # N1: a roster entry can be claimed by a real global account via an
    # invitation. Nullable — most roster rows have no login yet.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), index=True
    )
