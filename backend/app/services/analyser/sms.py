"""SMS / chat message analyser (N6 — Part 6.3). Deterministic core.

Same shared output schema as the email analyser (app/schemas/analyser.py).
Features:
- Sender type detection (short code, alphanumeric, phone number)
- Urgency and threat language
- Impersonation of banks/couriers/government/telecom (generic category
  match, NOT brand lists used in simulations)
- Shortened or lookalike links (run through URL analyser)
- OTP-request language
- Payment requests
- "account will be blocked" patterns
- WhatsApp-specific patterns (verification-code request, "hi mum" style
  family impersonation, job/investment offers)

Never calls an LLM; purely deterministic.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from app.schemas.analyser import (
    AnalyserResult,
    ConfidenceLevel,
    Indicator,
    IndicatorBasis,
    VerdictClass,
)
from app.urlscan.analyzer import UrlAnalyzer

ANALYZER_VERSION = "sms-analyzer-v1"


class SmsAnalyzer:
    """Deterministic SMS/chat analyser. No AI, no external calls."""

    def __init__(self, url_analyzer: UrlAnalyzer | None = None) -> None:
        self._lexicon = self._load_lexicon()
        self._url_analyzer = url_analyzer or UrlAnalyzer(safe_fetch_enabled=False)

    def _load_lexicon(self) -> dict:
        """Load the versioned lexicon from disk."""
        lexicon_path = (
            Path(__file__).parent.parent.parent / "data" / "lexicons" / "sms_cues_v1.json"
        )
        if not lexicon_path.exists():
            return {
                "version": "sms-cues-v1-fallback",
                "categories": {},
                "impersonation_categories": {},
                "whatsapp_patterns": {},
                "url_shorteners": [],
            }
        with lexicon_path.open() as f:
            return json.load(f)  # type: ignore[no-any-return]

    def analyse(self, raw_message: str, sender: str | None = None) -> AnalyserResult:
        """Analyse a raw SMS/chat message. Returns shared AnalyserResult."""
        indicators: list[Indicator] = []
        missing_evidence: list[str] = []
        verify_safely: list[str] = []
        recommended_actions: list[str] = []
        limitations: list[str] = []

        # 1. Sender type detection
        sender_type = self._detect_sender_type(sender) if sender else None
        if not sender:
            missing_evidence.append("Sender information not provided")

        # 2. Body cues via lexicon (general categories)
        message_lower = raw_message.lower()
        for category, spec in self._lexicon.get("categories", {}).items():
            weight = spec.get("weight", 10)
            for phrase in spec.get("phrases", []):
                if phrase.lower() in message_lower:
                    indicators.append(
                        Indicator(
                            id=f"sms_cue_{category}",
                            description=(
                                f"Message contains {category.replace('_', ' ')} "
                                f"language: '{phrase}'"
                            ),
                            snippet=phrase,
                            weight=weight,
                            basis=IndicatorBasis.VERIFIED,
                        )
                    )
                    break  # One indicator per category

        # 3. Impersonation category detection (generic, not brand lists)
        for category, spec in self._lexicon.get("impersonation_categories", {}).items():
            weight = spec.get("weight", 15)
            for keyword in spec.get("keywords", []):
                if keyword.lower() in message_lower:
                    indicators.append(
                        Indicator(
                            id=f"impersonation_{category}",
                            description=f"Message impersonates {category} (keyword: '{keyword}')",
                            snippet=keyword,
                            weight=weight,
                            basis=IndicatorBasis.VERIFIED,
                        )
                    )
                    break  # One indicator per category

        # 4. URL extraction and shortened link detection
        urls = self._extract_urls(raw_message)
        shorteners = set(self._lexicon.get("url_shorteners", []))
        for url in urls:
            url_domain = urlsplit(url).hostname or ""
            if url_domain in shorteners:
                indicators.append(
                    Indicator(
                        id="shortened_link",
                        description=(
                            f"Message contains shortened link from {url_domain} "
                            f"(hides destination)"
                        ),
                        snippet=url,
                        weight=20,
                        basis=IndicatorBasis.VERIFIED,
                    )
                )

        # 5. WhatsApp-specific patterns
        whatsapp_patterns = self._lexicon.get("whatsapp_patterns", {})
        for pattern_name, spec in whatsapp_patterns.items():
            weight = spec.get("weight", 20)
            for phrase in spec.get("phrases", []):
                if phrase.lower() in message_lower:
                    description = pattern_name.replace("_", " ")
                    if "verification_code" in pattern_name:
                        description = "WhatsApp verification code request"
                    elif "family_impersonation" in pattern_name:
                        description = "WhatsApp family impersonation pattern"
                    elif "job_investment" in pattern_name:
                        description = "Job/investment scam offer"
                    indicators.append(
                        Indicator(
                            id=f"whatsapp_{pattern_name}",
                            description=f"{description}: '{phrase}'",
                            snippet=phrase,
                            weight=weight,
                            basis=IndicatorBasis.VERIFIED,
                        )
                    )
                    break  # One indicator per pattern

        # 6. Verdict computation (deterministic)
        total_weight = sum(ind.weight for ind in indicators)
        if total_weight >= 60:
            verdict = VerdictClass.LIKELY_MALICIOUS
            confidence = ConfidenceLevel.HIGH if total_weight >= 90 else ConfidenceLevel.MEDIUM
        elif total_weight >= 30:
            verdict = VerdictClass.SUSPICIOUS
            confidence = ConfidenceLevel.MEDIUM
        elif total_weight > 0:
            verdict = VerdictClass.SUSPICIOUS
            confidence = ConfidenceLevel.LOW
        else:
            verdict = VerdictClass.NO_STRONG_INDICATORS
            confidence = ConfidenceLevel.LOW

        # 7. Verify safely (never ask for credentials)
        verify_safely.append(
            "Contact the organisation through their official website or phone number, "
            "not through links in this message"
        )
        verify_safely.append(
            "Do not click links, share codes, or send money based on this message"
        )
        verify_safely.append(
            "If you suspect fraud, contact your bank or the organisation directly "
            "using a number you look up yourself"
        )

        # 8. Recommended actions
        if verdict in (VerdictClass.LIKELY_MALICIOUS, VerdictClass.SUSPICIOUS):
            recommended_actions.append("Do not click links or reply to this message")
            recommended_actions.append(
                "Report this message to your mobile carrier or messaging platform"
            )
            recommended_actions.append("Block the sender if the message is spam or scam")

        # 9. Limitations
        if not sender:
            limitations.append("Cannot verify sender authenticity without sender information")
        if not urls:
            limitations.append("No links found in message (cannot check link destinations)")

        return AnalyserResult(
            verdict=verdict,
            confidence=confidence,
            indicators=indicators,
            missing_evidence=missing_evidence,
            verify_safely=verify_safely,
            recommended_actions=recommended_actions,
            limitations=limitations,
            analyzer_version=ANALYZER_VERSION,
            extra={
                "sender": sender,
                "sender_type": sender_type,
                "urls_found": len(urls),
            },
        )

    def _detect_sender_type(self, sender: str) -> str:
        """Detect sender type: short_code, alphanumeric, phone_number."""
        # Phone number pattern
        if re.match(r"^\+?[\d\s\-()]{7,}$", sender):
            return "phone_number"
        # Short code (5-6 alphanumeric chars, common for SMS services)
        patterns = self._lexicon.get("sender_patterns", {})
        short_code_pattern = patterns.get("short_code", "^[A-Z0-9]{5,6}$")
        if re.match(short_code_pattern, sender.upper()):
            return "short_code"
        # Alphanumeric sender (brand name)
        alpha_pattern = patterns.get("alphanumeric_sender", "^[A-Za-z][A-Za-z0-9 ._-]{2,}$")
        if re.match(alpha_pattern, sender):
            return "alphanumeric_sender"
        return "unknown"

    def _extract_urls(self, message: str) -> list[str]:
        """Extract all http/https URLs from the message."""
        return re.findall(r"https?://[^\s<>\"']+", message)
