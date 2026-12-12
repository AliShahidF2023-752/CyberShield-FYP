"""Threat-to-Resilience Engine models (direction update N7 — Part 6.1).

The signature innovation: a user brings a suspicious digital experience and
CyberShield walks it through six stages — Discover, Analyse, Teach, Practise,
Defend, Improve — updating the Personal Cybersecurity Twin at the end.

Tables (all PERSONAL-scoped except none — cases are always personal or org
context via the `context` column):
- resilience_cases: the journey entity (owner, context, input_type, stage, status).
- case_artifacts: raw submitted content, ENCRYPTED AES-256-GCM, never plaintext.
- case_analyses: structured analyser result (verdict, indicators, uncertainty).
- case_steps: APPEND-ONLY stage log (each transition audited).
- case_recommendations: what the engine suggests next (explainable).
- case_practice_sessions: links a case to scenario_sessions (Practise step).
- case_defense: links to defensive guidance / incident report (Defend step).
- case_twin_updates: links evidence rows created at the Improve step.

State machine (server enforced, Part 6.1): discover -> analyse -> teach ->
practise -> defend -> improve -> closed. Each transition is audited in
case_steps. A stage cannot be skipped to Improve.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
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

# The six journey stages in order (Part 6.1).
JOURNEY_STAGES: list[str] = [
    "discover",
    "analyse",
    "teach",
    "practise",
    "defend",
    "improve",
]

# Input types a user can submit at Discover (Part 6.1).
CASE_INPUT_TYPES: list[str] = [
    "email",
    "url",
    "sms",
    "message",
    "incident_description",
    "qr_text",
]


class CaseContext(str, enum.Enum):
    PERSONAL = "personal"
    ORG = "org"


class CaseStage(str, enum.Enum):
    """The six journey stages. Stored UPPERCASE .name (project convention)."""

    DISCOVER = "discover"
    ANALYSE = "analyse"
    TEACH = "teach"
    PRACTISE = "practise"
    DEFEND = "defend"
    IMPROVE = "improve"
    CLOSED = "closed"


class CaseStatus(str, enum.Enum):
    ACTIVE = "active"
    CLOSED = "closed"
    ABANDONED = "abandoned"


class CaseActor(str, enum.Enum):
    USER = "user"
    SYSTEM = "system"


class ResilienceCase(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A Threat-to-Resilience journey. PERSONAL-scoped (owner_user_id)."""

    __tablename__ = "resilience_cases"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # context: "personal" or "org:<company_id>" (org-context case).
    context: Mapped[str] = mapped_column(String(64), nullable=False, default="personal")
    input_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # Current stage in the journey.
    stage: Mapped[CaseStage] = mapped_column(
        Enum(CaseStage, name="case_stage"),
        nullable=False,
        default=CaseStage.DISCOVER,
    )
    status: Mapped[CaseStatus] = mapped_column(
        Enum(CaseStatus, name="case_status"),
        nullable=False,
        default=CaseStatus.ACTIVE,
    )
    # Short summary shown on the dashboard "Continue your journey" card.
    summary: Mapped[str | None] = mapped_column(String(300))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_resilience_cases_owner_stage", "owner_user_id", "stage"),
    )


class CaseArtifact(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Raw submitted content. ENCRYPTED AES-256-GCM — never stored plaintext."""

    __tablename__ = "case_artifacts"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # AES-256-GCM ciphertext (hex-encoded).
    content_encrypted: Mapped[str] = mapped_column(Text, nullable=False)
    # SHA-256 hash of the plaintext (for dedup / integrity, not reversible).
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    # Truncated, redacted preview for display (never the full content).
    preview: Mapped[str | None] = mapped_column(String(300))
    # Size in bytes of the original content.
    size_bytes: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)


class CaseAnalysis(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Structured analyser result for a case (Analyse step)."""

    __tablename__ = "case_analyses"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # The AnalyserResult serialized: verdict, confidence, indicators,
    # missing_evidence, verify_safely, recommended_actions, limitations.
    result_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    analyzer_version: Mapped[str] = mapped_column(String(64), nullable=False)
    # Link to the LLM call that wrote the plain-language explanation (if any).
    llm_call_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class CaseStep(Base, UUIDPrimaryKeyMixin):
    """One stage transition. APPEND-ONLY audit log (Part 6.1)."""

    __tablename__ = "case_steps"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[CaseStage] = mapped_column(
        Enum(CaseStage, name="case_stage"), nullable=False
    )
    actor: Mapped[CaseActor] = mapped_column(
        Enum(CaseActor, name="case_actor"), nullable=False
    )
    # Optional note (e.g. "user skipped Practise").
    note: Mapped[str | None] = mapped_column(String(300))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        Index("ix_case_steps_case_recorded", "case_id", "recorded_at"),
    )


class CaseRecommendation(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A recommendation produced during the journey (explainable)."""

    __tablename__ = "case_recommendations"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # kind: lesson | scenario | toolkit | playbook | assessment
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    # Reference id (lesson slug, scenario id, etc.).
    reference_id: Mapped[str | None] = mapped_column(String(200))
    # The explainable reason (spec 4.5: every recommendation stores `reason`).
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # Which twin dimension / indicator caused it.
    caused_by: Mapped[str | None] = mapped_column(String(100))


class CasePracticeSession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Links a case to a scenario session (Practise step)."""

    __tablename__ = "case_practice_sessions"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    scenario_session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("scenario_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # "related_but_different" rule satisfied: same dimension, different channel/pretext.
    related_but_different: Mapped[bool] = mapped_column(default=True)


class CaseDefense(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Defensive guidance / incident hand-off (Defend step)."""

    __tablename__ = "case_defense"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # "prevention" (no harm done) or "incident_handoff" (user clicked/paid/etc).
    guidance_type: Mapped[str] = mapped_column(String(32), nullable=False)
    # Tailored defensive guidance steps.
    steps_json: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # If incident hand-off: link to the incident report (N8). Nullable now.
    incident_report_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class CaseTwinUpdate(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Links twin_evidence rows created at the Improve step."""

    __tablename__ = "case_twin_updates"

    case_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("resilience_cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # twin_evidence.id rows written for this case.
    evidence_ids: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    # "What changed" before/after snapshot for affected dimensions.
    what_changed_json: Mapped[dict | None] = mapped_column(JSONB)
