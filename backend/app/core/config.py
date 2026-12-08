"""Application settings from environment variables."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralised application settings."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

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

    # Security (placeholders — filled in M3)
    secret_key: str = Field(default="dev-secret-key-change-in-prod", alias="SECRET_KEY")
    access_token_expire_minutes: int = Field(default=15, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(default=7, alias="REFRESH_TOKEN_EXPIRE_DAYS")

    # Local LLM (placeholder — filled in M7)
    llm_base_url: str = Field(default="http://localhost:1230/v1", alias="LLM_BASE_URL")
    llm_api_key: str = Field(default="local", alias="LLM_API_KEY")
    llm_model: str = Field(default="qwen3.6-35b-a3b", alias="LLM_MODEL")

    # Mail (placeholder — filled in M6)
    smtp_host: str = Field(default="localhost", alias="SMTP_HOST")
    smtp_port: int = Field(default=1025, alias="SMTP_PORT")  # Mailpit default
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")


def get_settings() -> Settings:
    """Get application settings (singleton pattern)."""
    return Settings()
