"""URL scan service (M12) — storage + rate limiting layer."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import encrypt_url
from app.models.url_scan import ScanStatus, SubmittedByType, URLScan, URLVerdict
from app.urlscan.analyzer import UrlAnalyzer

logger = logging.getLogger(__name__)

# Rate limit: 20 scans/user/hour
RATE_LIMIT_SCANS_PER_HOUR = 20


class UrlScanService:
    """Orchestrates URL scanning with encrypted storage."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.analyzer = UrlAnalyzer(safe_fetch_enabled=False)

    async def scan_and_store(
        self,
        raw_url: str,
        user_id: uuid.UUID,
        company_id: uuid.UUID,
    ) -> URLScan:
        """
        Scan a URL, store the result with encrypted original URL.

        Raises UrlNormalisationError on rejected URLs.
        """
        # Run the analysis
        result = await self.analyzer.scan(raw_url)

        # Encrypt the original URL (spec rule 6)
        encrypted = encrypt_url(raw_url)

        # Map verdict string to enum
        verdict_map = {
            "Safe": URLVerdict.SAFE,
            "Low Risk": URLVerdict.LOW_RISK,
            "Suspicious": URLVerdict.SUSPICIOUS,
            "High Risk": URLVerdict.HIGH_RISK,
            "Malicious": URLVerdict.MALICIOUS,
            "Unknown": URLVerdict.UNKNOWN,
        }
        verdict_level = verdict_map.get(result.verdict.verdict, URLVerdict.UNKNOWN)

        # Map confidence string to enum
        from app.models.risk import ConfidenceLevel

        conf_map = {
            "Low": ConfidenceLevel.LOW,
            "Medium": ConfidenceLevel.MEDIUM,
            "High": ConfidenceLevel.HIGH,
        }
        conf_level = conf_map.get(result.verdict.confidence, ConfidenceLevel.LOW)

        # Store
        now = datetime.now(UTC)
        scan = URLScan(
            company_id=company_id,
            submitted_by_type=SubmittedByType.USER_ACCOUNT,
            submitted_by_id=user_id,
            original_url_encrypted=encrypted.hex(),  # Store as hex text
            normalized_url=result.normalized_url,
            normalized_domain=urlsplit(result.normalized_url).hostname,
            url_hash=result.url_hash,
            status=ScanStatus.COMPLETED,
            verdict=verdict_level,
            risk_score=result.verdict.score,
            confidence=conf_level,
            summary=result.verdict.verdict,
            findings_json=[
                {"feature": f.feature, "weight": f.weight, "detail": f.detail}
                for f in result.verdict.findings
            ],
            recommendations_json=result.verdict.recommendations,
            scanner_version=result.verdict.scanner_version,
            submitted_at=now,
            completed_at=now,
        )
        self.session.add(scan)
        await self.session.flush()

        logger.info(
            "URL scan stored: hash=%s verdict=%s score=%d",
            result.url_hash[:16],
            result.verdict.verdict,
            result.verdict.score,
        )

        return scan

    async def check_rate_limit(self, user_id: uuid.UUID) -> bool:
        """
        Check if user is within the 20 scans/hour rate limit.

        Returns True if allowed, False if rate limited.
        """
        from datetime import timedelta

        cutoff = datetime.now(UTC) - timedelta(hours=1)

        result = await self.session.execute(
            select(URLScan).where(
                URLScan.submitted_by_id == user_id,
                URLScan.submitted_at >= cutoff,
            )
        )
        count = len(list(result.scalars().all()))
        return count < RATE_LIMIT_SCANS_PER_HOUR
