"""Company (tenant) model — root of the isolation boundary."""

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Company(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Tenant (client organisation). Never hard-deleted."""

    __tablename__ = "companies"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    country: Mapped[str] = mapped_column(String(60), nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), nullable=False)
    logo_url: Mapped[str | None] = mapped_column(Text)
    approved_email_domains_json: Mapped[list] = mapped_column(JSONB, default=list)
    risk_policy_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    campaign_policy_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    retention_days: Mapped[int] = mapped_column(Integer, default=365)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
