"""URL analyser orchestrator (M12).

Ties together: normalise → features → reputation → verdict.
Safe-fetch is DISABLED by default (spec: never opens URL for user, AC3).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.urlscan.features import extract_features
from app.urlscan.lists import check_reputation, url_hash
from app.urlscan.normalizer import normalize_url
from app.urlscan.verdict import VerdictResult, compute_verdict

logger = logging.getLogger(__name__)


@dataclass
class ScanResult:
    """Full scan result for storage + API response."""

    normalized_url: str
    url_hash: str
    verdict: VerdictResult
    reputation_match: tuple[str | None, str | None]


class UrlAnalyzer:
    """Rule-based URL analyser. No AI, no live external calls."""

    def __init__(self, safe_fetch_enabled: bool = False) -> None:
        self.safe_fetch_enabled = safe_fetch_enabled

    async def scan(self, raw_url: str) -> ScanResult:
        """
        Scan a URL and return a full verdict.

        Raises UrlNormalisationError on rejected URLs (US-34 AC2).
        """
        # 1. Normalise (rejects private IPs, non-http, oversized)
        normalized = normalize_url(raw_url)

        # 2. Extract lexical features
        findings = extract_features(normalized)

        # 3. Check reputation (local lists only)
        host = urlsplit(normalized).hostname or ""
        reputation = check_reputation(normalized, host)

        # 4. Compute verdict (safe-fetch disabled by default)
        verdict = compute_verdict(
            findings,
            reputation=reputation,
            safe_fetch_disabled=not self.safe_fetch_enabled,
        )

        # 5. Build result
        return ScanResult(
            normalized_url=normalized,
            url_hash=url_hash(normalized),
            verdict=verdict,
            reputation_match=reputation,
        )
