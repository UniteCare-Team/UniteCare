"""Phase 3 AI Need Matching Context Verification & Eligibility Persistence.

Revision ID: 0021_ai_matching_context_verification
Revises: 0020_ai_gateway_persistent_accounting
Create Date: 2026-12-09 12:15:00.000000

Purely additive and reversible migration extending `submission_similarity_matches`
with minimal columns and indexes for AI context verification status, match
eligibility lifecycle, source-context staleness fingerprint, validated structured
output, and non-secret provenance metadata. Alters no other tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0021_ai_matching_context_verification"
down_revision: str | Sequence[str] | None = "0020_ai_gateway_persistent_accounting"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ELIGIBILITY_STATES = (
    "'candidate_retrieved', 'candidate_ranked', 'verification_pending', "
    "'verification_supported', 'verification_unsupported', "
    "'verification_insufficient', 'verification_conflicting', "
    "'verification_unavailable', 'human_review_required', "
    "'human_confirmed', 'human_rejected', 'stale'"
)
_AI_STATUSES = (
    "'supported', 'unsupported', 'insufficient_context', "
    "'conflicting_context', 'needs_human_review', 'unavailable', 'pending'"
)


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
    cols = _existing_columns("submission_similarity_matches")
    additions: list[tuple[str, sa.Column]] = [
        (
            "ai_verification_status",
            sa.Column("ai_verification_status", sa.String(length=32), nullable=True),
        ),
        (
            "match_eligibility_state",
            sa.Column(
                "match_eligibility_state",
                sa.String(length=32),
                nullable=False,
                server_default="candidate_ranked",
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
    ]
    for col_name, col_obj in additions:
        if col_name not in cols:
            op.add_column("submission_similarity_matches", col_obj)

    indexes = _existing_indexes("submission_similarity_matches")
    if "ix_similarity_matches_org_eligibility" not in indexes:
        op.create_index(
            "ix_similarity_matches_org_eligibility",
            "submission_similarity_matches",
            ["organization_id", "match_eligibility_state"],
            unique=False,
        )
    if "ix_similarity_matches_verification_status" not in indexes:
        op.create_index(
            "ix_similarity_matches_verification_status",
            "submission_similarity_matches",
            ["ai_verification_status"],
            unique=False,
        )

    if _is_postgresql():
        op.execute(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_similarity_match_eligibility_valid'
                ) THEN
                    ALTER TABLE submission_similarity_matches
                    ADD CONSTRAINT ck_similarity_match_eligibility_valid
                    CHECK (match_eligibility_state IN ({_ELIGIBILITY_STATES}));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_similarity_match_ai_status_valid'
                ) THEN
                    ALTER TABLE submission_similarity_matches
                    ADD CONSTRAINT ck_similarity_match_ai_status_valid
                    CHECK (ai_verification_status IS NULL OR ai_verification_status IN ({_AI_STATUSES}));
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
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_similarity_match_ai_status_valid'
                ) THEN
                    ALTER TABLE submission_similarity_matches
                    DROP CONSTRAINT ck_similarity_match_ai_status_valid;
                END IF;
                IF EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_similarity_match_eligibility_valid'
                ) THEN
                    ALTER TABLE submission_similarity_matches
                    DROP CONSTRAINT ck_similarity_match_eligibility_valid;
                END IF;
            END $$;
            """
        )

    indexes = (
        {
            "ix_similarity_matches_org_eligibility",
            "ix_similarity_matches_verification_status",
        }
        if _is_offline_mode()
        else _existing_indexes("submission_similarity_matches")
    )
    if "ix_similarity_matches_verification_status" in indexes:
        op.drop_index(
            "ix_similarity_matches_verification_status",
            table_name="submission_similarity_matches",
        )
    if "ix_similarity_matches_org_eligibility" in indexes:
        op.drop_index(
            "ix_similarity_matches_org_eligibility",
            table_name="submission_similarity_matches",
        )

    expected_cols = (
        "ai_verification_provenance",
        "ai_verification_result",
        "ai_verified_at",
        "ai_context_fingerprint",
        "match_eligibility_state",
        "ai_verification_status",
    )
    cols = (
        set(expected_cols)
        if _is_offline_mode()
        else _existing_columns("submission_similarity_matches")
    )
    for col_name in expected_cols:
        if col_name in cols:
            op.drop_column("submission_similarity_matches", col_name)
