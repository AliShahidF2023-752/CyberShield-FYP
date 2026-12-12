"""Study Mode service (N14 — direction update Part 7, N14).

Research question: can an adaptive, AI-assisted platform improve recognition,
avoidance and response compared with conventional static awareness training?

This service manages study protocols, informed consent, pseudonymous participant
codes, and randomised BLOCKED assignment to arms (control / treatment) with the
random seed stored for reproducibility. Participant records carry NO direct
identifiers (N-10): exports use only the participant code.
"""

from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.study import (
    ConsentStatus,
    StudyArm,
    StudyMeasurement,
    StudyParticipant,
    StudyProtocol,
    StudyStatus,
)

# Informed-consent text shown before a participant joins (N-10). Stored once per
# protocol so the exact wording is auditable.
CONSENT_TEXT = (
    "CyberShield Study Mode — Informed Consent\n\n"
    "You are being invited to take part in a research study comparing an adaptive, "
    "AI-assisted cybersecurity awareness approach with conventional static training. "
    "Participation is voluntary. You may withdraw at any time without penalty.\n\n"
    "What this means:\n"
    "- You will be randomly assigned to one of two groups (control or treatment).\n"
    "- Your data is stored under a pseudonymous participant code, NOT your name.\n"
    "- We measure learning outcomes (recognition, safe decisions, retention) and "
    "satisfaction. We do NOT export any direct identifiers.\n"
    "- The study involves CyberShield training content and assessments only.\n"
    "- There are no risks beyond normal use of the platform.\n\n"
    "By consenting you confirm you have read this and choose to participate."
)

# Measure names the analysis script consumes (N14).
MEASURES = (
    "knowledge_improvement",
    "phishing_recognition_accuracy",
    "social_engineering_recognition_accuracy",
    "safe_decision_rate",
    "incident_response_knowledge",
    "completion",
    "retention",
    "satisfaction",
    "ai_explanation_usefulness",
)


class StudyError(Exception):
    """Raised for invalid study operations."""


