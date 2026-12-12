"""N12 — Platform Administration Portal (Part 6.7).

Adds platform_plans, platform_subscriptions (STUB, no payments),
platform_ai_config, platform_security_settings, and content_review_items.
Reversible. Enum labels UPPERCASE to match the Python enum .name storage convention
(DECISIONS.md #15).

Revision ID: nb2c7d0e3f8a
Revises: na1b5c9d2e7f
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "nb2c7d0e3f8a"
down_revision = "na1b5c9d2e7f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    plan_tier = postgresql.ENUM("FREE", "STARTER", "PROFESSIONAL", "ENTERPRISE", name="plan_tier")
    subscription_status = postgresql.ENUM(
        "ACTIVE", "CANCELLED", "PAST_DUE", "TRIAL", name="subscription_status"
    )
    review_item_type = postgresql.ENUM(
        "COURSE", "LESSON", "PATH", "QUESTION", "SCENARIO", "PLAYBOOK", name="review_item_type"
    )
    review_status = postgresql.ENUM(
        "PENDING", "APPROVED", "CHANGES_REQUESTED", "REJECTED", name="review_status"
    )

    # --- platform_plans (STUB) ------------------------------------------
    op.create_table(
        "platform_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tier", plan_tier, nullable=False, unique=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("price_per_seat", sa.Integer, nullable=False, server_default="0"),
        sa.Column("max_members", sa.Integer, nullable=True),
        sa.Column("features_json", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # --- platform_subscriptions (STUB) ----------------------------------
    op.create_table(
        "platform_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "company_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("platform_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", subscription_status, nullable=False, server_default="TRIAL"),
        sa.Column("seats", sa.Integer, nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", name="uq_subscription_company"),
    )
    op.create_index("ix_platform_subscriptions_company_id", "platform_subscriptions", ["company_id"])

    # --- platform_ai_config ---------------------------------------------
    op.create_table(
        "platform_ai_config",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("provider", sa.String(40), nullable=False, server_default="ollama"),
        sa.Column("base_url", sa.String(300), nullable=False, server_default="http://localhost:11434"),
        sa.Column("chat_model", sa.String(120), nullable=False, server_default="llama3.1"),
        sa.Column("embed_model", sa.String(120), nullable=False, server_default="nomic-embed-text"),
        sa.Column("feature_flags", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("last_connection_ok", sa.Boolean, nullable=True),
        sa.Column("last_connection_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_connection_error", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # --- platform_security_settings -------------------------------------
    op.create_table(
        "platform_security_settings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("allow_individual_registration", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("require_email_verification", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("mfa_required_for_admins", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("rate_limit_per_minute", sa.Integer, nullable=False, server_default="60"),
        sa.Column("external_lookups_default", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # --- content_review_items -------------------------------------------
    op.create_table(
        "content_review_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("item_type", review_item_type, nullable=False),
        sa.Column("content_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", review_status, nullable=False, server_default="PENDING"),
        sa.Column("submitted_by", sa.String(120), nullable=True),
        sa.Column("reviewed_by", sa.String(120), nullable=True),
        sa.Column("review_note", sa.Text, nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_content_review_items_item_type", "content_review_items", ["item_type"])
    op.create_index("ix_content_review_items_content_id", "content_review_items", ["content_id"])
    op.create_index("ix_content_review_items_status", "content_review_items", ["status"])


def downgrade() -> None:
    op.drop_table("content_review_items")
    op.drop_table("platform_security_settings")
    op.drop_table("platform_ai_config")
    op.drop_table("platform_subscriptions")
    op.drop_table("platform_plans")
    review_status = postgresql.ENUM(name="review_status")
    review_status.drop(op.get_bind(), checkfirst=True)
    review_item_type = postgresql.ENUM(name="review_item_type")
    review_item_type.drop(op.get_bind(), checkfirst=True)
    subscription_status = postgresql.ENUM(name="subscription_status")
    subscription_status.drop(op.get_bind(), checkfirst=True)
    plan_tier = postgresql.ENUM(name="plan_tier")
    plan_tier.drop(op.get_bind(), checkfirst=True)