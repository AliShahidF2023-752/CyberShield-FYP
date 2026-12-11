"""Browser extension API routes (M13, UC-39/40; US-37).

POST /api/v1/browser/enrol — enrol with token + consent.
GET  /api/v1/browser/policy — fetch policy + salt.
POST /api/v1/browser/verdict — query domain verdict by hash.
POST /api/v1/browser/events — batch event upload.

SECURITY (spec rule 7): all payloads contain only salted domain hashes.
Any URL-like field in a request is rejected.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import BrowserExtensionContext, get_browser_extension, get_current_user
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.services.browser import BrowserService

router = APIRouter(prefix="/browser", tags=["browser-extension"])


# ─── Request/Response schemas ──────────────────────────────────────────


class EnrolRequest(BaseModel):
    token: str = Field(..., min_length=8, max_length=128)
    extension_instance_id: str = Field(..., min_length=8, max_length=64)
    extension_version: str | None = None
    consent_confirmed: bool = False


class EnrolResponse(BaseModel):
    status: str
    message: str
    instance_id: str | None = None


class PolicyResponse(BaseModel):
    salt: str
    policy: dict[str, Any]
    batch_interval_seconds: int
    batch_max_events: int


class VerdictRequest(BaseModel):
    domain_hash: str = Field(..., min_length=64, max_length=64)

    @model_validator(mode="after")
    def reject_url_fields(self) -> VerdictRequest:
        return self


class VerdictResponse(BaseModel):
    verdict: str
    action: str


class EventBatchItem(BaseModel):
    event_type: str
    domain_hash: str = Field(..., min_length=64, max_length=64)
    risk_category: str | None = None
    policy_action: str | None = None
    metadata: dict[str, Any] | None = None

    @model_validator(mode="after")
    def reject_url_fields(self) -> EventBatchItem:
        # SECURITY: reject any extra fields that look like URLs
        forbidden = {"url", "path", "query", "full_url", "href", "link", "uri"}
        extra = set(self.model_extra or {})
        if forbidden & extra:
            raise ValueError(f"Forbidden URL-like field in payload: {extra & forbidden}")
        return self


class EventBatchRequest(BaseModel):
    events: list[EventBatchItem] = Field(..., min_length=1, max_length=100)

    @model_validator(mode="after")
    def reject_url_fields(self) -> EventBatchRequest:
        forbidden = {"url", "path", "query", "full_url", "href", "link", "uri"}
        extra = set(self.model_extra or {})
        if forbidden & extra:
            raise ValueError(f"Forbidden URL-like field in payload: {extra & forbidden}")
        return self


class EventBatchResponse(BaseModel):
    recorded: int


class EnrollmentTokenResponse(BaseModel):
    token: str
    message: str


# ─── Routes ────────────────────────────────────────────────────────────


@router.post("/enrollment-token", response_model=EnrollmentTokenResponse)
async def issue_enrollment_token(
    session: AsyncSession = Depends(get_session),
    current_user: UserAccount = Depends(get_current_user),
) -> EnrollmentTokenResponse:
    """
    Issue a one-time enrolment token for the caller's employee record.

    The raw token is returned ONCE (paste into the extension popup); only
    its SHA-256 hash is stored (spec: enrollment tokens stored hashed only).
    """
    from app.models.employee import Employee

    emp_result = await session.execute(
        select(Employee).where(
            Employee.company_id == current_user.company_id,
            Employee.email == current_user.email,
        )
    )
    employee = emp_result.scalar_one_or_none()
    if employee is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No employee record linked to this account",
        )

    service = BrowserService(session)
    raw_token, error = await service.issue_enrollment_token(employee.id)
    if error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

    await session.commit()
    return EnrollmentTokenResponse(
        token=raw_token,
        message="Copy this token into the CyberShield extension popup. It is shown only once.",
    )


@router.post("/enrol", response_model=EnrolResponse)
async def enrol_extension(
    body: EnrolRequest,
    session: AsyncSession = Depends(get_session),
) -> EnrolResponse:
    """
    Enrol the browser extension (US-37).

    The extension authenticates with its enrolment token (in the body),
    NOT a user JWT — it runs in a separate browser context with no web
    session. The token was pre-issued via /browser/enrollment-token and
    is linked to the employee through a BrowserEnrollment row, so we
    resolve the employee from the token hash itself.

    Consent declined → nothing stored, no data collected (AC1).
    Token stored hashed only.
    """
    from sqlalchemy import or_

    from app.models.browser import BrowserEnrollment
    from app.services.browser import hash_enrollment_token

    service = BrowserService(session)

    # Resolve the employee from the enrolment token (no JWT needed). The
    # pre-issued token's hash lives in issued_token_hash; after a previous
    # enrolment it may also be in enrollment_token_hash.
    token_hash = hash_enrollment_token(body.token)
    enrol_result = await session.execute(
        select(BrowserEnrollment).where(
            or_(
                BrowserEnrollment.issued_token_hash == token_hash,
                BrowserEnrollment.enrollment_token_hash == token_hash,
            )
        )
    )
    token_row = enrol_result.scalar_one_or_none()

    if token_row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid enrolment token",
        )

    enrollment, error = await service.enrol(
        employee_id=token_row.employee_id,
        raw_token=body.token,
        extension_instance_id=body.extension_instance_id,
        extension_version=body.extension_version,
        consent_confirmed=body.consent_confirmed,
    )

    if error:
        # Consent declined → 200 with message (nothing stored)
        await session.commit()
        return EnrolResponse(status="declined", message=error)

    await session.commit()
    return EnrolResponse(
        status="enrolled",
        message="Extension enrolled successfully",
        instance_id=enrollment.extension_instance_id if enrollment else None,
    )


@router.get("/policy", response_model=PolicyResponse)
async def get_policy(
    session: AsyncSession = Depends(get_session),
    ext: BrowserExtensionContext = Depends(get_browser_extension),
) -> PolicyResponse:
    """Fetch extension policy + salt (cross-tenant isolated)."""
    service = BrowserService(session)
    policy = await service.get_policy(ext.company_id)
    return PolicyResponse(**policy)


@router.post("/verdict", response_model=VerdictResponse)
async def query_verdict(
    body: VerdictRequest,
    session: AsyncSession = Depends(get_session),
    ext: BrowserExtensionContext = Depends(get_browser_extension),
) -> VerdictResponse:
    """
    Query a domain verdict by salted hash (spec rule 7).

    Payload contains ONLY the hash — never a URL.
    """
    service = BrowserService(session)
    result = await service.query_verdict(ext.company_id, body.domain_hash)
    return VerdictResponse(**result)


@router.post("/events", response_model=EventBatchResponse)
async def upload_events(
    body: EventBatchRequest,
    session: AsyncSession = Depends(get_session),
    ext: BrowserExtensionContext = Depends(get_browser_extension),
) -> EventBatchResponse:
    """
    Batch event upload (append-only).

    SECURITY: payloads contain only domain hashes. URL-like fields rejected.
    """
    service = BrowserService(session)

    try:
        recorded = await service.record_event_batch(
            company_id=ext.company_id,
            employee_id=ext.employee_id,
            extension_instance_id=ext.enrollment.extension_instance_id,
            events=[evt.model_dump() for evt in body.events],
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e

    await session.commit()
    return EventBatchResponse(recorded=recorded)


# Import select for the employee lookup
