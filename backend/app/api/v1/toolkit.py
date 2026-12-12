"""Personal Defense Toolkit API (direction update N9 — Part 6.5).

Endpoints for the 10 toolkit tools. Everything is PERSONAL-scoped (owner_user_id,
company_id NULL) — invisible to organisations unless the user explicitly shares a
specific item (N-1). Tool runs store only non-sensitive metadata. The password
tool is browser-only: the server never receives the password.

Endpoints:
- GET  /toolkit/tools                     — the registry (10 tools)
- POST /toolkit/email                     — email phishing analyser (N6)
- POST /toolkit/url                       — suspicious URL analyser
- POST /toolkit/domain                    — domain intelligence (SSRF-guarded)
- POST /toolkit/password/used             — record browser-only password tool use
- GET  /toolkit/checklists/{tool_id}      — checklist items + progress
- POST /toolkit/checklists/{tool_id}/item — set a checklist item (writes evidence)
- GET  /toolkit/mfa-guide                 — MFA comparison guide
- GET  /toolkit/privacy-questionnaire     — privacy questionnaire
- POST /toolkit/privacy/submit            — score + write privacy evidence
- GET  /toolkit/breach-tree               — data-breach decision tree
- GET  /toolkit/checkup                   — Digital Safety Checkup (consolidated)
- GET  /toolkit/runs                      — the user's toolkit runs
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.services.toolkit_service import ToolkitError, ToolkitService

router = APIRouter(prefix="/toolkit", tags=["toolkit"])


async def _service(session: AsyncSession) -> ToolkitService:
    return ToolkitService(session)


@router.get("/tools")
async def list_tools(
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
) -> dict:
    """The toolkit registry (10 tools with metadata)."""
    return {"tools": ToolkitService.list_tools()}


@router.post("/email")
async def analyse_email(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Email Phishing Analyser — reuses the N6 deterministic email analyser."""
    from app.services.analyser.email import EmailAnalyzer

    content = body.get("email_content", "")
    if not content.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Email content required"
        )

    result = EmailAnalyzer().analyse(content)
    service = ToolkitService(session)
    run = await service.record_run(
        user.id,
        "email_phishing_analyser",
        outcome_summary=f"verdict={result.verdict.value} confidence={result.confidence.value}",
        dimensions=["phishing_recognition", "email_security"],
    )
    await session.commit()
    return {"result": result.model_dump(mode="json"), "run_id": str(run.id)}


@router.post("/url")
async def analyse_url(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Suspicious URL Analyser — reuses the existing URL scanner."""
    from app.urlscan.analyzer import UrlAnalyzer

    url = body.get("url", "")
    if not url.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="URL required")

    analyzer = UrlAnalyzer(safe_fetch_enabled=False)
    scan = await analyzer.scan(url)
    result_dict = {
        "normalized_url": scan.normalized_url,
        "verdict": scan.verdict.verdict,
        "score": scan.verdict.score,
        "confidence": scan.verdict.confidence,
        "findings": [
            {"feature": f.feature, "weight": f.weight, "detail": f.detail}
            for f in scan.verdict.findings
        ],
        "recommendations": scan.verdict.recommendations,
        "scanner_version": scan.verdict.scanner_version,
    }
    service = ToolkitService(session)
    run = await service.record_run(
        user.id,
        "suspicious_url_analyser",
        outcome_summary=f"verdict={scan.verdict.verdict}",
        dimensions=["browser_web_safety", "phishing_recognition"],
    )
    await session.commit()
    return {"result": result_dict, "run_id": str(run.id)}


@router.post("/domain")
async def domain_intelligence(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Domain Intelligence Checker — SSRF-guarded DNS/TLS intelligence."""
    domain = body.get("domain", "")
    service = ToolkitService(session)
    try:
        report = await service.domain_intelligence(domain)
    except ToolkitError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    run = await service.record_run(
        user.id,
        "domain_intelligence",
        outcome_summary=f"domain={domain}",
        dimensions=["browser_web_safety", "phishing_recognition"],
    )
    await session.commit()
    return {"report": report, "run_id": str(run.id)}


@router.post("/password/used")
async def password_tool_used(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Record that the browser-only password strength tool was used.

    The password is NEVER sent to the server. This endpoint records only that
    the tool ran and writes a small tool_use evidence row for password_security.
    """
    service = ToolkitService(session)
    run = await service.record_password_tool_use(user.id)
    await session.commit()
    return {
        "run_id": str(run.id),
        "message": (
            "Password strength was checked in your browser. The password was never "
            "sent to the server."
        ),
    }


@router.get("/checklists/{tool_id}")
async def get_checklist(
    tool_id: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Checklist items + this user's progress."""
    service = ToolkitService(session)
    try:
        items = service.get_checklist_items(tool_id)
    except ToolkitError as e:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(e)
        ) from e
    progress = await service.get_checklist_progress(user.id, tool_id)
    done = sum(1 for i in items if progress.get(i["id"]))
    return {
        "tool_id": tool_id,
        "items": items,
        "progress": progress,
        "done": done,
        "total": len(items),
    }


@router.post("/checklists/{tool_id}/item")
async def set_checklist_item(
    tool_id: str,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Mark a checklist item complete/incomplete (writes tool_use evidence)."""
    service = ToolkitService(session)
    item_id = body.get("item_id", "")
    completed = bool(body.get("completed", True))
    try:
        row = await service.set_checklist_item(
            user.id, tool_id, item_id, completed, body.get("note")
        )
    except ToolkitError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)
        ) from e
    await session.commit()
    return {"item_id": row.item_id, "completed": row.completed}


@router.get("/mfa-guide")
async def mfa_guide(
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
) -> dict:
    """MFA Security Guide — SMS vs authenticator vs passkeys vs hardware keys."""
    return {"guide": ToolkitService.get_mfa_guide()}


@router.get("/privacy-questionnaire")
async def privacy_questionnaire(
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
) -> dict:
    """The privacy assessment questionnaire."""
    return {"questionnaire": ToolkitService.get_privacy_questionnaire()}


@router.post("/privacy/submit")
async def submit_privacy(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Score the privacy questionnaire + write privacy_social_media evidence."""
    answers = body.get("answers", {})
    service = ToolkitService(session)
    result = await service.score_privacy_assessment(user.id, answers)
    await session.commit()
    return result


@router.get("/breach-tree")
async def breach_tree(
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
) -> dict:
    """Data Breach Response decision tree (breach-service check disabled by default)."""
    return {
        "tree": ToolkitService.get_data_breach_tree(),
        "note": "The optional breach-service range check is disabled by default (privacy, N-5).",
    }


@router.get("/checkup")
async def digital_safety_checkup(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Digital Safety Checkup — consolidated Twin + checklists + toolkit runs."""
    service = ToolkitService(session)
    report = await service.digital_safety_checkup(user.id)
    await session.commit()
    return report


@router.get("/runs")
async def list_runs(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict]:
    """The user's toolkit runs (non-sensitive metadata)."""
    service = ToolkitService(session)
    runs = await service.list_runs(user.id)
    return [
        {
            "id": str(r.id),
            "tool_id": r.tool_id,
            "status": r.status.value,
            "outcome_summary": r.outcome_summary,
            "created_at": r.created_at.isoformat(),
        }
        for r in runs
    ]
