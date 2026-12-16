"""Public simulation routes (M9, UC-19/20/21; US-17/18/19).

Token-validated public routes: landing, simulated sign-in, learning, report.
Server-rendered HTML (no auth required — tokens are the auth).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import limiter as auth_limiter
from app.core.db import get_session
from app.models.security_event import EventSource, EventType
from app.services.events import EventService
from app.services.public_sim import PublicSimService
from app.services.risk_hook import on_event

router = APIRouter(tags=["public-sim"])

TEMPLATE_DIR = Path(__file__).parent.parent / "templates" / "public"
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


def render_template(name: str, context: dict[str, Any], **kwargs: Any) -> HTMLResponse:
    """Render a public page using Starlette's current template API."""
    return cast(
        HTMLResponse,
        templates.TemplateResponse(
            request=cast(Request, context["request"]),
            name=name,
            context=context,
            **kwargs,
        ),
    )


def parse_token_path(path: str) -> tuple[str, str]:
    """Parse /s/{prefix}.{token} into (prefix, token)."""
    # path is like "abcd1234.xyz789..."
    if "." in path:
        prefix, token = path.split(".", 1)
        return prefix, token
    return path, ""


@router.get("/s/{token_path}", response_class=HTMLResponse)
async def landing_page(
    token_path: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """
    UC-19: Landing page — educational pre-context + continue button.

    Records 'opened' event on hit. Invalid/expired → neutral page, nothing recorded.
    """
    prefix, token = parse_token_path(token_path)
    sim_service = PublicSimService(session)
    result = await sim_service.validate_token(prefix, token)

    if not result.valid:
        # UC-19 2a: nothing recorded for invalid tokens
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    if result.target is None or result.campaign is None or result.employee is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    # The simulated email's tracking link lands here, so this request IS the
    # click: record it (click-rate KPI + negative risk signal). Clicking also
    # proves the email was opened, so record 'opened' once for funnels that
    # count opens (there is no separate open pixel in the email).
    event_service = EventService(session, result.campaign.company_id)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")

    if result.target.opened_at is None:
        await event_service.record_event(
            target_id=result.target.id,
            employee_id=result.employee.id,
            event_type=EventType.OPENED,
            event_source=EventSource.SIMULATION_PAGE,
            client_ip=client_ip,
            user_agent=user_agent,
        )

    clicked_event = await event_service.record_event(
        target_id=result.target.id,
        employee_id=result.employee.id,
        event_type=EventType.CLICKED,
        event_source=EventSource.SIMULATION_PAGE,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    await session.commit()

    # Trigger risk recalculation for the click (M10)
    if clicked_event is not None:
        on_event(clicked_event)

    # Render landing page
    red_flags = result.template.red_flags_json if result.template else []
    next_url = f"/s/{token_path}/learn"

    return render_template(
        "landing.html",
        {
            "request": request,
            "red_flags": red_flags,
            "next_url": next_url,
        },
    )


@router.get("/s/{token_path}/login", response_class=HTMLResponse)
async def simulated_login_page(
    token_path: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """
    UC-19: Simulated sign-in page (W-28).

    Records 'credential_form_viewed' on GET.
    Form POSTs to /s/.../login with ONLY the form-submitted flag.
    """
    prefix, token = parse_token_path(token_path)
    sim_service = PublicSimService(session)
    result = await sim_service.validate_token(prefix, token)

    if not result.valid:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    if result.target is None or result.campaign is None or result.employee is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    # Record credential_form_viewed
    event_service = EventService(session, result.campaign.company_id)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")

    await event_service.record_event(
        target_id=result.target.id,
        employee_id=result.employee.id,
        event_type=EventType.CREDENTIAL_FORM_VIEWED,
        event_source=EventSource.SIMULATION_PAGE,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    await session.commit()

    submit_url = f"/s/{token_path}/login"

    return render_template(
        "login.html",
        {
            "request": request,
            "submit_url": submit_url,
        },
    )


@router.post("/s/{token_path}/login")
@auth_limiter.limit("30/hour")  # abuse protection
async def simulated_login_submit(
    token_path: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> Response:
    """
    UC-19: Simulated sign-in submission.

    SPEC RULE 4: Server reads ONLY the form_submitted flag.
    Typed values are NEVER sent or stored. metadata = {"form_submitted": true}.
    """
    prefix, token = parse_token_path(token_path)
    sim_service = PublicSimService(session)
    result = await sim_service.validate_token(prefix, token)

    if not result.valid:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    if result.target is None or result.campaign is None or result.employee is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    # SPEC RULE 4: read ONLY form_submitted, ignore everything else
    form = await request.form()
    form_submitted = form.get("form_submitted") == "true"

    # Record credential_form_submitted with metadata = {"form_submitted": true}
    # NEVER store typed username/password (rule 4)
    event_service = EventService(session, result.campaign.company_id)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")

    await event_service.record_event(
        target_id=result.target.id,
        employee_id=result.employee.id,
        event_type=EventType.CREDENTIAL_FORM_SUBMITTED,
        event_source=EventSource.SIMULATION_PAGE,
        client_ip=client_ip,
        user_agent=user_agent,
        metadata={"form_submitted": form_submitted},  # ONLY this — no typed values
    )
    await session.commit()

    # Trigger risk recalculation (credential submission is a negative signal)
    events = await event_service.get_events_for_target(result.target.id)
    for event in events[-1:]:  # Just the latest
        on_event(event)

    # Redirect to learning page
    learn_url = f"/s/{token_path}/learn"
    return RedirectResponse(url=learn_url, status_code=303)


@router.get("/s/{token_path}/learn", response_class=HTMLResponse)
async def learning_page(
    token_path: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """
    UC-19: Learning page (W-29) — red flags, what happened, recommended action.
    """
    prefix, token = parse_token_path(token_path)
    sim_service = PublicSimService(session)
    result = await sim_service.validate_token(prefix, token)

    if not result.valid:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    if result.target is None or result.campaign is None or result.employee is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    red_flags = result.template.red_flags_json if result.template else []
    educational_summary = (
        result.template.educational_summary
        if result.template
        else "This was a simulated phishing attempt."
    )

    recommendations = [
        "Verify the sender's email address before clicking",
        "Hover over links to see the real URL",
        "When in doubt, report rather than click",
        "Use the company's official channels for sensitive actions",
    ]

    from app.core.config import get_settings

    learn_more_url = f"{get_settings().frontend_url.rstrip('/')}/my/dashboard"
    report_url = f"/s/{token_path}/report"

    return render_template(
        "learn.html",
        {
            "request": request,
            "red_flags": red_flags,
            "educational_summary": educational_summary,
            "recommendations": recommendations,
            "learn_more_url": learn_more_url,
            "report_url": report_url,
        },
    )


@router.post("/s/{token_path}/report", response_class=HTMLResponse)
async def report_phishing(
    token_path: str,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """
    UC-21: Report suspicious email.

    Records 'threat_reported' event even if already clicked (1a).
    Positive feedback page. Hooks risk recalc (+8 threat_reporting dimension — M10).
    """
    prefix, token = parse_token_path(token_path)
    sim_service = PublicSimService(session)
    result = await sim_service.validate_token(prefix, token)

    if not result.valid:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    if result.target is None or result.campaign is None or result.employee is None:
        return render_template(
            "invalid.html",
            {"request": request},
            status_code=404,
        )

    # Record threat_reported (even if already clicked — 1a)
    event_service = EventService(session, result.campaign.company_id)
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent", "")

    await event_service.record_event(
        target_id=result.target.id,
        employee_id=result.employee.id,
        event_type=EventType.THREAT_REPORTED,
        event_source=EventSource.SIMULATION_PAGE,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    await session.commit()

    # Trigger risk hook
    events = await event_service.get_events_for_target(result.target.id)
    for event in events[-1:]:
        on_event(event)

    # Positive feedback (simple inline HTML)
    html = (
        '<div style="font-family: Arial; max-width: 500px; margin: 40px auto;'
        ' text-align: center; padding: 32px; background: white; border-radius: 8px;">'
        '<h1 style="color: #16a34a;">✅ Thank you for reporting!</h1>'
        "<p>Your report helps improve security awareness.</p>"
        '<p style="font-size: 12px; color: #64748b;">'
        "+8 points to threat reporting dimension.</p>"
        "</div>"
    )
    return HTMLResponse(html)
