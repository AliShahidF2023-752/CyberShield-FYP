"""Adaptive training assignment engine (M11, UC-23; US-22).

Pure rule-based mapping: weak risk dimension → training module topic.
No AI involved in assignment decisions.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.training import (
    AssignmentStatus,
    ModuleTopic,
    TrainingAssignment,
    TrainingModule,
)

# Dimension → module topic mapping (spec M11 contract)
DIMENSION_TO_TOPIC: dict[str, ModuleTopic] = {
    "credential_hygiene": ModuleTopic.CREDENTIAL_HYGIENE,
    "link_verification": ModuleTopic.PHISHING_LINK_RECOGNITION,
    "attachment_safety": ModuleTopic.ATTACHMENT_SAFETY,
    "warning_compliance": ModuleTopic.WARNING_COMPLIANCE,
    "threat_reporting": ModuleTopic.REPORTING_CULTURE,
    "safe_browsing": ModuleTopic.SAFE_BROWSING_BASICS,
    # training_engagement → no auto-assign (spec: "none")
}

# Due date by tier at trigger (US-22 AC1)
TIER_DUE_DAYS: dict[str, int] = {
    "Critical": 7,
    "High Risk": 14,
}
DEFAULT_DUE_DAYS = 30

# Max open assignments per employee (US-22 AC2)
MAX_OPEN_ASSIGNMENTS = 3


@dataclass
class AssignmentDecision:
    """Result of the assignment engine decision."""

    should_assign: bool
    reason: str | None = None
    module_id: uuid.UUID | None = None
    topic: ModuleTopic | None = None
    priority: int = 3
    due_days: int = DEFAULT_DUE_DAYS
    queued: bool = False  # True if behind urgent queue (max open reached)


class AssignmentEngine:
    """Deterministic training assignment logic."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def decide(
        self,
        employee_id: uuid.UUID,
        dimension: str,
        tier: str,
    ) -> AssignmentDecision:
        """
        Decide whether to auto-assign training for a weak dimension.

        Rules (US-22):
        - Map dimension → topic; training_engagement → no assign
        - No active duplicate (same employee+module, not completed)
        - Max 3 open per employee → queue behind urgent (priority field)
        - Due date by tier: Critical 7d, High Risk 14d, else 30d
        """
        # 1. Map dimension to topic
        topic = DIMENSION_TO_TOPIC.get(dimension)
        if topic is None:
            return AssignmentDecision(
                should_assign=False,
                reason=f"No training module mapped for dimension: {dimension}",
            )

        # Resolve the employee's tenant before selecting a module. Training
        # modules are tenant-owned, so a topic match must never cross tenants.
        from app.models.employee import Employee

        employee_result = await self.session.execute(
            select(Employee.company_id).where(Employee.id == employee_id)
        )
        company_id = employee_result.scalar_one_or_none()
        if company_id is None:
            return AssignmentDecision(should_assign=False, reason="Employee not found")

        # 2. Find the module for this topic within the employee's tenant.
        module = await self._find_module_by_topic(topic, company_id)
        if module is None:
            return AssignmentDecision(
                should_assign=False,
                reason=f"No active module found for topic: {topic.value}",
            )

        # 3. Check for duplicate (same employee + module, not completed)
        dup = await self._check_duplicate(employee_id, module.id)
        if dup:
            return AssignmentDecision(
                should_assign=False,
                reason="Active assignment already exists for this module",
            )

        # 4. Check open assignment count (max 3)
        open_count = await self._count_open_assignments(employee_id)
        queued = open_count >= MAX_OPEN_ASSIGNMENTS

        # 5. Determine priority and due date
        priority = 1 if tier == "Critical" else 2 if tier == "High Risk" else 3
        due_days = TIER_DUE_DAYS.get(tier, DEFAULT_DUE_DAYS)

        return AssignmentDecision(
            should_assign=True,
            module_id=module.id,
            topic=topic,
            priority=priority,
            due_days=due_days,
            queued=queued,
            reason="auto_assigned" if not queued else "queued_behind_urgent",
        )

    async def auto_assign(
        self,
        employee_id: uuid.UUID,
        dimension: str,
        tier: str,
        campaign_id: uuid.UUID | None = None,
    ) -> tuple[TrainingAssignment, str | None] | None:
        """
        Create a training assignment if the engine decides it's needed.

        Returns (assignment, raw_token) for the public lesson link, or None
        if not assigned. The raw token is returned ONCE (never stored — only
        its SHA-256 hash is persisted, spec §2 rule 6).
        """
        decision = await self.decide(employee_id, dimension, tier)
        if not decision.should_assign or decision.module_id is None:
            return None

        now = datetime.now(UTC)
        due_at = now + timedelta(days=decision.due_days)

        # Resolve the tenant (company_id is NOT NULL on TrainingAssignment via
        # TenantMixin) from the employee's own tenant scope.
        from app.models.employee import Employee

        emp_result = await self.session.execute(
            select(Employee.company_id).where(Employee.id == employee_id)
        )
        company_id = emp_result.scalar_one_or_none()
        if company_id is None:
            return None

        raw_token: str | None = None
        token_hash = None
        assigned_at = None
        status = AssignmentStatus.QUEUED if decision.queued else AssignmentStatus.ASSIGNED
        if status == AssignmentStatus.ASSIGNED:
            # Issue a per-assignment 128-bit token (raw token stored nowhere —
            # only its SHA-256 hash is persisted, spec §2 rule 6).
            from app.services.tracking import generate_tracking_token

            raw_token, token_hash, _prefix = generate_tracking_token()
            assigned_at = now

        assignment = TrainingAssignment(
            company_id=company_id,
            employee_id=employee_id,
            module_id=decision.module_id,
            campaign_id=campaign_id,
            trigger_reason=f"auto: weak dimension {dimension}",
            trigger_dimension=dimension,
            priority=decision.priority,
            status=status,
            assigned_at=assigned_at,
            due_at=due_at,
            assignment_token_hash=token_hash,
        )
        self.session.add(assignment)
        await self.session.flush()
        return assignment, raw_token

    async def promote_queued(
        self, employee_id: uuid.UUID | None = None
    ) -> list[tuple[TrainingAssignment, str]]:
        """Promote queued assignments into available open slots."""
        filters = [TrainingAssignment.status == AssignmentStatus.QUEUED]
        if employee_id is not None:
            filters.append(TrainingAssignment.employee_id == employee_id)
        result = await self.session.execute(
            select(TrainingAssignment)
            .where(*filters)
            .order_by(
                TrainingAssignment.priority.asc(),
                TrainingAssignment.due_at.asc().nulls_last(),
                TrainingAssignment.created_at.asc(),
            )
        )
        promoted: list[tuple[TrainingAssignment, str]] = []
        from app.services.tracking import generate_tracking_token

        for assignment in result.scalars().all():
            if await self._count_open_assignments(assignment.employee_id) >= MAX_OPEN_ASSIGNMENTS:
                continue
            raw_token, token_hash, _prefix = generate_tracking_token()
            assignment.status = AssignmentStatus.ASSIGNED
            assignment.assigned_at = datetime.now(UTC)
            assignment.assignment_token_hash = token_hash
            promoted.append((assignment, raw_token))
        await self.session.flush()
        return promoted

    async def _find_module_by_topic(
        self, topic: ModuleTopic, company_id: uuid.UUID
    ) -> TrainingModule | None:
        result = await self.session.execute(
            select(TrainingModule)
            .where(
                TrainingModule.company_id == company_id,
                TrainingModule.topic == topic,
                TrainingModule.active.is_(True),
            )
            .order_by(TrainingModule.difficulty.asc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def _check_duplicate(
        self, employee_id: uuid.UUID, module_id: uuid.UUID
    ) -> TrainingAssignment | None:
        result = await self.session.execute(
            select(TrainingAssignment).where(
                TrainingAssignment.employee_id == employee_id,
                TrainingAssignment.module_id == module_id,
                TrainingAssignment.status.in_(
                    [
                        AssignmentStatus.QUEUED,
                        AssignmentStatus.ASSIGNED,
                        AssignmentStatus.IN_PROGRESS,
                    ]
                ),
            )
        )
        return result.scalar_one_or_none()

    async def _count_open_assignments(self, employee_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(TrainingAssignment).where(
                TrainingAssignment.employee_id == employee_id,
                TrainingAssignment.status.in_(
                    [AssignmentStatus.ASSIGNED, AssignmentStatus.IN_PROGRESS]
                ),
            )
        )
        return len(list(result.scalars().all()))
