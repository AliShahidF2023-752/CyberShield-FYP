"""Local allow/deny lists + reputation (M12).

Local lists only — no live external calls from user requests (spec 3A).
Blocklist cache refreshed by Beat job, never called live.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

# Data directory
DATA_DIR = Path(__file__).parent.parent.parent / "data" / "url_lists"


def load_list(name: str) -> set[str]:
    """Load a URL list (allow.txt or deny.txt) from data directory."""
    path = DATA_DIR / f"{name}.txt"
    if not path.exists():
        return set()
    lines = path.read_text(encoding="utf-8").strip().split("\n")
    return {line.strip().lower() for line in lines if line.strip() and not line.startswith("#")}


def check_reputation(normalized_url: str, host: str) -> tuple[str | None, str | None]:
    """
    Check URL against local allow/deny lists.

    Returns (list_name, reason) if matched, (None, None) otherwise.
    """
    allow = load_list("allow")
    deny = load_list("deny")

    # Check full URL first, then host
    if normalized_url.lower() in allow:
        return ("allow", f"URL in allow list: {normalized_url}")
    if host.lower() in allow:
        return ("allow", f"Host in allow list: {host}")

    if normalized_url.lower() in deny:
        return ("deny", f"URL in deny list: {normalized_url}")
    if host.lower() in deny:
        return ("deny", f"Host in deny list: {host}")

    return (None, None)


def url_hash(normalized_url: str) -> str:
    """SHA-256 hash of the normalised URL (for prior-scan lookup)."""
    return hashlib.sha256(normalized_url.encode()).hexdigest()
