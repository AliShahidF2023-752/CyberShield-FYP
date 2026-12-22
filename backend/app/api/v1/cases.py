"""Threat-to-Resilience Engine API (direction update N7 — Part 6.1).

The signature innovation: a user brings a suspicious digital experience and
CyberShield walks it through six stages — Discover, Analyse, Teach, Practise,
Defend, Improve — updating the Personal Cybersecurity Twin at the end.

PERSONAL scope: a user sees their OWN cases only (owner_user_id from the JWT).
Cross-user access is structurally impossible. The raw submitted content is
stored ENCRYPTED (AES-256-GCM), never plaintext.

Endpoints:
- POST /cases                     — DISCOVER: submit a suspicious experience
- GET  /cases                     — list the user's cases
- GET  /cases/{id}                — full journey view (case + steps + analysis)
- POST /cases/{id}/analyse        — ANALYSE: run determinstic analysers on content
- POST /cases/{id}/stage          — advance to the next stage (server-enforced)
- POST /cases/{id}/recommendation — TEACH: add an explainable recommendation
- POST /cases/{id}/defence        — DEFEND: record defensive guidance
- POST /cases/{id}/improve        — IMPROVE: write twin evidence + close
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.resilience import (
    CaseActor,
    CaseAnalysis,
    CaseArtifact,
    CaseRecommendation,
    CaseStage,
    CaseStep,
    ResilienceCase,
)
from app.models.twin import EvidenceKind, EvidenceSource
from app.models.user_account import UserAccount
from app.schemas.analyser import (
    AnalyserResult,
    ConfidenceLevel,
    Indicator,
    IndicatorBasis,
    VerdictClass,
)
from app.schemas.case import (
    AnalysisResponse,
    CaseCreateRequest,
    CaseResponse,
    DefenceRequest,
    JourneyResponse,
    RecommendationResponse,
    StageAdvanceRequest,
    StepResponse,
)
from app.services import twin as twin_service
from app.services.analyser.email import EmailAnalyzer
from app.services.analyser.sms import SmsAnalyzer
from app.services.case_service import CaseService, StageTransitionError
from app.services.evidence import EvidenceService
from app.urlscan.analyzer import ScanResult, UrlAnalyzer

router = APIRouter(prefix="/cases", tags=["cases"])

# Part 1.4 mandatory disclaimer on every score/result screen.
DISCLAIMER = (
    "Illustrative readiness index based on your training and practice. "
    "It is not a verified security rating."
)


def _case_out(case: ResilienceCase) -> CaseResponse:
    return CaseResponse(
        id=case.id,
        owner_user_id=case.owner_user_id,
        context=case.context,
        input_type=case.input_type,
        stage=case.stage.value,
        status=case.status.value,
        summary=case.summary,
        created_at=case.created_at,
        closed_at=case.closed_at,
    )


async def _get_own_case(
    session: AsyncSession, case_id: uuid.UUID, user: UserAccount
) -> ResilienceCase:
    """Load a case ONLY if it belongs to the current user (404 otherwise)."""
    result = await session.execute(
        select(ResilienceCase).where(
            ResilienceCase.id == case_id,
            ResilienceCase.owner_user_id == user.id,
        )
    )
    case = result.scalar_one_or_none()
    if case is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
    return case


@router.post("", response_model=CaseResponse, status_code=status.HTTP_201_CREATED)
async def create_case(
    body: CaseCreateRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> CaseResponse:
    """DISCOVER: submit a suspicious experience. Content stored encrypted."""
    service = CaseService(session)
    try:
        case = await service.create_case(
            owner_user_id=user.id,
            input_type=body.input_type,
            content=body.content,
            context=body.context,
            summary=body.summary,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    await session.commit()
    return _case_out(case)


@router.get("", response_model=list[CaseResponse])
async def list_cases(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[CaseResponse]:
    """List the user's own cases (newest first)."""
    result = await session.execute(
        select(ResilienceCase)
        .where(ResilienceCase.owner_user_id == user.id)
        .order_by(ResilienceCase.created_at.desc())
    )
    return [_case_out(c) for c in result.scalars().all()]


