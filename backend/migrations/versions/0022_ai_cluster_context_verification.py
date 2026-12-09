"""Phase 4 AI Need Clustering Context Verification & Eligibility Persistence.

Revision ID: 0022_ai_cluster_context_verification
Revises: 0021_ai_matching_context_verification
Create Date: 2026-12-09 14:30:00.000000

Purely additive and reversible migration extending `assessment_groups` with
minimal columns and indexes for task-specific AI group context verification,
centralized cluster eligibility lifecycle, source-context staleness fingerprint,
validated structured output, non-secret verification provenance, and explicit
human cluster confirmation/rejection metadata. Alters no other tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0022_ai_cluster_context_verification"
down_revision: str | Sequence[str] | None = "0021_ai_matching_context_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CLUSTER_ELIGIBILITY_STATES = (
    "'candidate_cluster', 'verification_pending', 'verification_supported', "
    "'verification_unsupported', 'verification_insufficient', "
    "'verification_conflicting', 'verification_unavailable', "
    "'human_review_required', 'human_confirmed', 'human_rejected', 'stale'"
)
_AI_STATUSES = (
    "'supported', 'unsupported', 'insufficient_context', "
    "'conflicting_context', 'needs_human_review', 'unavailable', 'pending'"
)
_HUMAN_REVIEW_DECISIONS = "'confirmed', 'rejected'"


def _is_offline_mode() -> bool:
    try:
        return context.is_offline_mode()
    except NameError:
        return False


def _is_postgresql() -> bool:
    if _is_offline_mode():
        try:
            return context.get_context().dialect.name == "postgresql"
        except NameError:
            return False
    return op.get_bind().dialect.name == "postgresql"


def _existing_columns(table_name: str) -> set[str]:
    if _is_offline_mode():
        return set()
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def _existing_indexes(table_name: str) -> set[str]:
    if _is_offline_mode():
        return set()
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table_name) if idx.get("name")}


def upgrade() -> None:
    cols = _existing_columns("assessment_groups")
    additions: list[tuple[str, sa.Column]] = [
        (
            "ai_verification_status",
            sa.Column("ai_verification_status", sa.String(length=32), nullable=True),
        ),
        (
            "cluster_eligibility_state",
            sa.Column(
                "cluster_eligibility_state",
                sa.String(length=32),
                nullable=False,
                server_default="candidate_cluster",
            ),
        ),
        (
            "ai_context_fingerprint",
            sa.Column("ai_context_fingerprint", sa.String(length=64), nullable=True),
        ),
        (
            "ai_verified_at",
            sa.Column("ai_verified_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "ai_verification_result",
            sa.Column("ai_verification_result", sa.JSON(), nullable=True),
        ),
        (
            "ai_verification_provenance",
            sa.Column("ai_verification_provenance", sa.JSON(), nullable=True),
        ),
        (
            "human_review_decision",
            sa.Column("human_review_decision", sa.String(length=32), nullable=True),
        ),
        (
            "human_reviewed_by_user_id",
            sa.Column(
                "human_reviewed_by_user_id", sa.Uuid(as_uuid=True), nullable=True
            ),
        ),
        (
            "human_reviewed_at",
            sa.Column("human_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "human_review_notes",
            sa.Column("human_review_notes", sa.Text(), nullable=True),
        ),
    ]
    for col_name, col_obj in additions:
        if col_name not in cols:
            op.add_column("assessment_groups", col_obj)

    indexes = _existing_indexes("assessment_groups")
    if "ix_assessment_groups_org_eligibility" not in indexes:
        op.create_index(
            "ix_assessment_groups_org_eligibility",
            "assessment_groups",
            ["organization_id", "cluster_eligibility_state"],
            unique=False,
        )
    if "ix_assessment_groups_verification_status" not in indexes:
        op.create_index(
            "ix_assessment_groups_verification_status",
            "assessment_groups",
            ["ai_verification_status"],
            unique=False,
        )

    if _is_postgresql():
        op.execute(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_assessment_groups_eligibility_valid'
                ) THEN
                    ALTER TABLE assessment_groups
                    ADD CONSTRAINT ck_assessment_groups_eligibility_valid
                    CHECK (cluster_eligibility_state IN ({_CLUSTER_ELIGIBILITY_STATES}));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_assessment_groups_ai_status_valid'
                ) THEN
                    ALTER TABLE assessment_groups
                    ADD CONSTRAINT ck_assessment_groups_ai_status_valid
                    CHECK (ai_verification_status IS NULL OR ai_verification_status IN ({_AI_STATUSES}));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_assessment_groups_human_review_decision_valid'
                ) THEN
                    ALTER TABLE assessment_groups
                    ADD CONSTRAINT ck_assessment_groups_human_review_decision_valid
                    CHECK (human_review_decision IS NULL OR human_review_decision IN ({_HUMAN_REVIEW_DECISIONS}));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_assessment_groups_human_reviewed_by_user'
                ) THEN
                    ALTER TABLE assessment_groups
                    ADD CONSTRAINT fk_assessment_groups_human_reviewed_by_user
                    FOREIGN KEY (human_reviewed_by_user_id)
                    REFERENCES users(id) ON DELETE SET NULL;
                END IF;
            END $$;
            """
        )


def downgrade() -> None:
    if _is_postgresql():
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_assessment_groups_human_reviewed_by_user'
                ) THEN
                    ALTER TABLE assessment_groups
                    DROP CONSTRAINT fk_assessment_groups_human_reviewed_by_user;
                END IF;
                IF EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_assessment_groups_human_review_decision_valid'
                ) THEN
                    ALTER TABLE assessment_groups
                    DROP CONSTRAINT ck_assessment_groups_human_review_decision_valid;
                END IF;
                IF EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_assessment_groups_ai_status_valid'
                ) THEN
                    ALTER TABLE assessment_groups
                    DROP CONSTRAINT ck_assessment_groups_ai_status_valid;
                END IF;
                IF EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_assessment_groups_eligibility_valid'
                ) THEN
                    ALTER TABLE assessment_groups
                    DROP CONSTRAINT ck_assessment_groups_eligibility_valid;
                END IF;
            END $$;
            """
        )

    indexes = _existing_indexes("assessment_groups")
    if "ix_assessment_groups_verification_status" in indexes:
        op.drop_index(
            "ix_assessment_groups_verification_status",
            table_name="assessment_groups",
        )
    if "ix_assessment_groups_org_eligibility" in indexes:
        op.drop_index(
            "ix_assessment_groups_org_eligibility",
            table_name="assessment_groups",
        )

    cols = _existing_columns("assessment_groups")
    for col_name in (
        "human_review_notes",
        "human_reviewed_at",
        "human_reviewed_by_user_id",
        "human_review_decision",
        "ai_verification_provenance",
        "ai_verification_result",
        "ai_verified_at",
        "ai_context_fingerprint",
        "cluster_eligibility_state",
        "ai_verification_status",
    ):
        if col_name in cols:
            op.drop_column("assessment_groups", col_name)
