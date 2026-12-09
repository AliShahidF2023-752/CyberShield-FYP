"""Unit tests for tracking token service (M8, UC-18)."""

import hashlib

from app.services.tracking import (
    build_tracking_link,
    generate_tracking_token,
    verify_tracking_token,
)


class TestGenerateTrackingToken:
    """Token generation properties."""

    def test_generates_unique_tokens(self):
        """Two calls produce different tokens."""
        t1, h1, p1 = generate_tracking_token()
        t2, h2, p2 = generate_tracking_token()
        assert t1 != t2
        assert h1 != h2

    def test_token_is_128_bit(self):
        """Token is 128-bit (16 bytes URL-safe encoded)."""
        token, _, _ = generate_tracking_token()
        # token_urlsafe(16) produces 22 chars
        assert len(token) == 22

    def test_hash_is_sha256(self):
        """Hash is SHA-256 hex digest of the raw token."""
        token, token_hash, _ = generate_tracking_token()
        expected = hashlib.sha256(token.encode()).hexdigest()
        assert token_hash == expected

    def test_prefix_is_first_8_of_hash(self):
        """Prefix is first 8 characters of the hash."""
        _, token_hash, prefix = generate_tracking_token()
        assert prefix == token_hash[:8]
        assert len(prefix) == 8


class TestBuildTrackingLink:
    """Link construction."""

    def test_link_format(self):
        link = build_tracking_link("abc123", "abcd1234", "cybershield.local")
        assert link == "https://cybershield.local/s/abcd1234.abc123"

    def test_link_contains_prefix_and_token(self):
        link = build_tracking_link("mytoken", "myprefix", "example.com")
        assert "myprefix.mytoken" in link

    def test_link_uses_https(self):
        link = build_tracking_link("t", "p", "domain.com")
        assert link.startswith("https://")


class TestVerifyTrackingToken:
    """Token verification."""

    def test_valid_token_verifies(self):
        token, token_hash, _ = generate_tracking_token()
        assert verify_tracking_token(token, token_hash) is True

    def test_wrong_token_fails(self):
        _, token_hash, _ = generate_tracking_token()
        assert verify_tracking_token("wrong-token", token_hash) is False

    def test_tampered_token_fails(self):
        token, token_hash, _ = generate_tracking_token()
        tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
        assert verify_tracking_token(tampered, token_hash) is False
