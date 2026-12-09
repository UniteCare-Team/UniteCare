"""Needs Officer Need Requests Inquiry, Invalidation & Field Submission Intake.

Revision ID: 0019_need_officer_requests_field_intake
Revises: 0018_reporter_distribution_verification_pool
Create Date: 2026-12-08 21:30:00.000000

Purely additive and reversible migration:
1. Extends `community_needs` with inquiry & invalidation tracking plus canonical
   `accepted_field_submission_id` handoff link, and updates
   `ck_community_needs_verification_status_valid` to permit `'inquiry_requested'`.
2. Extends `field_submissions` with `source_community_need_id` and a partial
   unique index `uq_field_submissions_source_community_need` enforcing atomic
   single-intake per independent reporter request across transactions.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0019_need_officer_requests_field_intake"
down_revision: str | Sequence[str] | None = (
    "0018_reporter_distribution_verification_pool"
)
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


def _existing_indexes(table_name: str) -> set[str]:
    if context.is_offline_mode():
        return set()
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table_name) if idx.get("name")}


def _existing_columns_for_downgrade(
    table_name: str, expected: tuple[str, ...]
) -> set[str]:
    if context.is_offline_mode():
        return set(expected)
    return _existing_columns(table_name)


def upgrade() -> None:
    is_pg = _is_postgresql()

    # 1. Extend community_needs with inquiry, invalid_category & accepted_field_submission_id
    cn_cols = _existing_columns("community_needs")
    cn_additions: list[tuple[str, sa.Column]] = [
        ("inquiry_message", sa.Column("inquiry_message", sa.Text(), nullable=True)),
        (
            "inquiry_requested_at",
            sa.Column(
                "inquiry_requested_at", sa.DateTime(timezone=True), nullable=True
            ),
        ),
        (
            "inquiry_requested_by_user_id",
            sa.Column("inquiry_requested_by_user_id", sa.Uuid(), nullable=True),
        ),
        (
            "inquiry_requested_by_organization_id",
            sa.Column("inquiry_requested_by_organization_id", sa.Uuid(), nullable=True),
        ),
        ("inquiry_response", sa.Column("inquiry_response", sa.Text(), nullable=True)),
        (
            "inquiry_responded_at",
            sa.Column(
                "inquiry_responded_at", sa.DateTime(timezone=True), nullable=True
            ),
        ),
        (
            "invalid_category",
            sa.Column("invalid_category", sa.String(length=64), nullable=True),
        ),
        (
            "accepted_field_submission_id",
            sa.Column("accepted_field_submission_id", sa.Uuid(), nullable=True),
        ),
    ]
    for col_name, col_obj in cn_additions:
        if col_name not in cn_cols:
            op.add_column("community_needs", col_obj)

    if is_pg:
        op.execute(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_community_needs_verification_status_valid'
                ) THEN
                    ALTER TABLE community_needs
                    DROP CONSTRAINT ck_community_needs_verification_status_valid;
                END IF;
                ALTER TABLE community_needs
                ADD CONSTRAINT ck_community_needs_verification_status_valid
                CHECK (verification_status IN ('unverified', 'under_verification', 'inquiry_requested', 'verified', 'rejected'));

                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_inquiry_user'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_inquiry_user
                    FOREIGN KEY (inquiry_requested_by_user_id) REFERENCES users(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_inquiry_org'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_inquiry_org
                    FOREIGN KEY (inquiry_requested_by_organization_id) REFERENCES organizations(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_accepted_field_submission'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_accepted_field_submission
                    FOREIGN KEY (accepted_field_submission_id) REFERENCES field_submissions(id) ON DELETE SET NULL;
                END IF;
            END $$;
            """
        )

    # 2. Extend field_submissions with source_community_need_id & unique partial index
    fs_cols = _existing_columns("field_submissions")
    if "source_community_need_id" not in fs_cols:
        op.add_column(
            "field_submissions",
            sa.Column("source_community_need_id", sa.Uuid(), nullable=True),
        )
    if is_pg:
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_field_submissions_source_need'
                ) THEN
                    ALTER TABLE field_submissions
                    ADD CONSTRAINT fk_field_submissions_source_need
                    FOREIGN KEY (source_community_need_id) REFERENCES community_needs(id) ON DELETE SET NULL;
                END IF;
            END $$;
            """
        )

    fs_indexes = _existing_indexes("field_submissions")
    if "uq_field_submissions_source_community_need" not in fs_indexes:
        op.create_index(
            "uq_field_submissions_source_community_need",
            "field_submissions",
            ["source_community_need_id"],
            unique=True,
            postgresql_where=sa.text("source_community_need_id IS NOT NULL"),
            sqlite_where=sa.text("source_community_need_id IS NOT NULL"),
        )


def downgrade() -> None:
    is_pg = _is_postgresql()

    fs_indexes = _existing_indexes("field_submissions")
    if (
        context.is_offline_mode()
        or "uq_field_submissions_source_community_need" in fs_indexes
    ):
        op.drop_index(
            "uq_field_submissions_source_community_need",
            table_name="field_submissions",
        )

    if is_pg:
        op.execute(
            """
            ALTER TABLE field_submissions
                DROP CONSTRAINT IF EXISTS fk_field_submissions_source_need;
            """
        )

    fs_cols = _existing_columns_for_downgrade(
        "field_submissions", ("source_community_need_id",)
    )
    if "source_community_need_id" in fs_cols:
        if is_pg:
            op.drop_column("field_submissions", "source_community_need_id")
        else:
            with op.batch_alter_table("field_submissions") as batch_op:
                batch_op.drop_column("source_community_need_id")

    if is_pg:
        op.execute(
            """
            ALTER TABLE community_needs
                DROP CONSTRAINT IF EXISTS fk_community_needs_accepted_field_submission,
                DROP CONSTRAINT IF EXISTS fk_community_needs_inquiry_org,
                DROP CONSTRAINT IF EXISTS fk_community_needs_inquiry_user,
                DROP CONSTRAINT IF EXISTS ck_community_needs_verification_status_valid;
            UPDATE community_needs
                SET verification_status = 'under_verification'
                WHERE verification_status = 'inquiry_requested';
            ALTER TABLE community_needs
                ADD CONSTRAINT ck_community_needs_verification_status_valid
                CHECK (verification_status IN ('unverified', 'under_verification', 'verified', 'rejected'));
            """
        )

    cn_cols_to_drop = (
        "accepted_field_submission_id",
        "invalid_category",
        "inquiry_responded_at",
        "inquiry_response",
        "inquiry_requested_by_organization_id",
        "inquiry_requested_by_user_id",
        "inquiry_requested_at",
        "inquiry_message",
    )
    existing_cn = _existing_columns_for_downgrade("community_needs", cn_cols_to_drop)
    if is_pg:
        for col in cn_cols_to_drop:
            if col in existing_cn:
                op.drop_column("community_needs", col)
    else:
        with op.batch_alter_table("community_needs") as batch_op:
            for col in cn_cols_to_drop:
                if col in existing_cn:
                    batch_op.drop_column(col)
