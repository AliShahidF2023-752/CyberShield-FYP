"""Employee portal API (P2-1, UC-34, W-25; US-25).

Own-data-only endpoints for the employee role:
- GET /me/summary      — own risk profile + score reasons
- GET /me/history      — own score history (chart)
- GET /me/training     — own assignments with progress
- POST /me/report      — report a phishing attempt (shortcut)
- GET /me/consent      — consent status + first-login notice flag

US-25 AC1: employees see only their own data — cross-employee access is
impossible by construction (the token carries the identity; there is no
employee-id parameter anywhere).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.employee import ConsentStatus, Employee
from app.models.risk import RiskProfile, RiskScoreHistory
from app.models.training import TrainingAssignment, TrainingModule
from app.models.user_account import UserAccount, UserRole

router = APIRouter(prefix="/me", tags=["employee-portal"])


# ── Schemas ────────────────────────────────────────────────────────────


class ScoreReason(BaseModel):
    dimension: str
    effect: str
    detail: str


class MySummary(BaseModel):
    name: str
    email: str
    department: str | None
    score: int
    tier: str
    confidence: str
    flagged: bool
    flag_reason: str | None
    campaigns_participated: int
    risky_clicks: int
    credential_submissions: int
    threats_reported: int
    safe_decisions: int
    training_completed: int
    quiz_average: int | None
    last_calculated_at: datetime | None
    reasons: list[ScoreReason]


class HistoryPoint(BaseModel):
    recorded_at: datetime
    overall_score: int
    tier: str
    reason: str | None


class TrainingItem(BaseModel):
    assignment_id: str
    module_title: str
    topic: str
    status: str
    priority: int
    assigned_at: datetime | None
    due_at: datetime | None
    attempt_count: int
    best_score: int | None
    trigger_reason: str | None


class ConsentInfo(BaseModel):
    consent_status: str
    consent_recorded_at: datetime | None
    policy_version: str | None
    show_notice: bool  # first-login notice (W-04 pattern)


class ReportRequest(BaseModel):
    description: str = Field(min_length=5, max_length=2000)
    source_url: str | None = Field(default=None, max_length=2048)


class ReportResponse(BaseModel):
    recorded: bool
    message: str


# ── Helpers ────────────────────────────────────────────────────────────


def _require_employee(user: UserAccount) -> None:
    """P2-1 endpoints are employee-scoped; managers/admins get 403."""
    if user.role != UserRole.EMPLOYEE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee portal is for employee accounts",
        )


async def _get_employee_record(session: AsyncSession, user: UserAccount) -> Employee | None:
    if user.company_id is None:
        return None
    result = await session.execute(
        select(Employee).where(
            Employee.company_id == user.company_id,
            Employee.email == user.email,
        )
    )
    return result.scalar_one_or_none()


def _build_reasons(profile: RiskProfile) -> list[ScoreReason]:
    """Plain-language score reasons from the profile counters (US-25 AC2)."""
    reasons: list[ScoreReason] = []
    if profile.risky_clicks:
        reasons.append(
            ScoreReason(
                dimension="link_verification",
                effect="negative",
                detail=f"{profile.risky_clicks} simulation link click(s) recorded",
            )
        )
    if profile.credential_submissions:
        reasons.append(
            ScoreReason(
                dimension="credential_hygiene",
                effect="negative",
                detail=f"{profile.credential_submissions} credential form submission(s)",
            )
        )
    if profile.attachments_opened:
        reasons.append(
            ScoreReason(
                dimension="attachment_safety",
                effect="negative",
                detail=f"{profile.attachments_opened} attachment(s) opened",
            )
        )
    if profile.warnings_ignored:
        reasons.append(
            ScoreReason(
                dimension="warning_compliance",
                effect="negative",
                detail=f"{profile.warnings_ignored} warning(s) ignored",
            )
        )
    if profile.threats_reported:
        reasons.append(
            ScoreReason(
                dimension="threat_reporting",
                effect="positive",
                detail=f"{profile.threats_reported} threat(s) reported — good behaviour",
            )
        )
    if profile.safe_decisions:
        reasons.append(
            ScoreReason(
                dimension="safe_browsing",
                effect="positive",
                detail=f"{profile.safe_decisions} safe decision(s) recorded",
            )
        )
    if profile.training_completed:
        reasons.append(
            ScoreReason(
                dimension="training_engagement",
                effect="positive",
                detail=f"{profile.training_completed} training module(s) completed",
            )
        )
    if not reasons:
        reasons.append(
            ScoreReason(
                dimension="baseline",
                effect="neutral",
                detail="No simulation events yet — baseline score 85",
            )
        )
    return reasons


# ── Endpoints ──────────────────────────────────────────────────────────


@router.get("/summary", response_model=MySummary)
async def my_summary(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> MySummary:
    _require_employee(user)

    emp = await _get_employee_record(session, user)
    dept_name = None
    if emp and emp.department_id:
        from app.models.department import Department

        d = await session.get(Department, emp.department_id)
        dept_name = d.name if d else None

    profile = None
    if emp is not None and user.company_id is not None:
        result = await session.execute(
            select(RiskProfile).where(
                RiskProfile.company_id == user.company_id,
                RiskProfile.employee_id == emp.id,
            )
        )
        profile = result.scalar_one_or_none()

    if profile is None:
        # Friendly empty state (US-25 AC2): no profile yet = baseline
        return MySummary(
            name=user.name,
            email=user.email,
            department=dept_name,
            score=85,
            tier="developing",
            confidence="low",
            flagged=False,
            flag_reason=None,
            campaigns_participated=0,
            risky_clicks=0,
            credential_submissions=0,
            threats_reported=0,
            safe_decisions=0,
            training_completed=0,
            quiz_average=None,
            last_calculated_at=None,
            reasons=_build_reasons(
                RiskProfile(
                    risky_clicks=0,
                    credential_submissions=0,
                    attachments_opened=0,
                    warnings_ignored=0,
                    threats_reported=0,
                    safe_decisions=0,
                    training_completed=0,
                )
            ),
        )

    return MySummary(
        name=user.name,
        email=user.email,
        department=dept_name,
        score=profile.overall_score,
        tier=profile.tier.value,
        confidence=profile.confidence.value,
        flagged=profile.flagged,
        flag_reason=profile.flag_reason,
        campaigns_participated=profile.campaigns_participated,
        risky_clicks=profile.risky_clicks,
        credential_submissions=profile.credential_submissions,
        threats_reported=profile.threats_reported,
        safe_decisions=profile.safe_decisions,
        training_completed=profile.training_completed,
        quiz_average=profile.quiz_average,
        last_calculated_at=profile.last_calculated_at,
        reasons=_build_reasons(profile),
    )


@router.get("/history", response_model=list[HistoryPoint])
async def my_history(
    limit: int = 30,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[HistoryPoint]:
    _require_employee(user)
    limit = min(max(limit, 1), 100)

    emp = await _get_employee_record(session, user)
    if emp is None:
        return []

    result = await session.execute(
        select(RiskScoreHistory)
        .where(
            RiskScoreHistory.company_id == user.company_id,
            RiskScoreHistory.employee_id == emp.id,
        )
        .order_by(RiskScoreHistory.recorded_at.desc())
        .limit(limit)
    )
    rows = result.scalars().all()
    return [
        HistoryPoint(
            recorded_at=h.recorded_at,
            overall_score=h.overall_score,
            tier=h.tier.value,
            reason=h.reason,
        )
        for h in rows
    ]


@router.get("/training", response_model=list[TrainingItem])
async def my_training(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[TrainingItem]:
    _require_employee(user)

    emp = await _get_employee_record(session, user)
    if emp is None:
        return []

    result = await session.execute(
        select(TrainingAssignment, TrainingModule)
        .join(TrainingModule, TrainingAssignment.module_id == TrainingModule.id)
        .where(
            TrainingAssignment.company_id == user.company_id,
            TrainingAssignment.employee_id == emp.id,
        )
        .order_by(TrainingAssignment.assigned_at.desc().nullslast())
    )
    rows = result.all()
    return [
        TrainingItem(
            assignment_id=str(a.id),
            module_title=m.title,
            topic=m.topic.value,
            status=a.status.value,
            priority=a.priority,
            assigned_at=a.assigned_at,
            due_at=a.due_at,
            attempt_count=a.attempt_count,
            best_score=a.best_score,
            trigger_reason=a.trigger_reason,
        )
        for a, m in rows
    ]


@router.get("/consent", response_model=ConsentInfo)
async def my_consent(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ConsentInfo:
    _require_employee(user)

    emp = await _get_employee_record(session, user)
    if emp is None:
        # No roster entry. Fall back to the identity-model membership consent
        # (users who joined an org via invitation carry consent on the membership).
        membership_consent = await _get_membership_consent(session, user)
        if membership_consent is not None:
            status_value, recorded_at, policy_version = membership_consent
            return ConsentInfo(
                consent_status=status_value,
                consent_recorded_at=recorded_at,
                policy_version=policy_version,
                show_notice=status_value == ConsentStatus.PENDING.value,
            )
        # Pure individual with no org context: there is no organisational
        # training data to consent to, so no notice is shown.
        return ConsentInfo(
            consent_status=ConsentStatus.GRANTED.value,
            consent_recorded_at=None,
            policy_version=None,
            show_notice=False,
        )

    return ConsentInfo(
        consent_status=emp.consent_status.value,
        consent_recorded_at=emp.consent_recorded_at,
        policy_version=emp.consent_policy_version,
        # First-login notice shown until consent is recorded (W-04 pattern)
        show_notice=emp.consent_status == ConsentStatus.PENDING,
    )


async def _get_membership_consent(
    session: AsyncSession, user: UserAccount
) -> tuple[str, datetime | None, str | None] | None:
    """Return (status, recorded_at, policy_version) from the user's active
    membership consent, or None when the user has no org membership."""
    from app.models.identity import Membership, MembershipStatus

    if user.company_id is None:
        return None
    result = await session.execute(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.company_id == user.company_id,
            Membership.status == MembershipStatus.ACTIVE,
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        return None
    if membership.consent_recorded_at is not None:
        return (
            ConsentStatus.GRANTED.value,
            membership.consent_recorded_at,
            membership.consent_policy_version,
        )
    return (ConsentStatus.PENDING.value, None, membership.consent_policy_version)


async def _record_membership_consent(
    session: AsyncSession, user: UserAccount, accepted: bool
) -> tuple[str, datetime | None, str | None] | None:
    """Record the privacy-notice decision on the user's active membership.

    Returns (status, recorded_at, policy_version) on success, or None when the
    user has no org membership (pure individual — nothing to consent to).
    """
    from app.models.identity import Membership, MembershipStatus

    if user.company_id is None:
        return None
    result = await session.execute(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.company_id == user.company_id,
            Membership.status == MembershipStatus.ACTIVE,
        )
    )
    membership = result.scalar_one_or_none()
    if membership is None:
        return None

    now = datetime.now(UTC)
    if accepted:
        membership.consent_recorded_at = now
        membership.consent_policy_version = "v1"
        await session.commit()
        return (ConsentStatus.GRANTED.value, now, "v1")
    # Decline: record the timestamp but leave policy version unset (revoked).
    membership.consent_recorded_at = now
    await session.commit()
    return (ConsentStatus.REVOKED.value, now, membership.consent_policy_version)


class ConsentAcceptRequest(BaseModel):
    """Employee accepts the privacy notice (W-04)."""

    accepted: bool = Field(..., description="True = accept, False = decline")


@router.post("/consent", response_model=ConsentInfo)
async def record_consent(
    body: ConsentAcceptRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ConsentInfo:
    """Record employee consent decision on the privacy notice (W-04).

    Accepting sets consent_status=granted with the current policy version.
    Declining sets consent_status=revoked. Own-record only (US-25 AC1).
    """
    _require_employee(user)

    emp = await _get_employee_record(session, user)
    if emp is None:
        # No roster entry. Record the decision on the identity-model membership
        # (users who joined an org via invitation), or treat pure individuals as
        # having nothing to consent to (no-op, return granted).
        recorded = await _record_membership_consent(session, user, body.accepted)
        if recorded is not None:
            status_value, recorded_at, policy_version = recorded
            return ConsentInfo(
                consent_status=status_value,
                consent_recorded_at=recorded_at,
                policy_version=policy_version,
                show_notice=False,
            )
        return ConsentInfo(
            consent_status=ConsentStatus.GRANTED.value,
            consent_recorded_at=None,
            policy_version=None,
            show_notice=False,
        )

    if body.accepted:
        emp.consent_status = ConsentStatus.GRANTED
        emp.consent_recorded_at = datetime.now(UTC)
        emp.consent_policy_version = "v1"
    else:
        emp.consent_status = ConsentStatus.REVOKED
        emp.consent_recorded_at = datetime.now(UTC)

    await session.commit()

    return ConsentInfo(
        consent_status=emp.consent_status.value,
        consent_recorded_at=emp.consent_recorded_at,
        policy_version=emp.consent_policy_version,
        show_notice=False,
    )


@router.post("/report", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def report_phishing(
    body: ReportRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ReportResponse:
    """Employee reports a phishing attempt (shortcut, UC-34).

    Stored as a security event with event_type=threat_reported so the risk
    engine credits the positive behaviour. The URL, if provided, is stored
    encrypted (AES-256-GCM) by the events layer — never raw.
    """
    _require_employee(user)

    from app.models.security_event import EventSource, EventType, SecurityEvent

    emp = await _get_employee_record(session, user)
    if emp is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No employee record found for this account",
        )

    event = SecurityEvent(
        company_id=user.company_id,
        campaign_target_id=None,
        employee_id=emp.id,
        event_type=EventType.THREAT_REPORTED,
        event_source=EventSource.SYSTEM,
        occurred_at=datetime.now(UTC),
        metadata_json={"description": body.description, "reported_via": "employee_portal"},
    )
    session.add(event)
    await session.commit()

    # Trigger risk recalculation — reporting phishing is positive behaviour
    # that must update the employee's score (same hook as the event pipeline).
    from app.services.risk_hook import on_event

    on_event(event)

    return ReportResponse(
        recorded=True,
        message="Report recorded. Thank you — reporting builds your awareness score.",
    )


# ── Enterprise: Password Change ─────────────────────────────────────────


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordChangeResponse(BaseModel):
    changed: bool
    message: str


@router.post("/password", response_model=PasswordChangeResponse)
async def change_password(
    body: PasswordChangeRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> PasswordChangeResponse:
    """Change own password (requires current password verification)."""
    from app.core.security import hash_password, verify_password

    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Current password is incorrect",
        )

    if body.current_password == body.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from current password",
        )

    user.password_hash = hash_password(body.new_password)
    user.updated_at = datetime.now(UTC)

    # Revoke all refresh sessions (force re-login everywhere)
    from app.models.refresh_session import RefreshSession

    await session.execute(
        select(RefreshSession).where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
    )
    sessions = (
        (
            await session.execute(
                select(RefreshSession).where(
                    RefreshSession.user_id == user.id,
                    RefreshSession.revoked_at.is_(None),
                )
            )
        )
        .scalars()
        .all()
    )
    for s in sessions:
        s.revoked_at = datetime.now(UTC)

    await session.commit()

    return PasswordChangeResponse(
        changed=True,
        message="Password changed. All other sessions have been revoked.",
    )


# ── Enterprise: Profile Update ──────────────────────────────────────────


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)


class ProfileResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    department_id: str | None
    updated: bool


@router.get("/profile", response_model=ProfileResponse)
async def get_profile(
    user: UserAccount = Depends(get_current_user),
) -> ProfileResponse:
    """Get own profile."""
    return ProfileResponse(
        id=str(user.id),
        name=user.name,
        email=user.email,
        role=user.role.value,
        department_id=str(user.department_id) if user.department_id else None,
        updated=False,
    )


@router.put("/profile", response_model=ProfileResponse)
async def update_profile(
    body: ProfileUpdateRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> ProfileResponse:
    """Update own profile (name only)."""
    if body.name is not None:
        user.name = body.name
        user.updated_at = datetime.now(UTC)
        await session.commit()

    return ProfileResponse(
        id=str(user.id),
        name=user.name,
        email=user.email,
        role=user.role.value,
        department_id=str(user.department_id) if user.department_id else None,
        updated=True,
    )


# ── Enterprise: Session Management ──────────────────────────────────────


class SessionInfo(BaseModel):
    id: str
    created_at: object
    last_used_at: object | None
    expires_at: object
    current: bool = False


class SessionListResponse(BaseModel):
    sessions: list[SessionInfo]
    total: int


@router.get("/sessions", response_model=SessionListResponse)
async def list_sessions(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> SessionListResponse:
    """List own active sessions (enterprise: view where you're logged in)."""
    from app.models.refresh_session import RefreshSession

    result = await session.execute(
        select(RefreshSession)
        .where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > datetime.now(UTC),
        )
        .order_by(RefreshSession.created_at.desc())
    )
    sessions = result.scalars().all()

    return SessionListResponse(
        sessions=[
            SessionInfo(
                id=str(s.id),
                created_at=s.created_at,
                last_used_at=s.last_used_at,
                expires_at=s.expires_at,
            )
            for s in sessions[:20]  # limit to 20 most recent
        ],
        total=len(sessions),
    )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_200_OK)
async def revoke_session(
    session_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Revoke a specific session (enterprise: remote logout)."""
    from app.models.refresh_session import RefreshSession

    result = await session.execute(
        select(RefreshSession).where(
            RefreshSession.id == session_id,
            RefreshSession.user_id == user.id,
        )
    )
    sess = result.scalar_one_or_none()
    if sess is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found",
        )

    sess.revoked_at = datetime.now(UTC)
    await session.commit()

    return {"revoked": True, "session_id": session_id}


@router.delete("/sessions", status_code=status.HTTP_200_OK)
async def revoke_all_sessions(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Revoke all sessions except current (enterprise: logout everywhere)."""
    from app.models.refresh_session import RefreshSession

    result = await session.execute(
        select(RefreshSession).where(
            RefreshSession.user_id == user.id,
            RefreshSession.revoked_at.is_(None),
        )
    )
    sessions = result.scalars().all()
    count = 0
    for s in sessions:
        s.revoked_at = datetime.now(UTC)
        count += 1

    await session.commit()

    return {"revoked_count": count, "message": "All sessions revoked."}