@router.get("/{case_id}", response_model=JourneyResponse)
async def get_journey(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> JourneyResponse:
    """Full journey view: case + audited steps + analysis + recommendations."""
    case = await _get_own_case(session, case_id, user)

    steps_result = await session.execute(
        select(CaseStep).where(CaseStep.case_id == case_id).order_by(CaseStep.recorded_at.asc())
    )
    steps = [
        StepResponse(
            id=s.id,
            stage=s.stage.value,
            actor=s.actor.value,
            note=s.note,
            recorded_at=s.recorded_at,
        )
        for s in steps_result.scalars().all()
    ]

    analysis_result = await session.execute(
        select(CaseAnalysis).where(CaseAnalysis.case_id == case_id)
    )
    analysis_row = analysis_result.scalar_one_or_none()
    analysis = None
    if analysis_row is not None:
        analysis = AnalysisResponse(
            id=analysis_row.id,
            case_id=analysis_row.case_id,
            result=analysis_row.result_json,
            analyzer_version=analysis_row.analyzer_version,
        )

    recs_result = await session.execute(
        select(CaseRecommendation).where(CaseRecommendation.case_id == case_id)
    )
    recommendations = [
        RecommendationResponse(
            id=r.id,
            kind=r.kind,
            reference_id=r.reference_id,
            reason=r.reason,
            caused_by=r.caused_by,
        )
        for r in recs_result.scalars().all()
    ]

    return JourneyResponse(
        case=_case_out(case),
        steps=steps,
        analysis=analysis,
        recommendations=recommendations,
    )


@router.post("/{case_id}/analyse", response_model=AnalysisResponse)
async def analyse_case(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> AnalysisResponse:
    """ANALYSE: run the deterministic analysers on the stored content.

    Picks the analyser by input_type (email/sms/url). The result is the shared
    AnalyserResult schema — deterministic, no LLM. Advances the case to ANALYSE.
    """
    case = await _get_own_case(session, case_id, user)
    if case.stage != CaseStage.DISCOVER:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Case is at stage {case.stage.value}, not DISCOVER",
        )

    # Decrypt the artifact content for analysis (in memory only).
    from app.core.crypto import decrypt_url

    artifact_result = await session.execute(
        select(CaseArtifact).where(CaseArtifact.case_id == case_id)
    )
    artifact = artifact_result.scalar_one_or_none()
    if artifact is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No artifact")
    content = decrypt_url(bytes.fromhex(artifact.content_encrypted))

    # Run the appropriate deterministic analyser.
    if case.input_type == "email":
        result = EmailAnalyzer().analyse(content)
    elif case.input_type in ("sms", "message"):
        result = SmsAnalyzer().analyse(content)
    elif case.input_type == "url":
        # URL analyser is async.
        scan = await UrlAnalyzer(safe_fetch_enabled=False).scan(content)
        result = _url_scan_to_analyser_result(scan)
    elif case.input_type == "qr_text":
        stripped = content.strip()
        if stripped.startswith(("http://", "https://")) or (
            "." in stripped and " " not in stripped
        ):
            scan = await UrlAnalyzer(safe_fetch_enabled=False).scan(stripped)
            result = _url_scan_to_analyser_result(scan)
        else:
            result = SmsAnalyzer().analyse(content)
    elif case.input_type == "incident_description":
        base = SmsAnalyzer().analyse(content)
        limitations = list(base.limitations)
        limitations.append(
            "Analysed from free-text incident description; technical headers are unavailable."
        )
        verify_safely = list(base.verify_safely) or [
            "Verify unexpected account or payment requests via the organisation's official channel"
        ]
        recommended_actions = list(base.recommended_actions) or [
            "If you clicked a link, entered credentials, or paid, open the Incident Companion"
        ]
        result = AnalyserResult(
            verdict=base.verdict,
            confidence=base.confidence,
            indicators=base.indicators,
            missing_evidence=base.missing_evidence,
            verify_safely=verify_safely,
            recommended_actions=recommended_actions,
            limitations=limitations,
            analyzer_version=base.analyzer_version,
        )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported input_type '{case.input_type}'",
        )

    # Persist the structured result.
    service = CaseService(session)
    analysis = await service.record_analysis(
        case, result.model_dump(mode="json"), result.analyzer_version
    )
    # Populate an explainable Teach recommendation tied to the detected dimensions.
    await _attach_teach_recommendation(session, service, case, result.model_dump(mode="json"))
    # Advance DISCOVER -> ANALYSE.
    await service.advance_stage(case, CaseStage.ANALYSE, actor=CaseActor.SYSTEM)
    await session.commit()

    return AnalysisResponse(
        id=analysis.id,
        case_id=analysis.case_id,
        result=result.model_dump(mode="json"),
        analyzer_version=result.analyzer_version,
    )


