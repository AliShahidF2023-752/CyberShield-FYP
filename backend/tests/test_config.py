"""Test configuration validation."""

import os

from app.core.config import Settings


def test_settings_defaults():
    """Settings load with defaults when no env vars set."""
    # Clear any env vars that might interfere
    for key in ["APP_NAME", "DEBUG", "DATABASE_URL", "REDIS_URL"]:
        os.environ.pop(key, None)

    settings = Settings(_env_file=None)  # ignore .env files for defaults test
    assert settings.app_name == "CyberShield"
    assert settings.debug is False
    assert settings.port == 8001


def test_settings_from_env(monkeypatch):
    """Settings load from environment variables."""
    monkeypatch.setenv("APP_NAME", "TestApp")
    monkeypatch.setenv("DEBUG", "true")
    monkeypatch.setenv("PORT", "9000")

    settings = Settings()
    assert settings.app_name == "TestApp"
    assert settings.debug is True
    assert settings.port == 9000
