"""Incident Companion API (direction update N8 — Part 6.4).

Guided incident workflow across eight states, 11 playbooks, incident records
with PDF export, and opt-in sharing with the organisation security contact via
share_grants.

PERSONAL scope: a user sees their OWN incidents only. Every guidance response
carries the N-6 disclaimer. The service never executes commands, never asks for
credentials, and is not a replacement for professional incident response.

Endpoints:
- GET  /incidents/categories            — the 11 incident categories
- GET  /incidents/playbooks/{category}  — a playbook (guidance content)
- POST /incidents                       — start a guided incident
- GET  /incidents                       — list the user's incidents
- GET  /incidents/{id}                  — incident + workflow steps
- POST /incidents/{id}/advance          — advance the workflow state
- POST /incidents/{id}/narrative        — Document step narrative
- GET  /incidents/{id}/export           — export the incident record (HTML/PDF)
- POST /incidents/{id}/share            — opt-in share with org security contact
- GET  /incidents/shares                — list MY active share grants (N-1)
- DELETE /incidents/shares/{grant_id}   — revoke a share grant (N-1)
- GET  /incidents/org/shared            — org admin: incidents shared WITH my org
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, require_admin
from app.core.db import get_session
from app.data.playbooks.incident_playbooks_v1 import INCIDENT_DISCLAIMER
from app.models.identity import ShareGrant
from app.models.incident import IncidentReport
from app.models.user_account import UserAccount
from app.services.incident_service import IncidentService, IncidentWorkflowError

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _report_out(report: IncidentReport) -> dict:
    return {
        "id": str(report.id),
        "category": report.category,
        "status": report.status.value,
        "workflow_state": report.workflow_state,
        "narrative": report.narrative,
        "source_case_id": str(report.source_case_id) if report.source_case_id else None,
        "documented_at": report.documented_at.isoformat() if report.documented_at else None,
        "created_at": report.created_at.isoformat(),
        "disclaimer": INCIDENT_DISCLAIMER,
    }


async def _get_own_report(
    session: AsyncSession, report_id: uuid.UUID, user: UserAccount
) -> IncidentReport:
    result = await session.execute(
        select(IncidentReport).where(
            IncidentReport.id == report_id,
            IncidentReport.owner_user_id == user.id,
        )
    )
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return report


@router.get("/categories")
async def list_categories(
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
) -> dict:
    """The 11 incident categories."""
    from app.data.playbooks.incident_playbooks_v1 import INCIDENT_CATEGORIES

    return {"categories": INCIDENT_CATEGORIES, "disclaimer": INCIDENT_DISCLAIMER}


@router.get("/playbooks/{category}")
async def get_playbook(
    category: str,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),  # noqa: ARG001
) -> dict:
    """A playbook's guidance content (served from DB or the authored seed)."""
    service = IncidentService(session)
    playbook = await service.get_playbook(category)
    if playbook is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Playbook not found")
    return playbook


@router.post("", status_code=status.HTTP_201_CREATED)
async def start_incident(
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Start a guided incident for a category."""
    category = body.get("category", "")
    source_case_id = body.get("source_case_id")
    service = IncidentService(session)
    try:
        report = await service.start_incident(
            user.id,
            category,
            source_case_id=uuid.UUID(source_case_id) if source_case_id else None,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    await session.commit()
    return _report_out(report)


@router.get("/shares")
async def list_my_shares(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict]:
    """List MY active share grants (N-1). Shows what I have shared with an
    organisation and with whom, so I can revoke it."""
    result = await session.execute(
        select(ShareGrant)
        .where(
            ShareGrant.owner_user_id == user.id,
            ShareGrant.revoked_at.is_(None),
        )
        .order_by(ShareGrant.created_at.desc())
    )
    return [
        {
            "share_grant_id": str(g.id),
            "item_type": g.item_type,
            "item_id": str(g.item_id),
            "company_id": str(g.company_id) if g.company_id else None,
            "shared_with_role": g.shared_with_role,
            "created_at": g.created_at.isoformat(),
        }
        for g in result.scalars().all()
    ]


@router.get("/org/shared")
async def org_shared_incidents(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(require_admin),
) -> list[dict]:
    """Org-admin view: incidents that employees explicitly shared WITH my
    organisation via share_grants (N-1). Only active (non-revoked) grants whose
    company_id matches the caller's org are returned. Personal incidents that
    were never shared are NEVER visible here."""
    if user.company_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No organisation context",
        )
    result = await session.execute(
        select(ShareGrant, IncidentReport)
        .join(IncidentReport, IncidentReport.id == ShareGrant.item_id)
        .where(
            ShareGrant.item_type == "incident_report",
            ShareGrant.company_id == user.company_id,
            ShareGrant.revoked_at.is_(None),
        )
        .order_by(ShareGrant.created_at.desc())
    )
    return [
        {
            "share_grant_id": str(g.id),
            "shared_with_role": g.shared_with_role,
            "shared_at": g.created_at.isoformat(),
            "incident": _report_out(r),
        }
        for g, r in result.all()
    ]


@router.get("")
async def list_incidents(
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> list[dict]:
    """List the user's own incidents (newest first)."""
    result = await session.execute(
        select(IncidentReport)
        .where(IncidentReport.owner_user_id == user.id)
        .order_by(IncidentReport.created_at.desc())
    )
    return [_report_out(r) for r in result.scalars().all()]


@router.get("/{report_id}")
async def get_incident(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Incident detail + workflow steps."""
    report = await _get_own_report(session, report_id, user)
    service = IncidentService(session)
    steps = await service.get_steps(report_id)
    return {
        "incident": _report_out(report),
        "steps": [
            {
                "workflow_state": s.workflow_state,
                "ticked_steps": s.ticked_steps_json,
                "note": s.note,
                "recorded_at": s.recorded_at.isoformat(),
            }
            for s in steps
        ],
        "disclaimer": INCIDENT_DISCLAIMER,
    }


@router.post("/{report_id}/advance")
async def advance_workflow(
    report_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Advance the workflow to the next state (server-enforced order)."""
    report = await _get_own_report(session, report_id, user)
    target = body.get("target_state", "")
    service = IncidentService(session)
    try:
        report = await service.advance_workflow(
            report,
            target,
            ticked_steps=body.get("ticked_steps"),
            note=body.get("note"),
        )
    except IncidentWorkflowError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e)) from e
    await session.commit()
    return _report_out(report)


