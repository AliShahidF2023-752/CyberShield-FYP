"""n3 assessments — question_bank, assessment_definitions, attempts, answers, results, schedules

Additive migration for the Assessment system (direction update N3 — Part 5.2).
PLATFORM-scoped: question_bank, assessment_definitions.
PERSONAL-scoped (owner_user_id -> user_accounts.id): attempts, answers, results,
reassessment schedules. Attempts/answers/results are append-only by convention.

Revision: n3b5c7d9e2f4
Down revision: n2a4b6c8d0e1
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n3b5c7d9e2f4"
down_revision = "n2a4b6c8d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enum types are created automatically by op.create_table below (SQLAlchemy
    # emits CREATE TYPE for each Enum column exactly once). Values UPPERCASE to
    # match the Python enum .name storage convention (see DECISIONS.md #15).
    qb_question_type = postgresql.ENUM(
        "SINGLE", "MULTI", "SCENARIO_CHOICE", "TRUE_FALSE", name="qb_question_type"
    )
    qb_form = postgresql.ENUM("A", "B", "NONE", name="qb_form")
    qb_status = postgresql.ENUM("DRAFT", "REVIEWED", "ARCHIVED", name="qb_status")
    qb_source = postgresql.ENUM("AUTHORED", "AI_DRAFTED_REVIEWED", name="qb_source")
    assessment_type = postgresql.ENUM(
        "BASELINE", "TOPIC", "POST_TRAINING", "PERIODIC", "CERTIFICATION",
        "STUDY_PRE", "STUDY_POST", "STUDY_DELAYED", name="assessment_type",
    )
    assessment_status = postgresql.ENUM("DRAFT", "REVIEWED", "ARCHIVED", name="assessment_status")
    attempt_form = postgresql.ENUM("A", "B", "NONE", name="attempt_form")

    # --- question_bank (PLATFORM) ---
    op.create_table(
        "question_bank",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("stem", sa.Text, nullable=False),
        sa.Column("type", qb_question_type, nullable=False),
        sa.Column("options_json", postgresql.JSONB, nullable=False),
        sa.Column("correct_json", postgresql.JSONB, nullable=False),
        sa.Column("explanation", sa.Text),
        sa.Column("twin_dimension", sa.String(60), index=True),
        sa.Column("difficulty", sa.SmallInteger, nullable=False, server_default="3"),
        sa.Column("form", qb_form, nullable=False, server_default="NONE"),
        sa.Column("status", qb_status, nullable=False, server_default="DRAFT"),
        sa.Column("source", qb_source, nullable=False, server_default="AUTHORED"),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("times_used", sa.Integer, nullable=False, server_default="0"),
        sa.Column("times_correct", sa.Integer, nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- assessment_definitions (PLATFORM) ---
    op.create_table(
        "assessment_definitions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(160), nullable=False, unique=True),
        sa.Column("type", assessment_type, nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("question_selection_rules_json", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("time_limit_minutes", sa.Integer),
        sa.Column("pass_mark", sa.SmallInteger, nullable=False, server_default="70"),
        sa.Column("twin_dimensions_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("status", assessment_status, nullable=False, server_default="DRAFT"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- assessment_attempts (PERSONAL, append-only) ---
    op.create_table(
        "assessment_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"), nullable=False, index=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_definitions.id"), nullable=False, index=True),
        sa.Column("question_ids_json", postgresql.JSONB, nullable=False),
        sa.Column("form", attempt_form, nullable=False, server_default="NONE"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("study_code", sa.String(40), index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- attempt_answers (PERSONAL, append-only) ---
    op.create_table(
        "attempt_answers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_attempts.id"), nullable=False, index=True),
        sa.Column("question_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("question_bank.id"), nullable=False, index=True),
        sa.Column("answer_json", postgresql.JSONB, nullable=False),
        sa.Column("is_correct", sa.Boolean, nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=False),
    )

    # --- assessment_results (PERSONAL) ---
    op.create_table(
        "assessment_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"), nullable=False, index=True),
        sa.Column("attempt_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_attempts.id"), nullable=False, index=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_definitions.id"), nullable=False, index=True),
        sa.Column("score", sa.SmallInteger, nullable=False),
        sa.Column("passed", sa.Boolean, nullable=False),
        sa.Column("correct_count", sa.SmallInteger, nullable=False),
        sa.Column("total_count", sa.SmallInteger, nullable=False),
        sa.Column("per_dimension_json", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("is_best", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- reassessment_schedules (PERSONAL) ---
    op.create_table(
        "reassessment_schedules",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"), nullable=False, index=True),
        sa.Column("assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessment_definitions.id"), nullable=False, index=True),
        sa.Column("interval_days", sa.SmallInteger, nullable=False, server_default="90"),
        sa.Column("last_completed_at", sa.DateTime(timezone=True)),
        sa.Column("due_at", sa.DateTime(timezone=True), index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    for table in (
        "reassessment_schedules",
        "assessment_results",
        "attempt_answers",
        "assessment_attempts",
        "assessment_definitions",
        "question_bank",
    ):
        op.drop_table(table, if_exists=True)

    for enum_name in (
        "attempt_form", "assessment_status", "assessment_type",
        "qb_source", "qb_status", "qb_form", "qb_question_type",
    ):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)