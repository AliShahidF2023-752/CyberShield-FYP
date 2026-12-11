"""n2 learning center — categories, courses, lessons, blocks, checks, paths, progress, versions, legacy map

Additive migration for the Learning Center (direction update N2 — Part 5.1).
Creates PLATFORM-scoped content tables and PERSONAL-scoped progress tables.
Does NOT touch existing training_modules / training_questions (kept for legacy
public token links; mapped via legacy_training_map).

Revision: n2a4b6c8d0e1
Down revision: n1a3f5c7d9e2
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "n2a4b6c8d0e1"
down_revision = "n1a3f5c7d9e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- enum types ---
    course_status = postgresql.ENUM(
        "DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED", name="course_status"
    )
    lesson_status = postgresql.ENUM(
        "DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED", name="lesson_status"
    )
    path_status = postgresql.ENUM(
        "DRAFT", "IN_REVIEW", "PUBLISHED", "ARCHIVED", name="path_status"
    )
    content_source = postgresql.ENUM("AUTHORED", "AI_DRAFTED_REVIEWED", name="content_source")
    audience = postgresql.ENUM("INDIVIDUAL", "ORGANISATION", "BOTH", name="content_audience")
    block_kind = postgresql.ENUM(
        "TEXT", "IMAGE", "INTERACTIVE_EXAMPLE", "VIDEO_LINK", "CALLOUT", name="lesson_block_kind"
    )
    enrollment_status = postgresql.ENUM(
        "ENROLLED", "IN_PROGRESS", "COMPLETED", name="learning_enrollment_status"
    )
    # NOTE: types are created automatically by op.create_table below (SQLAlchemy emits
    # CREATE TYPE for each Enum column exactly once). We do NOT pre-create them here,
    # which previously caused a double CREATE TYPE / DuplicateObjectError.

    # --- learning_categories (PLATFORM) ---
    op.create_table(
        "learning_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("code", sa.String(8), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text, nullable=False, server_default=""),
        sa.Column("sort_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- courses (PLATFORM) ---
    op.create_table(
        "courses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("learning_categories.id"), index=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(160), nullable=False, unique=True),
        sa.Column("summary", sa.Text, nullable=False, server_default=""),
        sa.Column("difficulty", sa.SmallInteger, nullable=False, server_default="3"),
        sa.Column("subject_tags_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("twin_dimensions_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("estimated_minutes", sa.Integer, nullable=False, server_default="15"),
        sa.Column("audience", audience, nullable=False, server_default="BOTH"),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("status", course_status, nullable=False, server_default="DRAFT"),
        sa.Column("source", content_source, nullable=False, server_default="AUTHORED"),
        sa.Column("author", sa.String(120)),
        sa.Column("reviewer", sa.String(120)),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- lessons (PLATFORM) ---
    op.create_table(
        "lessons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("courses.id"), nullable=False, index=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(160), nullable=False, unique=True),
        sa.Column("sort_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("difficulty", sa.SmallInteger, nullable=False, server_default="3"),
        sa.Column("subject_tags_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("twin_dimensions_json", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("estimated_minutes", sa.Integer, nullable=False, server_default="8"),
        sa.Column("audience", audience, nullable=False, server_default="BOTH"),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("status", lesson_status, nullable=False, server_default="DRAFT"),
        sa.Column("source", content_source, nullable=False, server_default="AUTHORED"),
        sa.Column("author", sa.String(120)),
        sa.Column("reviewer", sa.String(120)),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- lesson_blocks (PLATFORM) ---
    op.create_table(
        "lesson_blocks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("lessons.id"), nullable=False, index=True),
        sa.Column("kind", block_kind, nullable=False),
        sa.Column("body_json", postgresql.JSONB, nullable=False),
        sa.Column("sort_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- knowledge_checks (PLATFORM) ---
    op.create_table(
        "knowledge_checks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("lessons.id"), nullable=False, index=True),
        sa.Column("title", sa.String(160), nullable=False, server_default="Knowledge check"),
        sa.Column("pass_mark", sa.SmallInteger, nullable=False, server_default="70"),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- knowledge_check_questions (PLATFORM) ---
    op.create_table(
        "knowledge_check_questions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("check_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("knowledge_checks.id"), nullable=False, index=True),
        sa.Column("stem", sa.Text, nullable=False),
        sa.Column("options_json", postgresql.JSONB, nullable=False),
        sa.Column("correct_json", postgresql.JSONB, nullable=False),
        sa.Column("explanation", sa.Text),
        sa.Column("difficulty", sa.SmallInteger, nullable=False, server_default="3"),
        sa.Column("sort_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- learning_paths (PLATFORM) ---
    op.create_table(
        "learning_paths",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(160), nullable=False, unique=True),
        sa.Column("summary", sa.Text, nullable=False, server_default=""),
        sa.Column("audience", audience, nullable=False, server_default="BOTH"),
        sa.Column("status", path_status, nullable=False, server_default="DRAFT"),
        sa.Column("source", content_source, nullable=False, server_default="AUTHORED"),
        sa.Column("author", sa.String(120)),
        sa.Column("reviewer", sa.String(120)),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- learning_path_items (PLATFORM) ---
    op.create_table(
        "learning_path_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("path_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("learning_paths.id"), nullable=False, index=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("courses.id"), index=True),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("lessons.id"), index=True),
        sa.Column("sort_order", sa.SmallInteger, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("path_id", "sort_order", name="uq_path_sort"),
    )

    # --- enrollments (PERSONAL) ---
    op.create_table(
        "enrollments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"), nullable=False, index=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("courses.id"), index=True),
        sa.Column("path_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("learning_paths.id"), index=True),
        sa.Column("status", enrollment_status, nullable=False, server_default="ENROLLED"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- lesson_progress (PERSONAL) ---
    op.create_table(
        "lesson_progress",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"), nullable=False, index=True),
        sa.Column("lesson_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("lessons.id"), nullable=False, index=True),
        sa.Column("started_version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("last_block_sort_order", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("completed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", "lesson_id", name="uq_user_lesson_progress"),
    )

    # --- course_progress (PERSONAL) ---
    op.create_table(
        "course_progress",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("owner_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("user_accounts.id"), nullable=False, index=True),
        sa.Column("course_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("courses.id"), nullable=False, index=True),
        sa.Column("lessons_completed", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("lessons_total", sa.SmallInteger, nullable=False, server_default="0"),
        sa.Column("completed", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("owner_user_id", "course_id", name="uq_user_course_progress"),
    )

    # --- content_versions (PLATFORM) ---
    op.create_table(
        "content_versions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("content_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("snapshot_json", postgresql.JSONB, nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_by", sa.String(120)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    # --- legacy_training_map ---
    op.create_table(
        "legacy_training_map",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("legacy_type", sa.String(20), nullable=False),
        sa.Column("legacy_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("new_type", sa.String(20), nullable=False),
        sa.Column("new_id", postgresql.UUID(as_uuid=True), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade() -> None:
    # Drop tables in reverse dependency order
    for table in (
        "legacy_training_map",
        "content_versions",
        "course_progress",
        "lesson_progress",
        "enrollments",
        "learning_path_items",
        "learning_paths",
        "knowledge_check_questions",
        "knowledge_checks",
        "lesson_blocks",
        "lessons",
        "courses",
        "learning_categories",
    ):
        op.drop_table(table, if_exists=True)

    # Drop enum types
    for enum_name in (
        "learning_enrollment_status", "lesson_block_kind", "content_audience",
        "content_source", "path_status", "lesson_status", "course_status",
    ):
        sa.Enum(name=enum_name).drop(op.get_bind(), checkfirst=True)