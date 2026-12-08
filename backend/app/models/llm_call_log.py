"""LLM call log model — telemetry for each local-model call."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, UUIDPrimaryKeyMixin


class LLMCallLog(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Telemetry for each local-model call. Append-only."""

    __tablename__ = "llm_call_logs"

    feature: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False)
    error_code: Mapped[str | None] = mapped_column(String(120))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
