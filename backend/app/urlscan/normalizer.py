"""URL normalisation (M12, US-34 AC2).

Unicode → IDNA/punycode, strip fragments, lowercase scheme/host.
Reject non-http(s), private/loopback/link-local IPs and hostnames.
"""

from __future__ import annotations

import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit

# Max URL length (spec: >2048 → reject)
MAX_URL_LENGTH = 2048

# Hostname that looks like an IP but is private/loopback/link-local
_PRIVATE_HOST_PATTERNS = [
    re.compile(r"^localhost$", re.IGNORECASE),
    re.compile(r"^.*\.local$", re.IGNORECASE),
    re.compile(r"^.*\.internal$", re.IGNORECASE),
    re.compile(r"^.*\.lan$", re.IGNORECASE),
]


class UrlNormalisationError(ValueError):
    """Raised when a URL cannot be normalised or is rejected."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def normalize_url(raw_url: str) -> str:
    """
    Normalise a URL for analysis and storage.

    Steps:
    1. Length check (>2048 → reject)
    2. Unicode NFKC normalisation
    3. Scheme must be http/https (else reject)
    4. Host lowercased; IDNA/punycode encoded
    5. Fragment stripped
    6. Private/loopback/link-local IP/host rejected

    Returns the normalised URL string.
    Raises UrlNormalisationError with a reason on rejection.
    """
    if not raw_url or not raw_url.strip():
        raise UrlNormalisationError("Empty URL")

    url = raw_url.strip()

    # 1. Length check
    if len(url) > MAX_URL_LENGTH:
        raise UrlNormalisationError(f"URL exceeds {MAX_URL_LENGTH} characters")

    # 2. Unicode normalisation
    url = unicodedata.normalize("NFKC", url)

    # 3. Parse
    try:
        parts = urlsplit(url)
    except ValueError as e:
        raise UrlNormalisationError(f"Malformed URL: {e}") from e

    # 4. Scheme check
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise UrlNormalisationError(f"Scheme '{scheme}' not allowed (http/https only)")

    # 5. Host extraction + checks
    host = parts.hostname
    if not host:
        raise UrlNormalisationError("No hostname in URL")

    host = host.lower()

    # 6. Private/loopback hostname patterns
    for pattern in _PRIVATE_HOST_PATTERNS:
        if pattern.match(host):
            raise UrlNormalisationError(f"Private/loopback hostname rejected: {host}")

    # 7. IP address checks
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None  # Not an IP — it's a hostname

    if ip is not None:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast:
            raise UrlNormalisationError(f"Private/reserved IP rejected: {host}")
        if ip.is_reserved:
            raise UrlNormalisationError(f"Reserved IP rejected: {host}")

    # 8. IDNA encode host (punycode for unicode)
    try:
        host_encoded = host.encode("idna").decode("ascii")
    except (UnicodeError, UnicodeDecodeError):
        # Fallback: keep as-is if IDNA fails
        host_encoded = host

    # 9. Rebuild normalised URL (strip fragment, lowercase scheme/host)
    port_part = f":{parts.port}" if parts.port else ""
    path = parts.path or ""
    query = f"?{parts.query}" if parts.query else ""
    # Fragment intentionally dropped

    return f"{scheme}://{host_encoded}{port_part}{path}{query}"