@router.post("/{report_id}/narrative")
async def record_narrative(
    report_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Document step: store the incident narrative."""
    report = await _get_own_report(session, report_id, user)
    service = IncidentService(session)
    report = await service.record_narrative(report, body.get("narrative", ""))
    await session.commit()
    return _report_out(report)


@router.get("/{report_id}/export", response_class=HTMLResponse)
async def export_incident(
    report_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> str:
    """Export the incident record as HTML (PDF via the browser print path).

    The record contains what happened, the timeline (workflow steps), and the
    actions taken. It carries the N-6 disclaimer.
    """
    report = await _get_own_report(session, report_id, user)
    service = IncidentService(session)
    steps = await service.get_steps(report_id)

    step_rows = "".join(
        f"<li><strong>{s.workflow_state}</strong> — {s.recorded_at.isoformat()}"
        + (f" ({s.note})" if s.note else "")
        + "</li>"
        for s in steps
    )
    narrative = report.narrative or "(no narrative recorded)"

    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Incident Record</title>
<style>
  body {{ font-family: sans-serif; max-width: 720px; margin: 2rem auto; color: #1a1a2e; }}
  h1 {{ color: #1F4E79; }}
  .disclaimer {{ background: #fff3cd; border: 1px solid #ffe08a; padding: 0.75rem;
    border-radius: 8px; font-size: 0.9rem; margin: 1rem 0; }}
  .meta {{ color: #555; font-size: 0.9rem; }}
  ul {{ line-height: 1.6; }}
</style></head>
<body>
  <h1>CyberShield Incident Record</h1>
  <p class="meta">Category: {report.category} | Status: {report.status.value}
    | Created: {report.created_at.isoformat()}</p>
  <div class="disclaimer">{INCIDENT_DISCLAIMER}</div>
  <h2>What happened</h2>
  <p>{narrative}</p>
  <h2>Timeline</h2>
  <ul>{step_rows}</ul>
  <p class="meta">Generated by CyberShield — a continuous cyber resilience platform.</p>
</body></html>"""


@router.post("/{report_id}/share", status_code=status.HTTP_201_CREATED)
async def share_incident(
    report_id: uuid.UUID,
    body: dict,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Opt-in share the incident with the organisation security contact.

    Sharing is per-item, revocable, and audited (share_grants). This is the ONLY
    way an organisation can see a personal incident (spec N-1).
    """
    report = await _get_own_report(session, report_id, user)
    shared_with_role = body.get("shared_with_role", "company_admin")

    grant = ShareGrant(
        id=uuid.uuid4(),
        owner_user_id=user.id,
        item_type="incident_report",
        item_id=report.id,
        company_id=user.company_id,  # the org this incident is shared WITH
        shared_with_role=shared_with_role,
    )
    session.add(grant)
    await session.commit()
    return {
        "share_grant_id": str(grant.id),
        "item_type": "incident_report",
        "item_id": str(report.id),
        "shared_with_role": shared_with_role,
        "message": (
            "Incident shared with the organisation security contact. "
            "You can revoke this any time."
        ),
    }


@router.delete("/shares/{grant_id}")
async def revoke_share(
    grant_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user: UserAccount = Depends(get_current_user),
) -> dict:
    """Revoke one of MY share grants (N-1). Only the owner can revoke; the
    grant is marked revoked_at (kept for audit, never deleted)."""
    result = await session.execute(
        select(ShareGrant).where(ShareGrant.id == grant_id)
    )
    grant = result.scalar_one_or_none()
    if grant is None or grant.owner_user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share not found")
    if grant.revoked_at is not None:
        return {"revoked": True, "share_grant_id": str(grant.id), "message": "Already revoked."}
    from datetime import UTC, datetime

    grant.revoked_at = datetime.now(UTC)
    await session.commit()
    return {
        "revoked": True,
        "share_grant_id": str(grant.id),
        "message": "Share revoked. Your organisation can no longer see this item.",
    }
