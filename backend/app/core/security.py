"""Security primitives: Argon2id hashing, JWT create/decode, salted IP hashing.

Spec §6: Argon2id, JWT access 15 min, tokens stored hashed, no raw IPs.
"""

import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

# ---------------------------------------------------------------------------
# Argon2id password hashing
# ---------------------------------------------------------------------------

_ph: PasswordHasher | None = None


def _get_hasher() -> PasswordHasher:
    global _ph
    if _ph is None:
        s = get_settings()
        _ph = PasswordHasher(
            memory_cost=s.argon2_memory_cost,
            time_cost=s.argon2_time_cost,
            parallelism=s.argon2_parallelism,
        )
    return _ph


def hash_password(password: str) -> str:
    """Hash a password with Argon2id (spec §6)."""
    return _get_hasher().hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a password against its Argon2id hash. Returns False on mismatch."""
    try:
        return _get_hasher().verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:
        return False


# ---------------------------------------------------------------------------
# JWT access tokens (HS256, 15-minute expiry)
# ---------------------------------------------------------------------------

_JWT_ALGORITHM = "HS256"


def create_access_token(
    *,
    user_id: uuid.UUID,
    role: str,
    company_id: uuid.UUID,
    department_id: uuid.UUID | None = None,
    team_scope: bool = False,
    ctx: str = "org",
    membership_id: uuid.UUID | None = None,
) -> str:
    """Create a signed JWT access token with tenant + role claims (spec §6, M3 contract).

    N1 adds context claims: ``ctx`` ("personal" | "org"), ``company_id`` is
    null/zero-uuid in personal context, and ``membership_id`` ties the token to
    a specific membership. Defaults keep the old org-context behaviour so
    existing callers and tests are unaffected.
    """
    s = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "role": role,
        "company_id": str(company_id),
        "department_id": str(department_id) if department_id else None,
        "team_scope": team_scope,
        "ctx": ctx,
        "membership_id": str(membership_id) if membership_id else None,
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_expire_minutes),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, s.secret_key, algorithm=_JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode and verify a JWT access token. Raises jwt.PyJWTError on failure."""
    s = get_settings()
    result: dict[str, Any] = jwt.decode(token, s.secret_key, algorithms=[_JWT_ALGORITHM])
    return result


# ---------------------------------------------------------------------------
# Refresh tokens (128-bit random, stored as SHA-256 hash)
# ---------------------------------------------------------------------------


def generate_refresh_token() -> str:
    """Generate a 128-bit random refresh token (hex string, 32 chars)."""
    return secrets.token_hex(16)  # 128 bits


def hash_token(token: str) -> str:
    """SHA-256 hash of a token (spec §6: tokens stored hashed)."""
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Salted IP hashing (spec §2 rule 6: no raw IPs)
# ---------------------------------------------------------------------------


def hash_ip(ip: str) -> str:
    """HMAC-SHA256 of an IP address with the configured salt."""
    s = get_settings()
    return hmac.new(s.ip_hash_salt.encode(), ip.encode(), hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# Role redirect map (UC-01: role-based redirect to own dashboard)
# ---------------------------------------------------------------------------

ROLE_HOME_MAP: dict[str, str] = {
    "company_admin": "/admin/dashboard",
    "department_manager": "/department/dashboard",
    "team_manager": "/team/dashboard",
    "employee": "/my/dashboard",
    "super_admin": "/platform/dashboard",
}


def get_role_home(role: str) -> str:
    """Return the dashboard path for a role (UC-01 step 5)."""
    return ROLE_HOME_MAP.get(role, "/")
