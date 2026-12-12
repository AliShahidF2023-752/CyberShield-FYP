"""Lexical URL features (M12) — each feature produces a weighted finding."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass
from urllib.parse import urlsplit

# Suspicious keywords (spec M12 contract)
SUSPICIOUS_KEYWORDS = [
    "login",
    "verify",
    "account",
    "secure",
    "update",
    "password",
    "wallet",
    "banking",
    "confirm",
    "suspend",
    "limited",
    "alert",
    "signin",
    "webapp",
    "auth",
    "member",
    "customer",
]

# Known URL shorteners (seeded list)
SHORTENER_DOMAINS = [
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "is.gd",
    "buff.ly",
    "ow.ly",
    "short.io",
    "rb.gy",
    "cutt.ly",
]


@dataclass
class Finding:
    """A single lexical finding with weight."""

    feature: str
    weight: int  # positive = suspicious
    detail: str


def shannon_entropy(s: str) -> float:
    """Shannon entropy of a string (0 = constant, higher = more random)."""
    if not s:
        return 0.0
    counts = Counter(s)
    length = len(s)
    entropy = 0.0
    for count in counts.values():
        p = count / length
        entropy -= p * math.log2(p)
    return entropy


# Brand names used for spoofing/typosquat detection (feature 12/13)
BRAND_NAMES = [
    "google",
    "paypal",
    "apple",
    "amazon",
    "microsoft",
    "netflix",
    "facebook",
    "instagram",
    "whatsapp",
    "bank",
    "acme",
    "coinbase",
    "binance",
    "dhl",
    "ups",
    "fedex",
    "irs",
    "dropbox",
    "linkedin",
]

TYPOSQUAT_PATTERNS = [
    ("paypal", ["paypa1", "pay-pal", "paypai", "paypal-"]),
    ("google", ["g00gle", "gogle", "googlee", "goog1e"]),
    ("apple", ["app1e", "appie", "aple"]),
    ("amazon", ["amaz0n", "amzon", "arnazon"]),
    ("microsoft", ["rnicrosoft", "ricrosoft"]),
    ("netflix", ["nettix", "netfiix"]),
    ("facebook", ["faceb00k"]),
    ("instagram", ["instagran", "instgram"]),
]


def extract_features(normalized_url: str) -> list[Finding]:
    """
    Extract lexical features from a normalised URL.

    Each feature that fires produces a Finding with a weight.
    Weights are tuned for the verdict scoring (0-100 scale).
    """
    findings: list[Finding] = []
    parts = urlsplit(normalized_url)
    host = parts.hostname or ""
    path = parts.path or ""

    # 1. Length > 75
    if len(normalized_url) > 75:
        findings.append(
            Finding(
                feature="url_length",
                weight=8,
                detail=f"URL length {len(normalized_url)} > 75",
            )
        )

    # 2. Subdomain depth >= 3
    host_parts = host.split(".")
    subdomain_depth = len(host_parts) - 2  # minus domain + TLD
    if subdomain_depth >= 3:
        findings.append(
            Finding(
                feature="subdomain_depth",
                weight=10,
                detail=f"Subdomain depth {subdomain_depth} >= 3",
            )
        )

    # 3. Digit ratio in host
    if host:
        digit_count = sum(1 for c in host if c.isdigit())
        digit_ratio = digit_count / len(host)
        if digit_ratio > 0.3:
            findings.append(
                Finding(
                    feature="digit_ratio",
                    weight=6,
                    detail=f"Digit ratio {digit_ratio:.2f} > 0.3 in host",
                )
            )

    # 4. Shannon entropy of host > 4.0 (random-looking)
    host_entropy = shannon_entropy(host)
    if host_entropy > 4.0:
        findings.append(
            Finding(
                feature="host_entropy",
                weight=12,
                detail=f"Host entropy {host_entropy:.2f} > 4.0 (random-looking)",
            )
        )

    # 5. Punycode (xn--) or mixed-script homographs
    if "xn--" in host:
        findings.append(
            Finding(
                feature="punycode",
                weight=15,
                detail="Punycode encoding detected (xn--)",
            )
        )

    # 6. Suspicious keywords in host/path/query
    full_lower = normalized_url.lower()
    found_keywords = [kw for kw in SUSPICIOUS_KEYWORDS if kw in full_lower]
    if found_keywords:
        findings.append(
            Finding(
                feature="suspicious_keywords",
                weight=min(len(found_keywords) * 5, 20),
                detail=f"Keywords found: {', '.join(found_keywords[:5])}",
            )
        )

    # 7. IP-as-host
    try:
        import ipaddress

        ipaddress.ip_address(host)
        findings.append(
            Finding(
                feature="ip_as_host",
                weight=20,
                detail="Host is a raw IP address",
            )
        )
    except ValueError:
        pass

    # 8. '@' in URL (credential trick)
    if "@" in normalized_url:
        findings.append(
            Finding(
                feature="at_sign",
                weight=15,
                detail="'@' symbol in URL (credential trick)",
            )
        )

    # 9. Known shortener domain
    if host in SHORTENER_DOMAINS:
        findings.append(
            Finding(
                feature="shortener",
                weight=10,
                detail=f"Known URL shortener: {host}",
            )
        )

    # 10. No HTTPS
    if parts.scheme == "http":
        findings.append(
            Finding(
                feature="no_https",
                weight=5,
                detail="URL uses HTTP (no encryption)",
            )
        )

    # 11. Long random path tokens
    path_segments = [s for s in path.split("/") if s]
    for segment in path_segments:
        if len(segment) > 20 and shannon_entropy(segment) > 3.5:
            findings.append(
                Finding(
                    feature="random_path_token",
                    weight=8,
                    detail=f"Random-looking path token: {segment[:20]}...",
                )
            )
            break  # Only fire once

    # 12. Brand-spoofing subdomain: a well-known brand name appears as a
    #     subdomain label but the registered domain is something else
    #     (e.g. google.com.evil.com, secure-paypal.account-verify.net).
    if host_parts and len(host_parts) >= 3:
        registered_domain = ".".join(host_parts[-2:])  # e.g. evil.com
        subdomain_labels = host_parts[:-2]
        for label in subdomain_labels:
            label_lower = label.lower()
            for brand in BRAND_NAMES:
                if brand in label_lower and brand not in registered_domain:
                    findings.append(
                        Finding(
                            feature="brand_spoof",
                            weight=40,
                            detail=(
                                f"Brand '{brand}' used as subdomain of unrelated "
                                f"domain '{registered_domain}'"
                            ),
                        )
                    )
                    break
            else:
                continue
            break  # Only fire once

    # 13. Typosquatting patterns: brand name with character substitution
    #     (paypa1, g00gle, FACEBOOK→fAcebook with 0/o swaps, etc.)
    if host:
        host_lower = host.lower().replace("-", "").replace(".", "")
        for brand, variants in TYPOSQUAT_PATTERNS:
            for variant in variants:
                if variant in host_lower and brand not in host_lower.replace(variant, ""):
                    findings.append(
                        Finding(
                            feature="typosquat",
                            weight=20,
                            detail=f"Possible typosquat of '{brand}': {host}",
                        )
                    )
                    break
            else:
                continue
            break  # Only fire once

    return findings
