"""Unit tests for security primitives (M3).

Tests: Argon2id hashing, JWT create/decode, token hashing, IP hashing, role map.
"""

import uuid

import jwt
import pytest

from app.core.security import (
    ROLE_HOME_MAP,
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    get_role_home,
    hash_ip,
    hash_password,
    hash_token,
    verify_password,
)


class TestArgon2Hashing:
    """Argon2id password hashing (spec §6)."""

    def test_hash_and_verify(self):
        password = "SecurePass123!"
        hashed = hash_password(password)
        assert hashed.startswith("$argon2id$")
        assert verify_password(hashed, password)

    def test_verify_wrong_password(self):
        hashed = hash_password("correct-password")
        assert not verify_password(hashed, "wrong-password")

    def test_hash_is_salted(self):
        """Same password produces different hashes (salt randomness)."""
        h1 = hash_password("same-password")
        h2 = hash_password("same-password")
        assert h1 != h2

    def test_verify_invalid_hash(self):
        """Invalid hash returns False, does not raise."""
        assert not verify_password("not-a-valid-hash", "password")


class TestJWT:
    """JWT access token creation and validation (spec §6, M3 contract)."""

    def test_create_and_decode(self):
        user_id = uuid.uuid4()
        company_id = uuid.uuid4()
        dept_id = uuid.uuid4()

        token = create_access_token(
            user_id=user_id,
            role="company_admin",
            company_id=company_id,
            department_id=dept_id,
            team_scope=False,
        )

        claims = decode_access_token(token)
        assert claims["sub"] == str(user_id)
        assert claims["role"] == "company_admin"
        assert claims["company_id"] == str(company_id)
        assert claims["department_id"] == str(dept_id)
        assert claims["team_scope"] is False
        assert "exp" in claims
        assert "iat" in claims
        assert "jti" in claims

    def test_decode_tampered_token(self):
        """Tampered token raises jwt.PyJWTError."""
        token = create_access_token(
            user_id=uuid.uuid4(),
            role="team_manager",
            company_id=uuid.uuid4(),
        )
        # Tamper with the token
        tampered = token[:-5] + "xxxxx"
        with pytest.raises(jwt.PyJWTError):
            decode_access_token(tampered)

    def test_decode_expired_token(self, monkeypatch):
        """Expired token raises jwt.ExpiredSignatureError."""
        # Create a token that expires immediately
        import app.core.security as sec

        class FakeSettings:
            secret_key = "test"
            access_token_expire_minutes = -1  # already expired

        monkeypatch.setattr(sec, "get_settings", lambda: FakeSettings())

        token = sec.create_access_token(
            user_id=uuid.uuid4(),
            role="team_manager",
            company_id=uuid.uuid4(),
        )
        with pytest.raises(jwt.ExpiredSignatureError):
            sec.decode_access_token(token)


class TestRefreshTokens:
    """Refresh token generation and hashing (spec §6: tokens stored hashed)."""

    def test_generate_refresh_token_length(self):
        """128-bit token = 32 hex chars."""
        token = generate_refresh_token()
        assert len(token) == 32
        assert all(c in "0123456789abcdef" for c in token)

    def test_generate_refresh_token_unique(self):
        """Two generated tokens are different."""
        t1 = generate_refresh_token()
        t2 = generate_refresh_token()
        assert t1 != t2

    def test_hash_token_deterministic(self):
        """SHA-256 hash is deterministic."""
        token = "test-token-12345"
        h1 = hash_token(token)
        h2 = hash_token(token)
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex


class TestIPHashing:
    """Salted IP hashing (spec §2 rule 6: no raw IPs)."""

    def test_hash_ip_deterministic(self):
        """Same IP produces same hash."""
        ip = "192.168.1.1"
        h1 = hash_ip(ip)
        h2 = hash_ip(ip)
        assert h1 == h2

    def test_hash_ip_different_ips(self):
        """Different IPs produce different hashes."""
        h1 = hash_ip("192.168.1.1")
        h2 = hash_ip("192.168.1.2")
        assert h1 != h2

    def test_hash_ip_not_reversible(self):
        """Hash does not contain the IP."""
        ip = "10.0.0.1"
        hashed = hash_ip(ip)
        assert ip not in hashed


class TestRoleHomeMap:
    """Role-based redirect map (UC-01 step 5)."""

    def test_all_roles_have_home(self):
        """Every role in the enum has a dashboard path."""
        expected_roles = [
            "company_admin",
            "department_manager",
            "team_manager",
            "employee",
            "super_admin",
        ]
        for role in expected_roles:
            assert role in ROLE_HOME_MAP
            assert ROLE_HOME_MAP[role].startswith("/")

    def test_get_role_home_known(self):
        assert get_role_home("company_admin") == "/admin/dashboard"
        assert get_role_home("team_manager") == "/team/dashboard"

    def test_get_role_home_unknown(self):
        """Unknown role returns root path."""
        assert get_role_home("unknown_role") == "/"
