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


def _parse_non_decimal_ip(host: str) -> ipaddress.IPv4Address | None:
    """Parse hex/octal/short-form IPv4 literals (0x7f.0.0.1, 2130706433,
    0177.0.0.1, 127.1). These all mean 127.0.0.1, but ``ipaddress`` only
    accepts dotted-decimal — without this, a safe_fetch would resolve them
    to loopback and hit internal services."""
    parts = host.split(".")
    if not (1 <= len(parts) <= 4) or not all(p.isalnum() for p in parts):
        return None
    try:
        nums: list[int] = []
        for p in parts:
            if p.lower().startswith("0x"):
                nums.append(int(p, 16))
            elif len(p) > 1 and p.startswith("0") and p.isdigit():
                nums.append(int(p, 8))
            elif p.isdigit():
                nums.append(int(p, 10))
            else:
                return None
    except ValueError:
        return None
    # Expand to 4 octets: last part fills remaining bytes.
    if len(nums) == 1:
        value = nums[0]
        if value > 0xFFFFFFFF:
            return None
        return ipaddress.IPv4Address(value)
    if len(nums) == 2:
        hi, lo = nums
        if hi > 255 or lo > 0xFFFFFF:
            return None
        return ipaddress.IPv4Address((hi << 24) | lo)
    if len(nums) == 3:
        a, b, c = nums
        if a > 255 or b > 255 or c > 0xFFFF:
            return None
        return ipaddress.IPv4Address((a << 24) | (b << 16) | c)
    if any(n > 255 for n in nums):
        return None
    return ipaddress.IPv4Address(".".join(str(n) for n in nums))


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
        ip = None  # Not a dotted-decimal IP — try non-decimal forms next

    if ip is None:
        # Hex/octal/short-form IPv4 literals (0x7f.0.0.1, 2130706433, 127.1)
        # are still IPs — parse them so loopback/private ones are rejected.
        ip = _parse_non_decimal_ip(host)
        if ip is not None:
            host = str(ip)  # canonical dotted-decimal form for the rebuilt URL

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
