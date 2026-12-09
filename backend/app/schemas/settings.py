"""Settings schemas (M15) — pydantic validation for US-08 AC2."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class SettingsUpdate(BaseModel):
    """Partial update of company settings (all fields optional)."""

    timezone: str | None = Field(default=None, max_length=64)
    retention_days: int | None = Field(default=None, ge=30, le=2555)
    risk_thresholds: dict | None = None
    approval_policy: dict | None = None
    frequency_limits: dict | None = None
    approved_domains: list[str] | None = None
    extension_policy: dict | None = None
    feature_flags: dict | None = None
    change_reason: str | None = Field(default=None, max_length=500)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str | None) -> str | None:
        if v is not None:
            # Basic IANA timezone check
            import zoneinfo

            try:
                zoneinfo.ZoneInfo(v)
            except (ValueError, zoneinfo.ZoneInfoNotFoundError) as err:
                raise ValueError(f"Invalid timezone: {v}") from err
        return v

    @field_validator("approved_domains")
    @classmethod
    def validate_domains(cls, v: list[str] | None) -> list[str] | None:
        if v is not None:
            for domain in v:
                if not domain or " " in domain or "/" in domain:
                    raise ValueError(f"Invalid domain: {domain}")
        return v


class SettingsResponse(BaseModel):
    """Settings response (current version)."""

    id: uuid.UUID
    company_id: uuid.UUID
    version: int
    timezone: str
    retention_days: int
    risk_thresholds: dict
    approval_policy: dict
    frequency_limits: dict
    approved_domains: list
    extension_policy: dict
    feature_flags: dict
    changed_at: datetime | None
    change_reason: str | None

    model_config = {"from_attributes": True}
