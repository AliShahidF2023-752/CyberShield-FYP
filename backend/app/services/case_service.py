"""CaseService — the Resilience Journey orchestrator (N7 — Part 6.1).

Owns the six-stage state machine: discover -> analyse -> teach -> practise ->
defend -> improve -> closed. Each transition is audited in case_steps (the
server enforces order; a stage cannot be skipped to Improve).

Flow of responsibility (Part 1.2a):
- Analysers produce verified evidence (N6 email/SMS/URL analysers).
- The Learning Center supplies the lesson (Teach).
- The Simulation Lab supplies related practice (Practise).
- The Incident Companion supplies defensive guidance (Defend).
- EvidenceService records improvement (Improve) — the single write path.
- The Recommendation Engine decides what happens next.

This service is the spine; it does NOT compute twin scores itself — it calls
EvidenceService.record() for every twin write (Part 1.2a contract).
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_url
from app.models.identity import Membership, MembershipStatus
from app.models.resilience import (
    CASE_INPUT_TYPES,
    CaseActor,
    CaseAnalysis,
    CaseArtifact,
    CaseDefense,
    CasePracticeSession,
    CaseRecommendation,
    CaseStage,
    CaseStatus,
    CaseStep,
    CaseTwinUpdate,
    ResilienceCase,
)
from app.models.twin import normalize_origin, origin_company_id

# Max content size for a submitted artifact (Part 6.1: validate size/type).
# 256 KiB is generous for an email/SMS/URL paste; never open attachments.
MAX_CONTENT_BYTES = 256 * 1024

# The ordered stage sequence (matches JOURNEY_STAGES, as CaseStage enums).
_STAGE_ORDER: list[CaseStage] = [
    CaseStage.DISCOVER,
    CaseStage.ANALYSE,
    CaseStage.TEACH,
    CaseStage.PRACTISE,
    CaseStage.DEFEND,
    CaseStage.IMPROVE,
    CaseStage.CLOSED,
]


class StageTransitionError(Exception):
    """Raised when an invalid stage transition is attempted."""

    def __init__(self, current: CaseStage, target: CaseStage) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Invalid stage transition: {current.value} -> {target.value}")


class CaseService:
    """Orchestrates the Resilience Journey and enforces the state machine."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ─── State machine (pure, testable without DB) ──────────────────────

    @staticmethod
    def is_valid_transition(current: CaseStage, target: CaseStage) -> bool:
        """True iff target is the immediate next stage after current.

        A closed case cannot transition. No skipping, no going backwards.
        """
        if current == CaseStage.CLOSED:
            return False
        try:
            current_idx = _STAGE_ORDER.index(current)
        except ValueError:
            return False
        next_stage = _STAGE_ORDER[current_idx + 1] if current_idx + 1 < len(_STAGE_ORDER) else None
        return target == next_stage

    @staticmethod
    def next_stage(current: CaseStage) -> CaseStage | None:
        """Return the next stage after current, or None if closed/unknown."""
        try:
            idx = _STAGE_ORDER.index(current)
        except ValueError:
            return None
        return _STAGE_ORDER[idx + 1] if idx + 1 < len(_STAGE_ORDER) else None

    # ─── Discover step ──────────────────────────────────────────────────

    @staticmethod
    def validate_input(input_type: str, content: str) -> None:
        """Validate the submitted input type and size (Part 6.1).

        Raises ValueError on invalid type or oversized content. Never opens
        attachments (content is treated as text only).
        """
        if input_type not in CASE_INPUT_TYPES:
            raise ValueError(f"Invalid input type: {input_type}")
        if len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
            raise ValueError(
                f"Content too large: {len(content.encode('utf-8'))} bytes "
                f"(max {MAX_CONTENT_BYTES})"
            )

    async def validate_context(self, owner_user_id: uuid.UUID, context: str) -> str:
        """Validate a case context and return its canonical form.

        Raises ValueError on an invalid context or when the owner is not an
        active member of the referenced organisation.
        """
        canonical = normalize_origin(context)
        company_id = origin_company_id(canonical)
        if company_id is not None:
            result = await self._session.execute(
                select(Membership.id).where(
                    Membership.user_id == owner_user_id,
                    Membership.company_id == company_id,
                    Membership.status == MembershipStatus.ACTIVE,
                )
            )
            if result.scalar_one_or_none() is None:
                raise ValueError(
                    "Organisation context requires an active membership of that organisation"
                )
        return canonical

    async def create_case(
        self,
        owner_user_id: uuid.UUID,
        input_type: str,
        content: str,
        *,
        context: str = "personal",
        summary: str | None = None,
    ) -> ResilienceCase:
        """DISCOVER: create a case, store the artifact ENCRYPTED, log the step.

        The raw content is NEVER stored plaintext — only AES-256-GCM ciphertext,
        a SHA-256 hash, and a truncated redacted preview. ``context`` is
        validated server-side: ``personal`` or ``org:<company_id>`` where the
        owner has an active membership of that company.
        """
        self.validate_input(input_type, content)
        context = await self.validate_context(owner_user_id, context)

        case = ResilienceCase(
            id=uuid.uuid4(),
            owner_user_id=owner_user_id,
            context=context,
            input_type=input_type,
            stage=CaseStage.DISCOVER,
            status=CaseStatus.ACTIVE,
            summary=summary or self._make_preview(content),
        )
        self._session.add(case)
        await self._session.flush()

        # Store the artifact encrypted (never plaintext).
        encrypted = encrypt_url(content)
        content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
        artifact = CaseArtifact(
            id=uuid.uuid4(),
            case_id=case.id,
            owner_user_id=owner_user_id,
            content_encrypted=encrypted.hex(),
            content_hash=content_hash,
            preview=self._make_preview(content),
            size_bytes=len(content.encode("utf-8")),
        )
        self._session.add(artifact)

        # Audit the discover step.
        await self._log_step(case.id, owner_user_id, CaseStage.DISCOVER, CaseActor.USER)
        await self._session.flush()
        return case

    @staticmethod
    def _make_preview(content: str, max_len: int = 200) -> str:
        """Truncated, single-line preview for display (never the full content)."""
        one_line = " ".join(content.split())
        return one_line[:max_len] + ("..." if len(one_line) > max_len else "")

    # ─── Stage transitions ──────────────────────────────────────────────

    async def advance_stage(
        self,
        case: ResilienceCase,
        target: CaseStage,
        *,
        actor: CaseActor = CaseActor.USER,
        note: str | None = None,
    ) -> ResilienceCase:
        """Advance a case to the target stage, enforcing the state machine.

        Raises StageTransitionError if the transition is invalid. Logs the
        transition in case_steps (audited).
        """
        if not self.is_valid_transition(case.stage, target):
            raise StageTransitionError(case.stage, target)

        case.stage = target
        if target == CaseStage.CLOSED:
            case.status = CaseStatus.CLOSED
            case.closed_at = datetime.now(UTC)

        await self._log_step(case.id, case.owner_user_id, target, actor, note=note)
        await self._session.flush()
        return case

    async def _log_step(
        self,
        case_id: uuid.UUID,
        owner_user_id: uuid.UUID,
        stage: CaseStage,
        actor: CaseActor,
        note: str | None = None,
    ) -> CaseStep:
        """Append one audit row to case_steps."""
        step = CaseStep(
            id=uuid.uuid4(),
            case_id=case_id,
            owner_user_id=owner_user_id,
            stage=stage,
            actor=actor,
            note=note,
            recorded_at=datetime.now(UTC),
        )
        self._session.add(step)
        return step

    # ─── Analyse step ───────────────────────────────────────────────────

    async def record_analysis(
        self,
        case: ResilienceCase,
        analyser_result: dict,
        analyzer_version: str,
    ) -> CaseAnalysis:
        """ANALYSE: persist the structured analyser result for a case."""
        analysis = CaseAnalysis(
            id=uuid.uuid4(),
            case_id=case.id,
            owner_user_id=case.owner_user_id,
            result_json=analyser_result,
            analyzer_version=analyzer_version,
        )
        self._session.add(analysis)
        await self._session.flush()
        return analysis

    # ─── Teach step ─────────────────────────────────────────────────────

    async def add_recommendation(
        self,
        case: ResilienceCase,
        kind: str,
        reason: str,
        *,
        reference_id: str | None = None,
        caused_by: str | None = None,
    ) -> CaseRecommendation:
        """TEACH: add an explainable recommendation (spec 4.5: stores reason)."""
        rec = CaseRecommendation(
            id=uuid.uuid4(),
            case_id=case.id,
            owner_user_id=case.owner_user_id,
            kind=kind,
            reference_id=reference_id,
            reason=reason,
            caused_by=caused_by,
        )
        self._session.add(rec)
        await self._session.flush()
        return rec

    # ─── Practise step ──────────────────────────────────────────────────

    async def link_practice(
        self,
        case: ResilienceCase,
        scenario_session_id: uuid.UUID,
        *,
        related_but_different: bool = True,
    ) -> CasePracticeSession:
        """PRACTISE: link a scenario session to the case."""
        link = CasePracticeSession(
            id=uuid.uuid4(),
            case_id=case.id,
            owner_user_id=case.owner_user_id,
            scenario_session_id=scenario_session_id,
            related_but_different=related_but_different,
        )
        self._session.add(link)
        await self._session.flush()
        return link

    # ─── Defend step ────────────────────────────────────────────────────

    async def record_defense(
        self,
        case: ResilienceCase,
        guidance_type: str,
        steps: list[str],
        *,
        incident_report_id: uuid.UUID | None = None,
    ) -> CaseDefense:
        """DEFEND: persist tailored defensive guidance.

        guidance_type: "prevention" (no harm done) or "incident_handoff"
        (user clicked/entered credentials/paid — hand off to Incident Companion).
        """
        defense = CaseDefense(
            id=uuid.uuid4(),
            case_id=case.id,
            owner_user_id=case.owner_user_id,
            guidance_type=guidance_type,
            steps_json=steps,
            incident_report_id=incident_report_id,
        )
        self._session.add(defense)
        await self._session.flush()
        return defense

    # ─── Improve step ───────────────────────────────────────────────────

    async def record_twin_update(
        self,
        case: ResilienceCase,
        evidence_ids: list[uuid.UUID],
        what_changed: dict | None = None,
    ) -> CaseTwinUpdate:
        """IMPROVE: link the twin_evidence rows written for this case.

        The evidence itself is written by EvidenceService (the single write
        path); this row only records the linkage + the 'what changed' view.
        """
        update = CaseTwinUpdate(
            id=uuid.uuid4(),
            case_id=case.id,
            owner_user_id=case.owner_user_id,
            evidence_ids=[str(eid) for eid in evidence_ids],
            what_changed_json=what_changed,
        )
        self._session.add(update)
        await self._session.flush()
        return update
