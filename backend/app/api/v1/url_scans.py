"""URL scan API routes (M12, UC-35/36/37; US-34/35).

POST /api/v1/url-scans — scan a URL (rate limited 20/user/hour).
GET /api/v1/url-scans — list user's scans.
GET /api/v1/url-scans/{id} — get a specific scan result.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.db import get_session
from app.models.user_account import UserAccount
from app.services.url_scan import UrlScanService
from app.urlscan.normalizer import UrlNormalisationError

router = APIRouter(prefix="/url-scans", tags=["url-scans"])


class ScanRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)


class ScanResponse(BaseModel):
    id: str
    verdict: str
    score: int
    confidence: str
    normalized_url: str
    findings: list[dict]
    recommendations: list[str]
    scanner_version: str


@router.post("", response_model=ScanResponse, status_code=status.HTTP_201_CREATED)
async def scan_url(
    body: ScanRequest,
    session: AsyncSession = Depends(get_session),
    current_user: UserAccount = Depends(get_current_user),
) -> ScanResponse:
    """
    Scan a URL for phishing/malware indicators.

    Rate limited: 20 scans per user per hour.
    Safe-fetch disabled: URL is never opened (US-35 AC3).
    """
    service = UrlScanService(session)

    # Rate limit check
    allowed = await service.check_rate_limit(current_user.id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded: 20 scans per hour",
        )

    try:
        scan = await service.scan_and_store(
            raw_url=body.url,
            user_id=current_user.id,
            company_id=current_user.company_id or uuid.UUID(int=0),
        )
    except UrlNormalisationError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"URL rejected: {e.reason}",
        ) from e

    await session.commit()

    return ScanResponse(
        id=str(scan.id),
        verdict=scan.verdict.value,
        score=scan.risk_score,
        confidence=scan.confidence.value,
        normalized_url=scan.normalized_url,
        findings=scan.findings_json,
        recommendations=scan.recommendations_json,
        scanner_version=scan.scanner_version,
    )


@router.get("", response_model=list[ScanResponse])
async def list_scans(
    session: AsyncSession = Depends(get_session),
    current_user: UserAccount = Depends(get_current_user),
) -> list[ScanResponse]:
    """List the current user's URL scans (most recent first)."""
    from sqlalchemy import select

    from app.models.url_scan import URLScan

    result = await session.execute(
        select(URLScan)
        .where(URLScan.submitted_by_id == current_user.id)
        .order_by(URLScan.submitted_at.desc())
        .limit(50)
    )
    scans = list(result.scalars().all())

    return [
        ScanResponse(
            id=str(s.id),
            verdict=s.verdict.value,
            score=s.risk_score,
            confidence=s.confidence.value,
            normalized_url=s.normalized_url,
            findings=s.findings_json,
            recommendations=s.recommendations_json,
            scanner_version=s.scanner_version,
        )
        for s in scans
    ]
