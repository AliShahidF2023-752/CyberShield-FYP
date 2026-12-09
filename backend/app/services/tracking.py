"""Tracking token service (M8, UC-18).

Per-recipient 128-bit tokens: store SHA-256 hash + 8-char lookup prefix.
Raw token NEVER stored (spec §2 rule 6). Link format: /s/{prefix}.{token}
"""

from __future__ import annotations

import hashlib
import secrets


def generate_tracking_token() -> tuple[str, str, str]:
    """
    Generate a per-recipient tracking token.

    Returns (raw_token, token_hash, prefix):
    - raw_token: 128-bit URL-safe token (sent in email link ONLY, never stored)
    - token_hash: SHA-256 hex digest (stored in DB)
    - prefix: first 8 chars of the hash (lookup index, stored in DB)
    """
    raw_token = secrets.token_urlsafe(16)  # 128 bits
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    prefix = token_hash[:8]
    return raw_token, token_hash, prefix


def build_tracking_link(
    raw_token: str, prefix: str, platform_domain: str, scheme: str = "https"
) -> str:
    """
    Build the tracking link embedded in the simulation email.

    Format: {scheme}://{platform_domain}/s/{prefix}.{token}
    """
    return f"{scheme}://{platform_domain}/s/{prefix}.{raw_token}"


def verify_tracking_token(raw_token: str, stored_hash: str) -> bool:
    """
    Verify a presented token against the stored hash (constant-time compare).
    """
    computed = hashlib.sha256(raw_token.encode()).hexdigest()
    return secrets.compare_digest(computed, stored_hash)
