"""Incident Companion models (direction update N8 — Part 6.4).

- incident_playbooks: PLATFORM-scoped authored playbooks (11 categories).
  Stored as versioned JSON (the authored source of truth is the seed module;
  this table lets admins view/audit what is served).
- incident_reports: PERSONAL-scoped incident records the user documents.
- incident_steps: PERSONAL-scoped, APPEND-ONLY workflow progress (which
  workflow state + containment steps ticked off).

The LLM only rephrases/answers WITHIN a playbook; it cannot invent steps
outside it (enforced by serving only playbook content). Every guidance screen
carries the N-6 disclaimer.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class IncidentStatus(str, enum.Enum):
    ACTIVE = "active"
    DOCUMENTED = "documented"
    CLOSED = "closed"


class IncidentPlaybook(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """An authored incident playbook. PLATFORM-scoped content."""

    __tablename__ = "incident_playbooks"

    category: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    urgency: Mapped[str] = mapped_column(String(16), nullable=False)
    # The full playbook body (triage, containment, securing, verification,
    # what-not-to-do, escalation, prevention).
    body_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    active: Mapped[bool] = mapped_column(default=True)


class IncidentReport(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A user's documented incident. PERSONAL-scoped."""

    __tablename__ = "incident_reports"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[IncidentStatus] = mapped_column(
        Enum(IncidentStatus, name="incident_status"),
        nullable=False,
        default=IncidentStatus.ACTIVE,
    )
    # Current workflow state (understand/assess/.../educate).
    workflow_state: Mapped[str] = mapped_column(String(32), nullable=False, default="understand")
    # What happened, timeline, actions taken (the Document step output).
    narrative: Mapped[str | None] = mapped_column(Text)
    # Link back to a resilience case if the incident came from a case hand-off.
    source_case_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    documented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class IncidentStep(Base, UUIDPrimaryKeyMixin):
    """One workflow-progress row. APPEND-ONLY."""

    __tablename__ = "incident_steps"

    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incident_reports.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Workflow state reached (understand/assess/prioritise/guide/secure/verify/document/educate).
    workflow_state: Mapped[str] = mapped_column(String(32), nullable=False)
    # Containment/securing step indices ticked off at this state.
    ticked_steps_json: Mapped[list | None] = mapped_column(JSONB)
    note: Mapped[str | None] = mapped_column(String(300))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
