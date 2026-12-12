"""Personal Defense Toolkit models (direction update N9 — Part 6.5).

- toolkit_runs: PERSONAL-scoped record that a tool was used. Stores ONLY
  non-sensitive metadata (tool id, outcome summary, dimensions touched). The
  password tool NEVER stores the password (browser-only — nothing is sent).
- checklist_progress: PERSONAL-scoped per-user checklist item completion.
  Completing an item writes small twin_evidence (tool_use weight 0.2) through
  EvidenceService — never directly here.

Privacy (N-1): owner_user_id set, company_id NULL; invisible to orgs unless the
user explicitly shares a specific item via share_grants.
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
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ToolkitRunStatus(str, enum.Enum):
    COMPLETED = "completed"
    ABANDONED = "abandoned"


class ToolkitRun(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """One use of a toolkit tool. PERSONAL-scoped. Non-sensitive metadata only."""

    __tablename__ = "toolkit_runs"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tool_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[ToolkitRunStatus] = mapped_column(
        Enum(ToolkitRunStatus, name="toolkit_run_status"),
        nullable=False,
        default=ToolkitRunStatus.COMPLETED,
    )
    # Non-sensitive outcome summary (e.g. "verdict=suspicious", "3/8 items done").
    # NEVER the password, NEVER raw submitted content.
    outcome_summary: Mapped[str | None] = mapped_column(String(300))
    # Which Twin dimensions this run touched (for the Digital Safety Checkup).
    dimensions_json: Mapped[list | None] = mapped_column(JSONB)
    # Link to a resilience case if the user chose "Start a Resilience Journey".
    source_case_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class ChecklistProgress(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Per-user checklist item completion. PERSONAL-scoped."""

    __tablename__ = "checklist_progress"

    owner_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    tool_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    item_id: Mapped[str] = mapped_column(String(64), nullable=False)
    completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Note the user attached to this item (optional, non-sensitive).
    note: Mapped[str | None] = mapped_column(Text)