def _url_scan_to_analyser_result(scan: ScanResult) -> AnalyserResult:
    """Convert a UrlAnalyzer ScanResult into the shared AnalyserResult."""
    verdict_map = {
        "Safe": VerdictClass.NO_STRONG_INDICATORS,
        "Low Risk": VerdictClass.NO_STRONG_INDICATORS,
        "Suspicious": VerdictClass.SUSPICIOUS,
        "High Risk": VerdictClass.LIKELY_MALICIOUS,
        "Malicious": VerdictClass.LIKELY_MALICIOUS,
        "Unknown": VerdictClass.INSUFFICIENT_EVIDENCE,
    }
    verdict = verdict_map.get(scan.verdict.verdict, VerdictClass.INSUFFICIENT_EVIDENCE)
    conf_map = {
        "Low": ConfidenceLevel.LOW,
        "Medium": ConfidenceLevel.MEDIUM,
        "High": ConfidenceLevel.HIGH,
    }
    confidence = conf_map.get(scan.verdict.confidence, ConfidenceLevel.LOW)
    indicators = [
        Indicator(
            id=f"url_finding_{i}",
            description=f.feature,
            snippet=f.detail,
            weight=f.weight,
            basis=IndicatorBasis.VERIFIED,
        )
        for i, f in enumerate(scan.verdict.findings)
    ]
    return AnalyserResult(
        verdict=verdict,
        confidence=confidence,
        indicators=indicators,
        missing_evidence=[],
        verify_safely=["Check the website address manually before entering any information"],
        recommended_actions=(
            ["Do not enter credentials on an unverified site"]
            if verdict in (VerdictClass.LIKELY_MALICIOUS, VerdictClass.SUSPICIOUS)
            else []
        ),
        limitations=["Safe-fetch disabled; link destination not opened"],
        analyzer_version=scan.verdict.scanner_version,
        extra={"normalized_url": scan.normalized_url},
    )


@router.post("/{case_id}/stage", response_model=CaseResponse)
async def advance_stage(
    case_id: uuid.UUID,
    body: StageAdvanceRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> CaseResponse:
    """Advance to the next stage. The server enforces the order."""
    case = await _get_own_case(session, case_id, user)
    try:
        target = CaseStage(body.target_stage)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid stage: {body.target_stage}",
        ) from e

    service = CaseService(session)
    try:
        case = await service.advance_stage(case, target, note=body.note)
    except StageTransitionError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    await session.commit()
    return _case_out(case)