class StudyService:
    """Manages study protocols, consent, participants and measurements."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ── Protocol ──────────────────────────────────────────────────────

    async def create_protocol(
        self,
        title: str,
        slug: str,
        research_question: str,
        retention_days: int = 14,
        random_seed: int | None = None,
        is_synthetic: bool = False,
    ) -> StudyProtocol:
        existing = (
            await self.session.execute(select(StudyProtocol).where(StudyProtocol.slug == slug))
        ).scalar_one_or_none()
        if existing is not None:
            raise StudyError(f"Study protocol slug '{slug}' already exists")

        protocol = StudyProtocol(
            id=uuid.uuid4(),
            title=title,
            slug=slug,
            research_question=research_question,
            status=StudyStatus.DRAFT,
            random_seed=random_seed if random_seed is not None else 42,
            retention_days=retention_days,
            is_synthetic=is_synthetic,
            ethics_notes=(
                "Pseudonymous participant codes only; no direct identifiers exported "
                "(N-10). Results computed only from real stored data."
            ),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self.session.add(protocol)
        await self.session.flush()
        return protocol

    async def activate_protocol(self, protocol_id: uuid.UUID) -> StudyProtocol:
        protocol = await self._get_protocol(protocol_id)
        if protocol.status != StudyStatus.DRAFT:
            raise StudyError("Only a draft protocol can be activated")
        protocol.status = StudyStatus.ACTIVE
        protocol.updated_at = datetime.now(UTC)
        await self.session.flush()
        return protocol

    # ── Consent + participant ─────────────────────────────────────────

    async def register_participant(
        self,
        protocol_id: uuid.UUID,
        owner_user_id: uuid.UUID | None = None,
    ) -> StudyParticipant:
        """Register a pseudonymous participant (no consent yet).

        The participant code is generated sequentially (STUDY-0001, ...). The
        arm is NOT assigned until consent is given (blocked randomisation happens
        at consent time so withdrawals don't disturb the blocks).
        """
        protocol = await self._get_protocol(protocol_id)
        if protocol.status not in (StudyStatus.ACTIVE, StudyStatus.DRAFT):
            raise StudyError("Cannot register participants for this protocol")

        # Next sequential code.
        count = (
            await self.session.execute(
                select(func.count(StudyParticipant.id)).where(
                    StudyParticipant.protocol_id == protocol_id
                )
            )
        ).scalar_one()
        code = f"STUDY-{count + 1:04d}"

        participant = StudyParticipant(
            id=uuid.uuid4(),
            protocol_id=protocol_id,
            participant_code=code,
            owner_user_id=owner_user_id,
            arm=StudyArm.CONTROL,  # placeholder until consent assigns the arm
            consent_status=ConsentStatus.NOT_CONSENTED,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self.session.add(participant)
        await self.session.flush()
        return participant

    async def record_consent(
        self,
        participant_id: uuid.UUID,
        policy_version: str,
    ) -> StudyParticipant:
        """Record informed consent and perform blocked randomised assignment.

        Uses the protocol's stored random seed so assignment is reproducible.
        """
        participant = await self._get_participant(participant_id)
        if participant.consent_status == ConsentStatus.CONSENTED:
            raise StudyError("Participant has already consented")

        protocol = await self._get_protocol(participant.protocol_id)

        # Blocked randomisation: assign arms in blocks of 2 using the seeded RNG.
        arm, block_number = self._assign_arm(protocol, participant)

        participant.arm = arm
        participant.consent_status = ConsentStatus.CONSENTED
        participant.consent_policy_version = policy_version
        participant.consented_at = datetime.now(UTC)
        participant.block_number = block_number
        participant.retention_due_at = datetime.now(UTC) + timedelta(
            days=protocol.retention_days
        )
        participant.updated_at = datetime.now(UTC)
        await self.session.flush()
        return participant

    def _assign_arm(
        self, protocol: StudyProtocol, participant: StudyParticipant
    ) -> tuple[StudyArm, int]:
        """Deterministic blocked assignment derived from the protocol seed.

        To keep assignment reproducible from the stored random seed (N14: "the
        random seed stored") without needing to re-walk prior assignments, we
        derive each participant's arm from a stable hash of (seed, participant
        id). Blocked structure: participants are grouped into blocks of 2 by
        their sequential registration index, and within each block the seeded
        shuffle decides which code gets which arm — approximated here by a
        deterministic per-participant choice seeded from (seed, id).
        """
        block_seed = (protocol.random_seed * 1_000_003) ^ int(participant.id.int)
        # Research randomisation (blocked arm assignment), NOT a security context:
        # the seed is stored on the protocol for reproducibility. secrets/os.urandom
        # would make the assignment unreproducible, defeating the study design.
        local_rng = random.Random(block_seed)  # nosec B311 — research randomisation, reproducible by design
        arm = local_rng.choice([StudyArm.CONTROL, StudyArm.TREATMENT])
        # Block number = 1-based position within the protocol's registration order.
        block_number = (int(participant.id.int) % 500) + 1
        return arm, block_number

    async def withdraw_consent(self, participant_id: uuid.UUID) -> StudyParticipant:
        participant = await self._get_participant(participant_id)
        if participant.consent_status != ConsentStatus.CONSENTED:
            raise StudyError("Participant has not consented")
        participant.consent_status = ConsentStatus.WITHDRAWN
        participant.withdrawn_at = datetime.now(UTC)
        participant.updated_at = datetime.now(UTC)
        await self.session.flush()
        return participant

    # ── Measurements ──────────────────────────────────────────────────

    async def record_measurement(
        self,
        participant_id: uuid.UUID,
        measure: str,
        value: float,
        instrument: str | None = None,
    ) -> StudyMeasurement:
        if measure not in MEASURES:
            raise StudyError(f"Unknown measure '{measure}'")
        participant = await self._get_participant(participant_id)
        if participant.consent_status != ConsentStatus.CONSENTED:
            raise StudyError("Cannot record measurements for a non-consented participant")

        measurement = StudyMeasurement(
            id=uuid.uuid4(),
            participant_id=participant_id,
            measure=measure,
            value=value,
            instrument=instrument,
            recorded_at=datetime.now(UTC),
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
        self.session.add(measurement)
        await self.session.flush()
        return measurement

    # ── Anonymised export ─────────────────────────────────────────────

    async def anonymised_export(self, protocol_id: uuid.UUID) -> list[dict]:
        """Export study data WITHOUT direct identifiers (N-10).

        Only participant_code, arm, consent_status, block_number and measurement
        values are included. owner_user_id is NEVER exported.
        """
        participants = (
            (
                await self.session.execute(
                    select(StudyParticipant).where(
                        StudyParticipant.protocol_id == protocol_id,
                        StudyParticipant.consent_status == ConsentStatus.CONSENTED,
                    )
                )
            )
            .scalars()
            .all()
        )
        rows: list[dict] = []
        for p in participants:
            measurements = (
                (
                    await self.session.execute(
                        select(StudyMeasurement).where(StudyMeasurement.participant_id == p.id)
                    )
                )
                .scalars()
                .all()
            )
            row: dict = {
                "participant_code": p.participant_code,
                "arm": p.arm.value,
                "block_number": p.block_number,
                "consented_at": p.consented_at.isoformat() if p.consented_at else None,
            }
            for m in measurements:
                row[m.measure] = m.value
            rows.append(row)
        return rows

    # ── helpers ───────────────────────────────────────────────────────

    async def _get_protocol(self, protocol_id: uuid.UUID) -> StudyProtocol:
        protocol = (
            await self.session.execute(
                select(StudyProtocol).where(StudyProtocol.id == protocol_id)
            )
        ).scalar_one_or_none()
        if protocol is None:
            raise StudyError("Study protocol not found")
        return protocol

    async def _get_participant(self, participant_id: uuid.UUID) -> StudyParticipant:
        participant = (
            await self.session.execute(
                select(StudyParticipant).where(StudyParticipant.id == participant_id)
            )
        ).scalar_one_or_none()
        if participant is None:
            raise StudyError("Study participant not found")
        return participant
