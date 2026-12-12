"""Incident Companion service (N8 — Part 6.4).

Guided workflow across eight states: understand -> assess -> prioritise ->
guide -> secure -> verify -> document -> educate. The LLM only rephrases and
answers follow-up questions WITHIN the playbook; it cannot invent steps outside
it (the service serves only playbook content).

Every guidance screen carries the N-6 disclaimer. The service never executes
commands, never changes accounts/devices, never asks for credentials.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.playbooks.incident_playbooks_v1 import (
    INCIDENT_CATEGORIES,
    WORKFLOW_STATES,
    get_playbook,
)
from app.models.incident import IncidentPlaybook, IncidentReport, IncidentStatus, IncidentStep

# Workflow states in order.
_STATE_ORDER: list[str] = list(WORKFLOW_STATES)


class IncidentWorkflowError(Exception):
    """Raised on an invalid workflow-state transition."""

    def __init__(self, current: str, target: str) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Invalid workflow transition: {current} -> {target}")


class IncidentService:
    """Owns the incident guided workflow."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ─── Workflow state machine (pure) ──────────────────────────────────

    @staticmethod
    def is_valid_transition(current: str, target: str) -> bool:
        """True iff target is the immediate next workflow state."""
        if current not in _STATE_ORDER or target not in _STATE_ORDER:
            return False
        return _STATE_ORDER.index(target) == _STATE_ORDER.index(current) + 1

    @staticmethod
    def next_state(current: str) -> str | None:
        idx = _STATE_ORDER.index(current) if current in _STATE_ORDER else -1
        return _STATE_ORDER[idx + 1] if 0 <= idx + 1 < len(_STATE_ORDER) else None

    # ─── Playbook access ────────────────────────────────────────────────

    async def get_playbook(self, category: str) -> dict | None:
        """Return the playbook body for a category (from DB, else seed module)."""
        result = await self._session.execute(
            select(IncidentPlaybook).where(IncidentPlaybook.category == category)
        )
        row = result.scalar_one_or_none()
        if row is not None:
            return row.body_json
        # Fallback to the authored seed module (keeps the service testable
        # without a seeded DB).
        return get_playbook(category)

    async def list_categories(self) -> list[str]:
        """Return the 11 incident categories that have a playbook."""
        return list(INCIDENT_CATEGORIES)

    # ─── Incident report lifecycle ──────────────────────────────────────

    async def start_incident(
        self,
        owner_user_id: uuid.UUID,
        category: str,
        *,
        source_case_id: uuid.UUID | None = None,
    ) -> IncidentReport:
        """Start a guided incident. Validates the category exists."""
        playbook = await self.get_playbook(category)
        if playbook is None:
            raise ValueError(f"Unknown incident category: {category}")

        report = IncidentReport(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            category=category,
            status=IncidentStatus.ACTIVE,
            workflow_state="understand",
            source_case_id=source_case_id,
        )
        self._session.add(report)
        await self._session.flush()

        # Audit the starting state.
        await self._log_step(report.id, owner_user_id, "understand")
        await self._session.flush()
        return report

    async def advance_workflow(
        self,
        report: IncidentReport,
        target_state: str,
        *,
        ticked_steps: list[int] | None = None,
        note: str | None = None,
    ) -> IncidentReport:
        """Advance the workflow to the next state (server-enforced order)."""
        if not self.is_valid_transition(report.workflow_state, target_state):
            raise IncidentWorkflowError(report.workflow_state, target_state)

        report.workflow_state = target_state
        # Reaching "document" marks the report documented.
        if target_state == "document":
            report.status = IncidentStatus.DOCUMENTED
        if target_state == "educate":
            report.status = IncidentStatus.CLOSED

        await self._log_step(report.id, report.owner_user_id, target_state, ticked_steps, note)
        await self._session.flush()
        return report

    async def record_narrative(self, report: IncidentReport, narrative: str) -> IncidentReport:
        """Document step: store what happened / timeline / actions taken."""
        report.narrative = narrative
        report.documented_at = datetime.now(UTC)
        await self._session.flush()
        return report

    async def _log_step(
        self,
        report_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        state: str,
        ticked_steps: list[int] | None = None,
        note: str | None = None,
    ) -> IncidentStep:
        step = IncidentStep(
            id=uuid.uuid4(),
            report_id=report_id,
            owner_user_id=owner_user_id,
            workflow_state=state,
            ticked_steps_json=ticked_steps,
            note=note,
            recorded_at=datetime.now(UTC),
        )
        self._session.add(step)
        return step

    async def get_steps(self, report_id: uuid.UUID) -> list[IncidentStep]:
        result = await self._session.execute(
            select(IncidentStep)
            .where(IncidentStep.report_id == report_id)
            .order_by(IncidentStep.recorded_at.asc())
        )
        return list(result.scalars().all())
