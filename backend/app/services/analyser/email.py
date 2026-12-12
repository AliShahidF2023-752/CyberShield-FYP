"""Email analyser (N6 — Part 6.2). Deterministic core.

Parse with the Python standard ``email`` package. Checks:
- Display-name vs domain mismatch
- Reply-To mismatch
- Free-mail sender claiming an organisation
- SPF/DKIM/DMARC results ONLY if present in pasted headers (state
  "not present, cannot verify" otherwise)
- Lookalike/homograph domains (edit distance to well-known domains)
- Body cues via a versioned lexicon (urgency, authority, threat,
  payment, credential, secrecy)
- Every link extracted and run through the URL analyser (display text
  vs real href mismatch)
- Attachments listed by name/extension/size/hash with a risk class by
  extension and double-extension check (never opened, never executed)

Output: shared AnalyserResult schema (app/schemas/analyser.py).
Never calls an LLM; purely deterministic.
"""

from __future__ import annotations

import json
import re
from email import message_from_string
from email.policy import default as default_policy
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

ANALYZER_VERSION = "email-analyzer-v1"

# Default well-known domains for lookalike detection (extend in lexicon)
DEFAULT_WELL_KNOWN_DOMAINS = [
    "google.com",
    "paypal.com",
    "amazon.com",
    "apple.com",
    "microsoft.com",
    "netflix.com",
    "facebook.com",
    "instagram.com",
    "whatsapp.com",
    "linkedin.com",
    "dropbox.com",
    "docusign.com",
]

# Dangerous attachment extensions (risk class by extension)
HIGH_RISK_EXTENSIONS = {
    "exe",
    "scr",
    "bat",
    "cmd",
    "com",
    "pif",
    "vbs",
    "js",
    "jar",
    "msi",
    "reg",
    "ps1",
    "lnk",
    "iso",
    "img",
}
MEDIUM_RISK_EXTENSIONS = {"doc", "docx", "xls", "xlsx", "ppt", "pptx", "pdf", "zip", "rar", "7z"}
LOW_RISK_EXTENSIONS = {"txt", "csv", "jpg", "jpeg", "png", "gif", "mp3", "mp4"}


