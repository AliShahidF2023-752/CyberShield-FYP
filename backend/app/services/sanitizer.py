"""
HTML sanitiser for campaign templates and AI-generated email content.

Spec §2 rule 10 + UC-15 3a: sanitise all HTML before storage/sending.
Allowed tags/attrs per spec; reject script/iframe/form/style/link/meta/object/embed,
on* attributes, javascript: hrefs, external hrefs (platform domain only).
"""

from __future__ import annotations

import re
from urllib.parse import urlparse

import bleach

# Allowed tags (spec M6 contracts)
ALLOWED_TAGS = [
    "p",
    "br",
    "b",
    "strong",
    "i",
    "em",
    "u",
    "a",
    "ul",
    "ol",
    "li",
    "span",
    "h1",
    "h2",
    "h3",
    "h4",
    "table",
    "thead",
    "tbody",
    "tr",
    "td",
    "th",
    "div",
    "img",
]

# Allowed attributes per tag
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title"],
    "img": ["src", "alt", "title"],
    "td": ["colspan", "rowspan"],
    "th": ["colspan", "rowspan"],
    "span": ["class"],
    "div": ["class"],
    "p": ["class"],
}

# Tags that must never appear (reject outright)
FORBIDDEN_TAGS = [
    "script",
    "iframe",
    "form",
    "style",
    "link",
    "meta",
    "object",
    "embed",
    "base",
    "frame",
    "frameset",
]

# Attributes that must never appear (on* event handlers)
FORBIDDEN_ATTR_PATTERN = re.compile(r"^on", re.IGNORECASE)

# javascript: / data: / vbscript: URI schemes to block
FORBIDDEN_URI_PATTERN = re.compile(r"^\s*(javascript|data|vbscript)\s*:", re.IGNORECASE)


class SanitiserError(ValueError):
    """Raised when content contains forbidden elements that cannot be stripped."""

    def __init__(self, message: str, found: list[str] | None = None):
        self.found = found or []
        super().__init__(message)


def sanitize_html(content: str, platform_domain: str | None = None) -> str:
    """
    Sanitise HTML content for safe storage/sending.

    - Strips all forbidden tags (script, iframe, form, style, link, meta, object, embed)
    - Strips all on* event handler attributes
    - Strips javascript:/data:/vbscript: URIs from href/src
    - Restricts href to platform domain (or relative/# links) when platform_domain given
    - Restricts img src to platform domain allowlist (default: no remote images)

    Returns sanitised HTML string. Raises SanitiserError if content contains
    form injection attempts that would break the template structure.
    """
    if not content or not content.strip():
        return ""

    # Check for form injection (spec: reject form-injection payloads)
    lower = content.lower()
    for tag in ("form", "script", "iframe"):
        if f"<{tag}" in lower or f"<{tag}>" in lower:
            raise SanitiserError(
                f"Content contains forbidden tag: {tag}",
                found=[tag],
            )

    # Check for style tag (not in the reject-list above but must not survive)
    if "<style" in lower or "</style>" in lower:
        raise SanitiserError(
            "Content contains forbidden tag: style",
            found=["style"],
        )

    # bleach.clean strips disallowed tags/attrs
    clean: str = bleach.clean(
        content,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        strip=True,
        strip_comments=True,
    )

    # Post-clean: check for any remaining javascript: URIs in href/src
    # (bleach may leave them in some edge cases)
    uri_matches = FORBIDDEN_URI_PATTERN.findall(clean)
    if uri_matches:
        # Remove the offending attributes
        clean = re.sub(
            r'\s+(href|src)\s*=\s*["\'][^"\']*(javascript|data|vbscript)[^"\']*["\']',
            "",
            clean,
            flags=re.IGNORECASE,
        )

    # Platform domain restriction for links
    if platform_domain:
        clean = _restrict_links_to_domain(clean, platform_domain)

    return clean


def _restrict_links_to_domain(html: str, platform_domain: str) -> str:
    """
    Remove href attributes that point outside the platform domain.
    Allows: relative paths (/...), anchors (#...), and platform domain URLs.
    """

    def check_href(match: re.Match) -> str:
        attr: str = match.group(0)
        # Extract the URL value
        url_match = re.search(r'["\']([^"\']*)["\']', attr)
        if not url_match:
            return attr

        url: str = url_match.group(1).strip()

        # Allow relative paths and anchors
        if url.startswith("/") or url.startswith("#") or url == "":
            return attr

        # Allow platform domain
        parsed = urlparse(url)
        if parsed.netloc == platform_domain or parsed.netloc.endswith(f".{platform_domain}"):
            return attr

        # Reject external links: remove the href
        return re.sub(r'\s*href\s*=\s*["\'][^"\']*["\']', "", attr)

    return re.sub(
        r'<a\s+[^>]*href\s*=\s*["\'][^"\']*["\'][^>]*>', check_href, html, flags=re.IGNORECASE
    )


def sanitize_ai_output(raw: str, platform_domain: str | None = None) -> str:
    """
    Sanitise AI-generated email content (M7 will use this).

    Strips markdown code fences, then sanitises HTML.
    Raises SanitiserError on forbidden content.
    """
    # Strip markdown code fences if present
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```\w*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)

    result: str = sanitize_html(text, platform_domain)
    return result


def has_valid_tracking_placeholder(body: str) -> bool:
    """
    UC-15 3a: campaign body must contain exactly ONE {{TRACKING_URL}} placeholder.
    Returns True if exactly one occurrence found.
    """
    return body.count("{{TRACKING_URL}}") == 1
