"""Application settings from environment variables."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralised application settings."""

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    # App
    app_name: str = Field(default="CyberShield", alias="APP_NAME")
    debug: bool = Field(default=False, alias="DEBUG")
    api_v1_prefix: str = Field(default="/api/v1", alias="API_V1_PREFIX")
    port: int = Field(default=8001, alias="PORT")

    # Database
    database_url: str = Field(
        default="postgresql+asyncpg://localhost:5432/cybershield", alias="DATABASE_URL"
    )
    database_url_test: str | None = Field(default=None, alias="DATABASE_URL_TEST")

    # Redis
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    # Celery eager mode (native no-Docker install: no worker, tasks run inline)
    celery_eager: bool = Field(default=False, alias="CELERY_EAGER")

    # Security
    # Long enough for HS256's minimum recommendation. Production deployments
    # must still override this with a unique secret via SECRET_KEY.
    secret_key: str = Field(
        default="dev-only-secret-key-change-this-before-production-32-bytes-minimum",
        alias="SECRET_KEY",
    )
    access_token_expire_minutes: int = Field(default=15, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")
    # Argon2id parameters (spec §6): memory 64 MB, parallelism 1, time cost 2
    argon2_memory_cost: int = Field(default=65536, alias="ARGON2_MEMORY_COST")  # 64 MB in KiB
    argon2_time_cost: int = Field(default=2, alias="ARGON2_TIME_COST")
    argon2_parallelism: int = Field(default=1, alias="ARGON2_PARALLELISM")
    # Lockout (spec §6): 5 failures / 15 min
    lockout_threshold: int = Field(default=5, alias="LOCKOUT_THRESHOLD")
    lockout_window_minutes: int = Field(default=15, alias="LOCKOUT_WINDOW_MINUTES")
    # Salt for IP hashing (spec §2 rule 6)
    ip_hash_salt: str = Field(default="change-in-prod-ip-salt", alias="IP_HASH_SALT")

    # Local LLM (placeholder — filled in M7)
    llm_base_url: str = Field(default="http://localhost:1230/v1", alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="local", alias="LLM_API_KEY")
    llm_model: str = Field(default="qwen3.6-35b-a3b", alias="LLM_MODEL")
    # Provider selection (N6): "openai_compatible" (default) or "ollama"
    llm_provider: str = Field(default="openai_compatible", alias="LLM_PROVIDER")

    # Ollama native provider (N6 — Part 6.6): /api/chat with JSON schema in
    # `format`, /api/embed. Optional at runtime; never blocks the app when down.
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama3", alias="OLLAMA_MODEL")
    ollama_embed_model: str = Field(default="nomic-embed-text", alias="OLLAMA_EMBED_MODEL")

    # Local embedding endpoint (M14 RAG — nomic-embed-text, 768-d)
    embedding_base_url: str = Field(default="http://localhost:1231/v1", alias="EMBEDDING_BASE_URL")
    embedding_model: str = Field(default="nomic-embed-text", alias="EMBEDDING_MODEL")

    # Mail (placeholder — filled in M6)
    smtp_host: str = Field(default="localhost", alias="SMTP_HOST")
    smtp_port: int = Field(default=1025, alias="SMTP_PORT")  # Mailpit default
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_use_tls: bool = Field(default=False, alias="SMTP_USE_TLS")
    smtp_start_tls: bool = Field(default=False, alias="SMTP_START_TLS")
    smtp_from: str = Field(default="CyberShield <noreply@cybershield.local>", alias="SMTP_FROM")

    # Platform domain (for tracking links — spec §2 rule 10)
    platform_domain: str = Field(default="localhost:8001", alias="PLATFORM_DOMAIN")

    # Scheme for platform links. https in production (TLS terminated at the
    # proxy); http for the native no-Docker dev install (plain uvicorn).
    platform_scheme: str = Field(default="https", alias="PLATFORM_SCHEME")

    # Frontend base URL (for password-reset links)
    frontend_url: str = Field(default="http://localhost:5173", alias="FRONTEND_URL")

    # AES-256-GCM key for encrypting scanned URLs at rest (spec rule 6).
    # 32 bytes, base64-encoded. Read by app.core.crypto.
    url_encryption_key: str = Field(default="", alias="URL_ENCRYPTION_KEY")

    # Rate limiting (slowapi). In production keep the defaults; set
    # RATE_LIMIT_ENABLED=false ONLY for automated E2E runs where the test
    # harness performs many logins from one IP and would otherwise 429.
    # This is a test-harness escape hatch, not a product weakening — the
    # limiter is still constructed and enforced when enabled (the default).
    rate_limit_enabled: bool = Field(default=True, alias="RATE_LIMIT_ENABLED")


def get_settings() -> Settings:
    """Get application settings (singleton pattern)."""
    return Settings()
