"""Simulation Laboratory models (direction update N5 — Part 5.3).

- scenario_definitions: PLATFORM-scoped scenario content (13 categories, channels,
  difficulty 1-5, twin dimensions, premise, steps, indicators, correct action).
- scenario_sessions: PERSONAL-scoped attempt at a scenario (owner_user_id).
- scenario_decisions: PERSONAL-scoped, APPEND-ONLY per-decision log with latency.

The engine loop (Part 5.3): select -> present in a sandbox UI -> record each
decision -> evaluate -> explain indicators -> recommend lessons -> adapt
difficulty -> write twin_evidence.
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
    Index,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin

# The 13 scenario categories (Part 5.3).
SCENARIO_CATEGORIES: list[str] = [
    "phishing_emails",
    "fake_banking_sms",
    "whatsapp_impersonation",
    "qr_code_scams",
    "fake_delivery_notifications",
    "fraudulent_invoice_requests",
    "business_email_compromise",
    "fake_job_offers",
    "social_media_impersonation",
    "technical_support_scams",
    "suspicious_file_sharing",
    "ai_voice_impersonation",
    "deepfake_awareness",
]

# The 8 channels (Part 5.3).
SCENARIO_CHANNELS: list[str] = [
    "email",
    "sms",
    "whatsapp",
    "qr",
    "web",
    "voice_transcript",
    "social_post",
    "file_share",
]


class ScenarioSource(str, enum.Enum):
    AUTHORED = "authored"
    LLM_GENERATED_REVIEWED = "llm_generated_reviewed"


class ScenarioStatus(str, enum.Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class ScenarioDefinition(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A scenario definition. PLATFORM-scoped content."""

    __tablename__ = "scenario_definitions"

    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    difficulty: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3)  # 1-5
    twin_dimensions_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    premise: Mapped[str] = mapped_column(Text, nullable=False)
    # steps: list of {screen: {rendered mock content}, decisions: [{id, text,
    #   safe/unsafe/partial, value, consequence}]}
    steps_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # indicators: [{id, description, where_shown, why_it_matters}]
    indicators_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    correct_action: Mapped[str | None] = mapped_column(Text)
    verification_steps: Mapped[list | None] = mapped_column(JSONB)
    explanation: Mapped[str | None] = mapped_column(Text)
    related_lessons: Mapped[list | None] = mapped_column(JSONB)  # lesson slugs
    source: Mapped[ScenarioSource] = mapped_column(
        Enum(ScenarioSource, name="scenario_source"),
        nullable=False,
        default=ScenarioSource.AUTHORED,
    )
    status: Mapped[ScenarioStatus] = mapped_column(
        Enum(ScenarioStatus, name="scenario_status"), nullable=False, default=ScenarioStatus.DRAFT
    )
    version: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    __table_args__ = (
        Index("ix_scenario_definitions_category_diff", "category", "difficulty"),
    )


class ScenarioSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A user's attempt at a scenario. PERSONAL-scoped."""

    __tablename__ = "scenario_sessions"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scenario_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scenario_definitions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # context: "personal" or "org:<company_id>" (org assignment).
    context: Mapped[str] = mapped_column(String(64), nullable=False, default="personal")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # outcome summary: {decision_count, correct_count, indicators_caught,
    #   indicators_missed, difficulty_at_start, difficulty_adapted}
    outcome_json: Mapped[dict | None] = mapped_column(JSONB)


class ScenarioDecision(Base, UUIDPrimaryKeyMixin):
    """One decision within a session. APPEND-ONLY (Part 5.3 engine loop)."""

    __tablename__ = "scenario_decisions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scenario_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_index: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    decision_id: Mapped[str] = mapped_column(String(64), nullable=False)
    # "safe" | "unsafe" | "partial"
    classification: Mapped[str] = mapped_column(String(16), nullable=False)
    # latency in ms from screen presentation to decision.
    latency_ms: Mapped[int | None] = mapped_column(SmallInteger)
    # Whether this decision caught a specific indicator.
    indicators_caught_json: Mapped[list | None] = mapped_column(JSONB)
    made_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_scenario_decisions_session_step", "session_id", "step_index"),
    )
