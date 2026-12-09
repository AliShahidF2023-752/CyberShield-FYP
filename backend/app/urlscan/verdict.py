"""Verdict scoring (M12) — weighted findings → 6-level verdict.

Score 0-100 → Safe / Low Risk / Suspicious / High Risk / Malicious / Unknown.
Unknown when insufficient evidence.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.urlscan.features import Finding

# Verdict thresholds (score → verdict)
VERDICT_THRESHOLDS = [
    (0, 20, "Safe"),
    (21, 40, "Low Risk"),
    (41, 60, "Suspicious"),
    (61, 80, "High Risk"),
    (81, 100, "Malicious"),
]

# Minimum findings for a non-Unknown verdict
MIN_FINDINGS_FOR_VERDICT = 1

# Reputation list effects
ALLOW_LIST_BONUS = -50  # Strongly reduces score
DENY_LIST_PENALTY = 40  # Strongly increases score

SCANNER_VERSION = "v1"


@dataclass
class VerdictResult:
    """Full verdict output for a scanned URL."""

    verdict: str
    score: int
    confidence: str  # Low / Medium / High
    findings: list[Finding] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=list)
    scanner_version: str = SCANNER_VERSION

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "score": self.score,
            "confidence": self.confidence,
            "findings": [
                {"feature": f.feature, "weight": f.weight, "detail": f.detail}
                for f in self.findings
            ],
            "recommendations": self.recommendations,
            "limitations": self.limitations,
            "scanner_version": self.scanner_version,
        }


def compute_verdict(
    findings: list[Finding],
    reputation: tuple[str | None, str | None] = (None, None),
    safe_fetch_disabled: bool = False,
) -> VerdictResult:
    """
    Compute the final verdict from lexical findings + reputation.

    reputation: (list_name, reason) from check_reputation()
    safe_fetch_disabled: when True, note the limitation (no content analysis)
    """
    # Base score from findings
    raw_score = sum(f.weight for f in findings)

    # Reputation adjustment
    list_name, reason = reputation
    if list_name == "allow":
        raw_score += ALLOW_LIST_BONUS
    elif list_name == "deny":
        raw_score += DENY_LIST_PENALTY

    # Clamp to 0-100
    score = max(0, min(100, raw_score))

    # Determine verdict
    verdict = "Unknown"
    for low, high, name in VERDICT_THRESHOLDS:
        if low <= score <= high:
            verdict = name
            break

    # Unknown if no findings and no reputation match
    if not findings and list_name is None:
        verdict = "Unknown"
        confidence = "Low"
    else:
        # Confidence from finding count + score magnitude
        n = len(findings)
        if n >= 5 or score >= 80:
            confidence = "High"
        elif n >= 3 or score >= 40:
            confidence = "Medium"
        else:
            confidence = "Low"

    # Recommendations
    recommendations = _build_recommendations(verdict, findings)

    # Limitations
    limitations = []
    if safe_fetch_disabled:
        limitations.append(
            "Safe-fetch disabled: URL content was not analysed, "
            "only lexical features and reputation were considered."
        )
    if verdict == "Unknown":
        limitations.append(
            "Insufficient evidence for a confident verdict. "
            "Treat as potentially unsafe until more information is available."
        )

    return VerdictResult(
        verdict=verdict,
        score=score,
        confidence=confidence,
        findings=findings,
        recommendations=recommendations,
        limitations=limitations,
    )


def _build_recommendations(verdict: str, findings: list[Finding]) -> list[str]:
    """Build user-facing recommendations based on verdict + findings."""
    recs = []

    if verdict in ("High Risk", "Malicious"):
        recs.append("Do NOT visit this URL. It matches known phishing patterns.")
        recs.append("Report this URL to your IT/security team.")
    elif verdict == "Suspicious":
        recs.append("Exercise extreme caution. Verify the sender before clicking.")
        recs.append("Check the URL character by character for typosquatting.")
    elif verdict == "Low Risk":
        recs.append("Some suspicious features detected. Verify before entering credentials.")
    elif verdict == "Safe":
        recs.append("No suspicious features detected. Still verify the context.")

    # Feature-specific recommendations
    feature_names = {f.feature for f in findings}
    if "ip_as_host" in feature_names:
        recs.append("Legitimate services rarely use raw IP addresses.")
    if "punycode" in feature_names:
        recs.append("Punycode encoding can hide the true domain. Verify carefully.")
    if "no_https" in feature_names:
        recs.append("This URL uses HTTP — credentials sent here are unencrypted.")
    if "shortener" in feature_names:
        recs.append("URL shorteners hide the destination. Be cautious.")

    return recs
