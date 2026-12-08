"""Campaign template model — phishing-training email templates."""

import enum
import uuid

from sqlalchemy import Boolean, Enum, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.common import Base, TenantMixin, TimestampMixin, UUIDPrimaryKeyMixin


class ScenarioType(str, enum.Enum):
    CREDENTIAL_HARVEST = "credential_harvest"
    MALICIOUS_LINK = "malicious_link"
    INERT_ATTACHMENT = "inert_attachment"
    QR_CODE = "qr_code"
    BUSINESS_EMAIL_COMPROMISE = "business_email_compromise"
    BANKING_SCAM = "banking_scam"
    OTP_SCAM = "otp_scam"
    SOCIAL_MEDIA_SCAM = "social_media_scam"


class ApprovalStatus(str, enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    ARCHIVED = "archived"


class CampaignTemplate(Base, UUIDPrimaryKeyMixin, TenantMixin, TimestampMixin):
    """Phishing-training email templates (AI-generated or fallback)."""

    __tablename__ = "campaign_templates"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    scenario_type: Mapped[ScenarioType] = mapped_column(
        Enum(ScenarioType, name="scenario_type"), nullable=False
    )
    attack_vector: Mapped[str | None] = mapped_column(String(120))
    difficulty: Mapped[int] = mapped_column(SmallInteger, default=3)  # 1-5
    subject: Mapped[str] = mapped_column(String(120), nullable=False)
    body_html: Mapped[str] = mapped_column(Text, nullable=False)
    body_text: Mapped[str | None] = mapped_column(Text)
    display_link_text: Mapped[str | None] = mapped_column(String(120))
    red_flags_json: Mapped[list] = mapped_column(JSONB, default=list)
    weakness_tags_json: Mapped[list] = mapped_column(JSONB, default=list)
    educational_summary: Mapped[str | None] = mapped_column(Text)
    llm_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    prompt_version: Mapped[str | None] = mapped_column(String(40))
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        Enum(ApprovalStatus, name="approval_status"), default=ApprovalStatus.DRAFT
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