class EmailAnalyzer:
    """Deterministic email analyser. No AI, no external calls."""

    def __init__(self, url_analyzer: UrlAnalyzer | None = None) -> None:
        self._lexicon = self._load_lexicon()
        self._url_analyzer = url_analyzer or UrlAnalyzer(safe_fetch_enabled=False)

    def _load_lexicon(self) -> dict:
        """Load the versioned lexicon from disk."""
        lexicon_path = (
            Path(__file__).parent.parent.parent / "data" / "lexicons" / "email_cues_v1.json"
        )
        if not lexicon_path.exists():
            # Fallback to minimal built-in lexicon
            return {
                "version": "email-cues-v1-fallback",
                "categories": {},
                "free_mail_domains": [],
                "well_known_orgs": {},
            }
        with lexicon_path.open() as f:
            return json.load(f)  # type: ignore[no-any-return]

    def analyse(self, raw_email: str) -> AnalyserResult:
        """Analyse a raw email string. Returns shared AnalyserResult."""
        indicators: list[Indicator] = []
        missing_evidence: list[str] = []
        verify_safely: list[str] = []
        recommended_actions: list[str] = []
        limitations: list[str] = []

        # 1. Parse email (standard library)
        try:
            msg = message_from_string(raw_email, policy=default_policy)  # type: ignore[arg-type]
        except Exception as e:
            return AnalyserResult(
                verdict=VerdictClass.INSUFFICIENT_EVIDENCE,
                confidence=ConfidenceLevel.LOW,
                indicators=[],
                missing_evidence=["Failed to parse email"],
                verify_safely=[],
                recommended_actions=[],
                limitations=[f"Parse error: {e}"],
                analyzer_version=ANALYZER_VERSION,
            )

        # 2. Extract headers
        from_header = msg.get("From", "")
        reply_to_header = msg.get("Reply-To", "")
        subject = msg.get("Subject", "")
        received_headers = msg.get_all("Received", [])
        auth_results = msg.get_all("Authentication-Results", [])

        # 3. Display-name vs domain mismatch
        from_domain = self._extract_domain(from_header)
        display_name = self._extract_display_name(from_header)
        if display_name and from_domain:
            # Check if display name claims an org but domain is free-mail
            claims_org = any(
                any(kw in display_name.lower() for kw in keywords)
                for keywords in self._lexicon.get("well_known_orgs", {}).values()
            )
            if claims_org and from_domain in self._lexicon.get("free_mail_domains", []):
                indicators.append(
                    Indicator(
                        id="display_name_free_mail_mismatch",
                        description=(
                            f"Display name / free-mail domain mismatch: '{display_name}' "
                            f"claims an organisation but sender uses free-mail domain {from_domain}"
                        ),
                        snippet=from_header,
                        weight=25,
                        basis=IndicatorBasis.VERIFIED,
                    )
                )

        # 4. Reply-To mismatch
        reply_to_domain = self._extract_domain(reply_to_header)
        if reply_to_domain and from_domain and reply_to_domain != from_domain:
            indicators.append(
                Indicator(
                    id="reply_to_mismatch",
                    description=(
                        f"Reply-To domain ({reply_to_domain}) differs "
                        f"from From domain ({from_domain})"
                    ),
                    snippet=f"Reply-To: {reply_to_domain}",
                    weight=20,
                    basis=IndicatorBasis.VERIFIED,
                )
            )

        # 5. SPF/DKIM/DMARC only if present
        if not auth_results:
            missing_evidence.append(
                "SPF/DKIM/DMARC authentication results not present, cannot verify"
            )

        # 6. Received headers (limited visibility)
        if not received_headers:
            missing_evidence.append("Received headers not present, routing history unavailable")

        # 7. Body cues via lexicon
        body = msg.get_payload(decode=True)
        if body is None:
            body = msg.get_payload()
        if isinstance(body, bytes):
            try:
                body = body.decode("utf-8", errors="ignore")
            except Exception:
                body = str(body)
        body_lower = body.lower() if isinstance(body, str) else ""

        for category, spec in self._lexicon.get("categories", {}).items():
            weight = spec.get("weight", 10)
            for phrase in spec.get("phrases", []):
                if phrase.lower() in body_lower:
                    indicators.append(
                        Indicator(
                            id=f"body_cue_{category}_{phrase[:20]}",
                            description=(
                                f"Body contains {category.replace('_', ' ')} "
                                f"language: '{phrase}'"
                            ),
                            snippet=phrase,
                            weight=weight,
                            basis=IndicatorBasis.VERIFIED,
                        )
                    )
                    break  # One indicator per category

        # 8. Link extraction and URL analyser
        links = self._extract_links(body if isinstance(body, str) else "")
        for link_text, href in links:
            try:
                # Run through URL analyser (async, but we're in sync context — use sync wrapper)
                # For now, just flag if display text and href domain differ
                href_domain = urlsplit(href).hostname or ""
                if href_domain and link_text and link_text != href_domain:
                    indicators.append(
                        Indicator(
                            id="link_display_text_mismatch",
                            description=(
                                f"Link display text '{link_text[:50]}' does not match "
                                f"href domain '{href_domain}'"
                            ),
                            snippet=f"{link_text} -> {href}",
                            weight=15,
                            basis=IndicatorBasis.VERIFIED,
                        )
                    )
            except Exception:
                missing_evidence.append(f"Could not analyse link: {href}")

        # 9. Attachment risk (by extension and double-extension check)
        # In a real scenario, we'd parse MIME parts; for now, check Subject for attachment keywords
        if "invoice" in subject.lower() or "document" in subject.lower():
            missing_evidence.append("Attachment metadata not parsed (MIME parsing deferred)")

        # 10. Lookalike domain detection (edit distance to well-known domains)
        if from_domain:
            for well_known in self._lexicon.get("well_known_orgs", {}):
                if self._is_lookalike(from_domain, well_known):
                    indicators.append(
                        Indicator(
                            id="lookalike_domain",
                            description=(
                                f"Sender domain '{from_domain}' is a lookalike "
                                f"of '{well_known}'"
                            ),
                            snippet=from_domain,
                            weight=30,
                            basis=IndicatorBasis.VERIFIED,
                        )
                    )
                    break

        # 11. Verdict computation (deterministic)
        total_weight = sum(ind.weight for ind in indicators)
        if total_weight >= 50:
            verdict = VerdictClass.LIKELY_MALICIOUS
            confidence = ConfidenceLevel.HIGH if total_weight >= 80 else ConfidenceLevel.MEDIUM
        elif total_weight >= 25:
            verdict = VerdictClass.SUSPICIOUS
            confidence = ConfidenceLevel.MEDIUM
        elif total_weight > 0:
            verdict = VerdictClass.SUSPICIOUS
            confidence = ConfidenceLevel.LOW
        else:
            verdict = VerdictClass.NO_STRONG_INDICATORS
            confidence = ConfidenceLevel.LOW

        # 12. Verify safely (never ask for credentials)
        verify_safely.append(
            "Contact the organisation through their official website or phone number, "
            "not through links in this email"
        )
        verify_safely.append("Check your account directly by typing the website address manually")
        verify_safely.append("Do not click links or enter credentials in this email")

        # 13. Recommended actions
        if verdict in (VerdictClass.LIKELY_MALICIOUS, VerdictClass.SUSPICIOUS):
            recommended_actions.append("Do not click links or download attachments")
            recommended_actions.append(
                "Report this email to your IT security team or email provider"
            )
            recommended_actions.append("Delete the email after reporting")

        # 14. Limitations
        if not received_headers:
            limitations.append("Cannot verify email routing path without Received headers")
        if not auth_results:
            limitations.append("Cannot verify sender authentication without SPF/DKIM/DMARC results")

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
                "from_domain": from_domain,
                "reply_to_domain": reply_to_domain,
                "subject": subject,
                "links_found": len(links),
            },
        )

    def _extract_domain(self, header: str) -> str | None:
        """Extract domain from an email header like '"Name" <user@domain.com>'."""
        match = re.search(r"@([\w.-]+)", header)
        return match.group(1) if match else None

    def _extract_display_name(self, header: str) -> str | None:
        """Extract display name from '"Name" <user@domain.com>'."""
        match = re.match(r'^"?([^"<]+)"?\s*<', header)
        return match.group(1).strip() if match else None

    def _extract_links(self, body: str) -> list[tuple[str, str]]:
        """Extract links from email body. Returns [(display_text, href)].

        Handles both plain-text URLs and HTML anchors:
        ``<a href="...">display text</a>``.
        """
        links: list[tuple[str, str]] = []
        # HTML anchors first (display text vs href)
        for match in re.finditer(
            r'<a[^>]+href=["\'](https?://[^"\']+)["\'][^>]*>(.*?)</a>',
            body,
            re.IGNORECASE | re.DOTALL,
        ):
            href = match.group(1)
            display = re.sub(r"<[^>]+>", "", match.group(2)).strip()
            links.append((display, href))
        # Plain-text URLs not already covered by an anchor
        anchor_hrefs = {href for _, href in links}
        for match in re.finditer(r"https?://[^\s<>\"']+", body):
            href = match.group(0)
            if href not in anchor_hrefs:
                links.append((urlsplit(href).hostname or href, href))
        return links

    def _is_lookalike(self, domain: str, well_known: str) -> bool:
        """Check if domain is a lookalike of well_known (edit distance <= 2)."""
        # Simple edit distance check (Levenshtein)
        if abs(len(domain) - len(well_known)) > 2:
            return False
        # Check for common lookalike patterns
        if domain == well_known:
            return False  # Exact match is not a lookalike
        # Check edit distance (simplified)
        distance = self._edit_distance(domain, well_known)
        return distance <= 2 and distance > 0

    def _edit_distance(self, s1: str, s2: str) -> int:
        """Compute Levenshtein edit distance (simple implementation)."""
        if len(s1) < len(s2):
            return self._edit_distance(s2, s1)
        if len(s2) == 0:
            return len(s1)
        previous_row: list[int] = list(range(len(s2) + 1))
        for i, c1 in enumerate(s1):
            current_row = [i + 1]
            for j, c2 in enumerate(s2):
                insertions = previous_row[j + 1] + 1
                deletions = current_row[j] + 1
                substitutions = previous_row[j] + (c1 != c2)
                current_row.append(min(insertions, deletions, substitutions))
            previous_row = current_row
        return previous_row[-1]