@router.post(
    "/{case_id}/recommendation",
    response_model=RecommendationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_recommendation(
    case_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> RecommendationResponse:
    """TEACH: add an explainable recommendation (stores the reason)."""
    case = await _get_own_case(session, case_id, user)
    service = CaseService(session)
    rec = await service.add_recommendation(
        case,
        kind=body.get("kind", "lesson"),
        reason=body.get("reason", ""),
        reference_id=body.get("reference_id"),
        caused_by=body.get("caused_by"),
    )
    await session.commit()
    return RecommendationResponse(
        id=rec.id,
        kind=rec.kind,
        reference_id=rec.reference_id,
        reason=rec.reason,
        caused_by=rec.caused_by,
    )


@router.post("/{case_id}/defence", response_model=dict)
async def record_defence(
    case_id: uuid.UUID,
    body: DefenceRequest,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """DEFEND: record tailored defensive guidance."""
    case = await _get_own_case(session, case_id, user)
    service = CaseService(session)
    defense = await service.record_defense(case, guidance_type=body.guidance_type, steps=body.steps)
    await session.commit()
    return {"id": str(defense.id), "guidance_type": defense.guidance_type}


@router.post("/{case_id}/improve", response_model=dict)
async def improve_case(
    case_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """IMPROVE: write twin evidence for the case, snapshot, and close.

    Evidence is written through EvidenceService (the single write path). The
    case outcome updates the targeted dimensions. Then the case closes and a
    'what changed' before/after is recorded.
    """
    case = await _get_own_case(session, case_id, user)

    # Determine targeted dimensions from the analysis indicators (if any).
    analysis_result = await session.execute(
        select(CaseAnalysis).where(CaseAnalysis.case_id == case_id)
    )
    analysis_row = analysis_result.scalar_one_or_none()

    # Map verdict/indicators to twin dimensions (deterministic mapping).
    targeted_dims = _map_case_to_dimensions(analysis_row.result_json if analysis_row else {})

    from app.models.twin import normalize_origin

    # Evidence + snapshots stay in the case's own origin (personal vs org:<id>).
    origin = normalize_origin(case.context)
    # "Before" must be measured BEFORE the new evidence is written — the
    # previous order computed it after the write, so before == after always.
    before_profile = await twin_service.compute_twin(session, user.id, origin=origin)

    evidence_service = EvidenceService(session)
    evidence_ids: list[uuid.UUID] = []
    for dim in targeted_dims:
        ev = await evidence_service.record(
            owner_user_id=user.id,
            dimension=dim,
            source_type=EvidenceSource.RESILIENCE_CASE,
            value=70,  # completing a journey = demonstrated improvement
            weight=1.0,
            origin=origin,
            source_id=case.id,
            explanation="Completed a Threat-to-Resilience journey",
            kind=EvidenceKind.BEHAVIOUR,
        )
        evidence_ids.append(ev.id)

    # Record the twin update linkage + take a new snapshot.
    service = CaseService(session)
    twin_update = await service.record_twin_update(
        case,
        evidence_ids,
        what_changed={"targeted_dimensions": targeted_dims},
    )

    # Recompute + snapshot AFTER the evidence write (same origin).
    after_profile = await twin_service.compute_twin(session, user.id, origin=origin)
    from app.services.twin import record_snapshot

    await record_snapshot(
        session, user.id, after_profile, reason="resilience_case_completed", origin=origin
    )

    # Advance through any remaining intermediate stages to IMPROVE, then CLOSED.
    # The journey is resumable (Part 6.1): a user may reach the Improve decision
    # point without having manually stepped through Teach/Practise/Defend, so we
    # walk the state machine forward in order (each transition audited). The loop
    # stops AT improve; then we close.
    while case.stage != CaseStage.IMPROVE:
        nxt = CaseService.next_stage(case.stage)
        if nxt is None:
            break
        await service.advance_stage(case, nxt, actor=CaseActor.SYSTEM, note="auto-advanced")
    await service.advance_stage(case, CaseStage.CLOSED, actor=CaseActor.SYSTEM)
    await session.commit()

    return {
        "case_id": str(case.id),
        "stage": case.stage.value,
        "status": case.status.value,
        "evidence_ids": [str(e) for e in evidence_ids],
        "twin_update_id": str(twin_update.id),
        "overall_index_before": before_profile["overall_index"],
        "overall_index_after": after_profile["overall_index"],
        "disclaimer": DISCLAIMER,
    }


def _map_case_to_dimensions(analysis_result: dict) -> list[str]:
    """Deterministically map an analyser result to twin dimensions.

    Uses the verdict + indicator descriptions. Returns a small set of the most
    relevant dimensions (max 3) so the Improve step updates a focused set.
    """
    verdict = analysis_result.get("verdict", "")
    indicators = analysis_result.get("indicators", [])
    blob = " ".join([verdict] + [ind.get("description", "").lower() for ind in indicators])

    dims: list[str] = []
    if any(k in blob for k in ("phish", "link", "email", "url", "domain")):
        dims.append("phishing_recognition")
    if any(k in blob for k in ("urgency", "authority", "pressure", "impersonat")):
        dims.append("social_engineering_awareness")
    if any(k in blob for k in ("password", "credential", "otp", "code")):
        dims.append("password_security")
    if any(k in blob for k in ("bank", "payment", "money", "invoice", "financial")):
        dims.append("financial_fraud_awareness")
    if not dims:
        dims.append("phishing_recognition")  # default: a journey always teaches something
    return dims[:3]


async def _attach_teach_recommendation(
    session: AsyncSession,
    service: CaseService,
    case: ResilienceCase,
    analysis_dict: dict,
) -> None:
    """Attach an explainable Teach recommendation linking to a matching course."""
    from app.models.learning import ContentStatus, Course

    dims = _map_case_to_dimensions(analysis_dict)
    primary_dim = dims[0]
    course_res = await session.execute(
        select(Course).where(
            Course.active.is_(True),
            Course.status == ContentStatus.PUBLISHED,
        )
    )
    matched_slug: str | None = None
    matched_title: str | None = None
    for course in course_res.scalars():
        if primary_dim in (course.twin_dimensions_json or []):
            matched_slug = course.slug
            matched_title = course.title
            break

    dim_label = primary_dim.replace("_", " ")
    reason = (
        f"Recommended course '{matched_title}' to strengthen {dim_label} "
        f"based on the {case.input_type.replace('_', ' ')} analysis."
        if matched_title
        else f"Strengthen {dim_label} based on the {case.input_type.replace('_', ' ')} analysis."
    )
    await service.add_recommendation(
        case,
        kind="lesson",
        reason=reason,
        reference_id=matched_slug,
        caused_by=primary_dim,
    )
