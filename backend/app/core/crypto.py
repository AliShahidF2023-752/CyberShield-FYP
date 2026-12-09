"""AES-256-GCM encryption for original URLs (M12, spec rule 6).

Key from env URL_ENCRYPTION_KEY (32 bytes, base64 or hex).
Never store raw URLs — only encrypted + hash.
"""

from __future__ import annotations

import base64
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class CryptoError(ValueError):
    """Raised on crypto operations failure."""


def _load_key() -> bytes:
    """Load the 32-byte encryption key.

    Prefers the Settings singleton (which loads the .env file via
    pydantic-settings); falls back to the raw process environment for
    scripts and tests that export URL_ENCRYPTION_KEY directly.
    """
    key_b64 = ""
    try:
        from app.core.config import get_settings

        key_b64 = get_settings().url_encryption_key
    except Exception:  # pragma: no cover — settings import should never fail
        key_b64 = ""
    if not key_b64:
        key_b64 = os.environ.get("URL_ENCRYPTION_KEY", "")
    if not key_b64:
        raise CryptoError("URL_ENCRYPTION_KEY not set in environment")

    try:
        key = base64.b64decode(key_b64)
    except Exception as e:
        raise CryptoError(f"URL_ENCRYPTION_KEY is not valid base64: {e}") from e

    if len(key) != 32:
        raise CryptoError(f"URL_ENCRYPTION_KEY must be 32 bytes, got {len(key)}")

    return key


def encrypt_url(plaintext: str) -> bytes:
    """
    Encrypt a URL with AES-256-GCM.

    Returns: nonce (12 bytes) || ciphertext || tag (16 bytes)
    """
    key = _load_key()
    aesgcm = AESGCM(key)
    nonce = os.urandom(12)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)
    return nonce + ciphertext


def decrypt_url(encrypted: bytes) -> str:
    """
    Decrypt a URL encrypted by encrypt_url().

    Raises CryptoError on wrong key or tampered data.
    """
    key = _load_key()
    aesgcm = AESGCM(key)

    if len(encrypted) < 28:  # 12 nonce + 16 tag minimum
        raise CryptoError("Encrypted data too short")

    nonce = encrypted[:12]
    ciphertext = encrypted[12:]

    try:
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
    except Exception as e:
        raise CryptoError(f"Decryption failed (wrong key or tampered data): {e}") from e

    return plaintext.decode("utf-8")


def generate_key() -> str:
    """Generate a new 32-byte key, base64-encoded (for setup scripts)."""
    return base64.b64encode(os.urandom(32)).decode("ascii")
