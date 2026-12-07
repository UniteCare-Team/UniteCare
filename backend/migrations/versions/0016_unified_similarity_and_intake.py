"""Unified Volunteer Intake, Continuous Similarity Matching & Finalized Assessment Groups.

Revision ID: 0016_unified_similarity_and_intake
Revises: 0015_needs_officer_workspace_upgrade
Create Date: 2026-12-07 19:50:00.000000

Purely additive and reversible migration:
1. Enables PostgreSQL `pg_trgm` extension when running on PostgreSQL (best-effort safe).
2. Adds structured volunteer intake, matching normalization, and immutable snapshot columns
   to `field_submissions` (`pin_code`, `ward_or_gp`, `landmark`, `additional_feedback`,
   `beneficiary_family_info`, `normalized_matching_data`, `matching_status`,
   `matching_updated_at`, `original_submission_snapshot`, `intake_provenance`).
3. Adds cluster origin, finalization lock, cluster version, primary PIN/landmark, and
   similarity summary columns to `assessment_groups`, and extends its status check
   constraint to allow `suggested` and `finalized`.
4. Creates `submission_similarity_matches` and `similarity_matching_jobs` tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0016_unified_similarity_and_intake"
down_revision: str | Sequence[str] | None = "0015_needs_officer_workspace_upgrade"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgresql() -> bool:
    if context.is_offline_mode():
        return context.get_context().dialect.name == "postgresql"
    bind = op.get_bind()
    return bind.dialect.name == "postgresql"


def _existing_columns(table_name: str) -> set[str]:
    if context.is_offline_mode():
        return set()
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def _table_exists(table_name: str) -> bool:
    if context.is_offline_mode():
        return False
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table_name)


def _table_exists_for_downgrade(table_name: str) -> bool:
    if context.is_offline_mode():
        return True
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table_name)


def _existing_columns_for_downgrade(
    table_name: str, expected: tuple[str, ...]
) -> set[str]:
    if context.is_offline_mode():
        return set(expected)
    return _existing_columns(table_name)


def upgrade() -> None:
    is_pg = _is_postgresql()

    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    # 1. Additive columns on field_submissions
    fs_cols = _existing_columns("field_submissions")
    fs_additions: list[tuple[str, sa.Column]] = [
        ("pin_code", sa.Column("pin_code", sa.String(length=16), nullable=True)),
        ("ward_or_gp", sa.Column("ward_or_gp", sa.String(length=120), nullable=True)),
        ("landmark", sa.Column("landmark", sa.String(length=255), nullable=True)),
        (
            "beneficiary_family_info",
            sa.Column("beneficiary_family_info", sa.Text(), nullable=True),
        ),
        (
            "additional_feedback",
            sa.Column("additional_feedback", sa.Text(), nullable=True),
        ),
        (
            "normalized_matching_data",
            sa.Column("normalized_matching_data", sa.JSON(), nullable=True),
        ),
        (
            "matching_status",
            sa.Column(
                "matching_status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'pending'"),
            ),
        ),
        (
            "matching_updated_at",
            sa.Column("matching_updated_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "original_submission_snapshot",
            sa.Column("original_submission_snapshot", sa.JSON(), nullable=True),
        ),
        (
            "intake_provenance",
            sa.Column("intake_provenance", sa.JSON(), nullable=True),
        ),
    ]
    for col_name, col_def in fs_additions:
        if col_name not in fs_cols:
            op.add_column("field_submissions", col_def)

    if is_pg:
        op.execute(
            "ALTER TABLE field_submissions DROP CONSTRAINT IF EXISTS ck_field_submissions_matching_status_valid"
        )
        op.execute(
            "ALTER TABLE field_submissions DROP CONSTRAINT IF EXISTS ck_field_submissions_ck_field_submissions_matching_status_valid"
        )
        op.create_check_constraint(
            "ck_field_submissions_matching_status_valid",
            "field_submissions",
            "matching_status IN ('pending', 'processing', 'completed', 'failed', 'stale')",
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_field_submissions_org_pin_code "
            "ON field_submissions (organization_id, pin_code)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_field_submissions_org_matching_status "
            "ON field_submissions (organization_id, matching_status)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_field_submissions_locality_trgm "
            "ON field_submissions USING gin (locality gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_field_submissions_landmark_trgm "
            "ON field_submissions USING gin (landmark gin_trgm_ops)"
        )

    # 2. Additive columns on assessment_groups
    ag_cols = _existing_columns("assessment_groups")
    ag_additions: list[tuple[str, sa.Column]] = [
        (
            "primary_pin_code",
            sa.Column("primary_pin_code", sa.String(length=16), nullable=True),
        ),
        (
            "primary_landmark",
            sa.Column("primary_landmark", sa.String(length=255), nullable=True),
        ),
        (
            "group_origin",
            sa.Column(
                "group_origin",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'officer_created'"),
            ),
        ),
        (
            "is_finalized",
            sa.Column(
                "is_finalized",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        ),
        (
            "finalized_at",
            sa.Column("finalized_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "finalized_by_user_id",
            sa.Column("finalized_by_user_id", sa.Uuid(as_uuid=True), nullable=True),
        ),
        (
            "cluster_version",
            sa.Column(
                "cluster_version",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
            ),
        ),
        (
            "similarity_summary",
            sa.Column("similarity_summary", sa.JSON(), nullable=True),
        ),
    ]
    for col_name, col_def in ag_additions:
        if col_name not in ag_cols:
            op.add_column("assessment_groups", col_def)

    if is_pg:
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_status_valid"
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_ck_assessment_groups_status_valid"
        )
        op.create_check_constraint(
            "ck_assessment_groups_status_valid",
            "assessment_groups",
            "status IN ('suggested', 'open', 'in_review', 'finalized', 'draft_created', 'closed')",
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_origin_valid"
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_ck_assessment_groups_origin_valid"
        )
        op.create_check_constraint(
            "ck_assessment_groups_origin_valid",
            "assessment_groups",
            "group_origin IN ('system_suggested', 'officer_reviewed', 'officer_created')",
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS fk_assessment_groups_finalized_by_user_id"
        )
        op.create_foreign_key(
            "fk_assessment_groups_finalized_by_user_id",
            "assessment_groups",
            "users",
            ["finalized_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_assessment_groups_org_origin "
            "ON assessment_groups (organization_id, group_origin)"
        )

    # 3. Create submission_similarity_matches
    if not _table_exists("submission_similarity_matches"):
        op.create_table(
            "submission_similarity_matches",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column(
                "organization_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "branch_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("organization_branches.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "source_submission_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("field_submissions.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "target_submission_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("field_submissions.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "target_group_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("assessment_groups.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "similarity_score", sa.Float(), nullable=False, server_default="0"
            ),
            sa.Column(
                "confidence_band",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'low_similarity'"),
            ),
            sa.Column("layer_scores", sa.JSON(), nullable=False),
            sa.Column("explanations", sa.JSON(), nullable=False),
            sa.Column("conflicts", sa.JSON(), nullable=False),
            sa.Column(
                "decision_state",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'suggested'"),
            ),
            sa.Column(
                "decided_by_user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("decision_notes", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.UniqueConstraint(
                "source_submission_id",
                "target_submission_id",
                name="uq_similarity_match_pair",
            ),
            sa.CheckConstraint(
                "confidence_band IN ('high_similarity', 'possible_relationship', 'low_similarity')",
                name="ck_similarity_match_band_valid",
            ),
            sa.CheckConstraint(
                "decision_state IN ('suggested', 'confirmed_same_need', 'related_but_separate', 'rejected', 'confirmed_duplicate')",
                name="ck_similarity_match_decision_valid",
            ),
            sa.CheckConstraint(
                "similarity_score >= 0.0 AND similarity_score <= 1.0",
                name="ck_similarity_match_score_range",
            ),
        )
        op.create_index(
            "ix_similarity_matches_org",
            "submission_similarity_matches",
            ["organization_id", "decision_state"],
        )
        op.create_index(
            "ix_similarity_matches_source",
            "submission_similarity_matches",
            ["source_submission_id"],
        )
        op.create_index(
            "ix_similarity_matches_target",
            "submission_similarity_matches",
            ["target_submission_id"],
        )
        op.create_index(
            "ix_similarity_matches_target_group",
            "submission_similarity_matches",
            ["target_group_id"],
        )

    # 4. Create similarity_matching_jobs
    if not _table_exists("similarity_matching_jobs"):
        op.create_table(
            "similarity_matching_jobs",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
            sa.Column(
                "organization_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("organizations.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "submission_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("field_submissions.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "trigger_reason",
                sa.String(length=48),
                nullable=False,
                server_default=sa.text("'created'"),
            ),
            sa.Column(
                "idempotency_key", sa.String(length=128), nullable=False, unique=True
            ),
            sa.Column(
                "status",
                sa.String(length=24),
                nullable=False,
                server_default=sa.text("'queued'"),
            ),
            sa.Column(
                "attempts", sa.Integer(), nullable=False, server_default=sa.text("0")
            ),
            sa.Column(
                "max_attempts",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("3"),
            ),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column(
                "scheduled_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.CheckConstraint(
                "status IN ('queued', 'running', 'completed', 'failed')",
                name="ck_similarity_jobs_status_valid",
            ),
        )
        op.create_index(
            "ix_similarity_jobs_status_sched",
            "similarity_matching_jobs",
            ["status", "scheduled_at"],
        )
        op.create_index(
            "ix_similarity_jobs_org_status",
            "similarity_matching_jobs",
            ["organization_id", "status"],
        )
        op.create_index(
            "ix_similarity_jobs_submission",
            "similarity_matching_jobs",
            ["submission_id"],
        )


def downgrade() -> None:
    is_pg = _is_postgresql()

    if _table_exists_for_downgrade("similarity_matching_jobs"):
        op.drop_table("similarity_matching_jobs")
    if _table_exists_for_downgrade("submission_similarity_matches"):
        op.drop_table("submission_similarity_matches")

    if is_pg:
        op.execute("DROP INDEX IF EXISTS ix_assessment_groups_org_origin")
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS fk_assessment_groups_finalized_by_user_id"
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_origin_valid"
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_ck_assessment_groups_origin_valid"
        )
        op.execute(
            "UPDATE assessment_groups SET status = 'open' WHERE status IN ('suggested', 'finalized')"
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_status_valid"
        )
        op.execute(
            "ALTER TABLE assessment_groups DROP CONSTRAINT IF EXISTS ck_assessment_groups_ck_assessment_groups_status_valid"
        )
        op.create_check_constraint(
            "ck_assessment_groups_status_valid",
            "assessment_groups",
            "status IN ('open', 'in_review', 'draft_created', 'closed')",
        )

    ag_drop_cols = (
        "similarity_summary",
        "cluster_version",
        "finalized_by_user_id",
        "finalized_at",
        "is_finalized",
        "group_origin",
        "primary_landmark",
        "primary_pin_code",
    )
    ag_cols = _existing_columns_for_downgrade("assessment_groups", ag_drop_cols)
    for col_name in ag_drop_cols:
        if col_name in ag_cols:
            op.drop_column("assessment_groups", col_name)

    if is_pg:
        op.execute("DROP INDEX IF EXISTS ix_field_submissions_landmark_trgm")
        op.execute("DROP INDEX IF EXISTS ix_field_submissions_locality_trgm")
        op.execute("DROP INDEX IF EXISTS ix_field_submissions_org_matching_status")
        op.execute("DROP INDEX IF EXISTS ix_field_submissions_org_pin_code")
        op.execute(
            "ALTER TABLE field_submissions DROP CONSTRAINT IF EXISTS ck_field_submissions_matching_status_valid"
        )
        op.execute(
            "ALTER TABLE field_submissions DROP CONSTRAINT IF EXISTS ck_field_submissions_ck_field_submissions_matching_status_valid"
        )

    fs_drop_cols = (
        "intake_provenance",
        "original_submission_snapshot",
        "matching_updated_at",
        "matching_status",
        "normalized_matching_data",
        "additional_feedback",
        "beneficiary_family_info",
        "landmark",
        "ward_or_gp",
        "pin_code",
    )
    fs_cols = _existing_columns_for_downgrade("field_submissions", fs_drop_cols)
    for col_name in fs_drop_cols:
        if col_name in fs_cols:
            op.drop_column("field_submissions", col_name)
