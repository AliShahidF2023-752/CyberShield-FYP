"""SSRF guard (M12, US-35 AC1-2).

Resolve host → check every resolved IP against private/loopback/link-local/
multicast ranges. Fetch with httpx following ≤5 redirects, re-validating
each redirect's IP. 10s timeout, 2MB cap, no cookies, GET only.
On any violation → abort + record limitation.
"""

from __future__ import annotations

import ipaddress
import logging
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

logger = logging.getLogger(__name__)

# Spec constants
MAX_REDIRECTS = 5
TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 2 * 1024 * 1024  # 2 MB


@dataclass
class SSRFCheckResult:
    """Result of an SSRF safety check."""

    safe: bool
    reason: str | None = None
    resolved_ips: list[str] | None = None


def is_private_ip(ip_str: str) -> bool:
    """Check if an IP string is private/loopback/link-local/multicast/reserved."""
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True  # Can't parse → treat as unsafe

    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved


def check_host_safety(host: str) -> SSRFCheckResult:
    """
    Resolve host and check all resolved IPs against private ranges.

    Uses socket.getaddrinfo for resolution (synchronous, but we're in
    an async context — this is acceptable for the guard since it's
    called before any fetch).
    """
    import socket

    try:
        results = socket.getaddrinfo(host, None, socket.AF_INET)
    except socket.gaierror as e:
        return SSRFCheckResult(safe=False, reason=f"DNS resolution failed: {e}")

    if not results:
        return SSRFCheckResult(safe=False, reason="No DNS results")

    ips = list({str(r[4][0]) for r in results})

    for ip in ips:
        if is_private_ip(ip):
            return SSRFCheckResult(
                safe=False,
                reason=f"Host resolves to private/reserved IP: {ip}",
                resolved_ips=ips,
            )

    return SSRFCheckResult(safe=True, resolved_ips=ips)


async def safe_fetch(url: str) -> tuple[bytes | None, str | None]:
    """
    Fetch a URL with SSRF protection.

    - Follows ≤5 redirects, re-validating each redirect's IP
    - 10s timeout
    - 2MB response cap (stream + count)
    - No cookies
    - GET only

    Returns (body_bytes, error_reason). body is None on error.
    """
    current_url = url

    async with httpx.AsyncClient(
        timeout=httpx.Timeout(TIMEOUT_SECONDS),
        follow_redirects=False,
        cookies=None,
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            parts = urlsplit(current_url)
            host = parts.hostname
            if not host:
                return None, "No hostname in URL"

            # SSRF check on every hop
            safety = check_host_safety(host)
            if not safety.safe:
                return None, safety.reason

            try:
                async with client.stream("GET", current_url) as response:
                    # Check content-length header first
                    content_length = response.headers.get("content-length")
                    if content_length and int(content_length) > MAX_RESPONSE_BYTES:
                        return None, f"Response exceeds {MAX_RESPONSE_BYTES} bytes"

                    # Stream with cap
                    body = bytearray()
                    async for chunk in response.aiter_bytes(8192):
                        body.extend(chunk)
                        if len(body) > MAX_RESPONSE_BYTES:
                            return None, f"Response exceeds {MAX_RESPONSE_BYTES} bytes"

                    # Check for redirect
                    if response.status_code in (301, 302, 303, 307, 308):
                        location = response.headers.get("location")
                        if not location:
                            return None, "Redirect without Location header"

                        # Resolve relative redirects
                        from urllib.parse import urljoin

                        current_url = urljoin(current_url, location)
                        continue

                    # Final response
                    return bytes(body), None

            except httpx.TimeoutException:
                return None, f"Request timed out after {TIMEOUT_SECONDS}s"
            except httpx.RequestError as e:
                return None, f"Request failed: {e}"

    return None, f"Exceeded {MAX_REDIRECTS} redirects"
