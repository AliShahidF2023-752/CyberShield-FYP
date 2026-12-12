"""Platform administration models (N12 — Part 6.7).

- PlatformPlan / PlatformSubscription: access/subscription STUB (no payments).
  Plans table only; no billing integration.
- PlatformAIConfig: AI provider configuration (provider, endpoints, models,
  feature flags). Connection-tested; never blocks the app when down.
- PlatformSecuritySettings: platform-level security settings.
- ContentReviewItem: a content review-workflow queue entry (course/lesson/path/
  question/scenario/playbook pending review).

PERSONAL/ORG data never appears here — platform analytics are aggregates only.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class PlanTier(str, enum.Enum):
    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


class SubscriptionStatus(str, enum.Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"
    PAST_DUE = "past_due"
    TRIAL = "trial"


class ReviewItemType(str, enum.Enum):
    COURSE = "course"
    LESSON = "lesson"
    PATH = "path"
    QUESTION = "question"
    SCENARIO = "scenario"
    PLAYBOOK = "playbook"


class ReviewStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"


class PlatformPlan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A subscription plan (STUB — no payments)."""

    __tablename__ = "platform_plans"

    tier: Mapped[PlanTier] = mapped_column(
        Enum(PlanTier, name="plan_tier"), nullable=False, unique=True
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Monthly seat price in the org's currency (informational only; no payment).
    price_per_seat: Mapped[int] = mapped_column(Integer, default=0)
    max_members: Mapped[int | None] = mapped_column(Integer)  # None = unlimited
    features_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class PlatformSubscription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An org's subscription to a plan (STUB — no payments)."""

    __tablename__ = "platform_subscriptions"
    __table_args__ = (
        UniqueConstraint("company_id", name="uq_subscription_company"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("platform_plans.id", ondelete="RESTRICT"),
        nullable=False,
    )
    status: Mapped[SubscriptionStatus] = mapped_column(
        Enum(SubscriptionStatus, name="subscription_status"), default=SubscriptionStatus.TRIAL
    )
    seats: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlatformAIConfig(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Platform AI configuration (single current row)."""

    __tablename__ = "platform_ai_config"

    # Provider: "openai_compatible" | "ollama".
    provider: Mapped[str] = mapped_column(String(40), default="ollama")
    # Endpoint base URL (local-only per N-3; no cloud).
    base_url: Mapped[str] = mapped_column(String(300), default="http://localhost:11434")
    # Model name(s).
    chat_model: Mapped[str] = mapped_column(String(120), default="llama3.1")
    embed_model: Mapped[str] = mapped_column(String(120), default="nomic-embed-text")
    # Feature flags (JSONB: {"assistant": true, "analysers": true, ...}).
    feature_flags: Mapped[dict] = mapped_column(JSONB, default=dict)
    # Last connection test result.
    last_connection_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_connection_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_connection_error: Mapped[str | None] = mapped_column(Text)


class PlatformSecuritySettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Platform-level security settings (single current row)."""

    __tablename__ = "platform_security_settings"

    # Registration policy.
    allow_individual_registration: Mapped[bool] = mapped_column(Boolean, default=True)
    require_email_verification: Mapped[bool] = mapped_column(Boolean, default=True)
    # MFA policy.
    mfa_required_for_admins: Mapped[bool] = mapped_column(Boolean, default=False)
    # Rate limits (informational; enforced in the app layer).
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=60)
    # External lookups platform-wide default (OFF, N-5).
    external_lookups_default: Mapped[bool] = mapped_column(Boolean, default=False)


class ContentReviewItem(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A content review-workflow queue entry.

    Points at a content row by (type, id). The platform admin approves / requests
    changes / rejects. Approved content is published to learners.
    """

    __tablename__ = "content_review_items"

    item_type: Mapped[ReviewItemType] = mapped_column(
        Enum(ReviewItemType, name="review_item_type"), nullable=False, index=True
    )
    content_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, name="review_status"), default=ReviewStatus.PENDING, index=True
    )
    submitted_by: Mapped[str | None] = mapped_column(String(120))
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
