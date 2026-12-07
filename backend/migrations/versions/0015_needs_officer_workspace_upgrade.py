"""Needs Officer Operational Workspace Upgrade (Food & Medical Verification, Contact Logs, Work Order Data).

Revision ID: 0015_needs_officer_workspace_upgrade
Revises: 0014_volunteer_onboarding_applications
Create Date: 2026-12-07 12:00:00.000000

Purely additive and reversible migration:
1. Adds category, verification_state, duplicate_review_state, clinical review fields,
   private beneficiary contact fields, and domain_verification_data JSON on field_submissions.
2. Adds work_order_data JSON on community_needs.
3. Creates submission_verification_logs for persisted beneficiary/reporter/clinic contact verification logs.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0015_needs_officer_workspace_upgrade"
down_revision: str | Sequence[str] | None = "0014_volunteer_onboarding_applications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FIELD_SUBMISSION_COLUMNS: tuple[tuple[str, sa.Column], ...] = (
    (
        "category",
        sa.Column(
            "category",
            sa.String(length=64),
            nullable=False,
            server_default=sa.text("'other'"),
        ),
    ),
    (
        "verification_state",
        sa.Column(
            "verification_state",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'unverified'"),
        ),
    ),
    (
        "duplicate_review_state",
        sa.Column(
            "duplicate_review_state",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'pending_review'"),
        ),
    ),
    (
        "clinical_review_status",
        sa.Column(
            "clinical_review_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'not_required'"),
        ),
    ),
    (
        "clinical_review_requested_at",
        sa.Column(
            "clinical_review_requested_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    ),
    (
        "clinical_review_requested_by_user_id",
        sa.Column(
            "clinical_review_requested_by_user_id",
            sa.Uuid(as_uuid=True),
            nullable=True,
        ),
    ),
    (
        "clinical_review_notes",
        sa.Column("clinical_review_notes", sa.Text(), nullable=True),
    ),
    (
        "clinical_reviewer_name",
        sa.Column("clinical_reviewer_name", sa.String(length=255), nullable=True),
    ),
    (
        "beneficiary_contact_name",
        sa.Column("beneficiary_contact_name", sa.String(length=255), nullable=True),
    ),
    (
        "beneficiary_contact_phone",
        sa.Column("beneficiary_contact_phone", sa.String(length=32), nullable=True),
    ),
    (
        "beneficiary_contact_email",
        sa.Column("beneficiary_contact_email", sa.String(length=320), nullable=True),
    ),
    (
        "domain_verification_data",
        sa.Column("domain_verification_data", sa.JSON(), nullable=True),
    ),
)

_FIELD_SUBMISSION_INDEXES: tuple[tuple[str, list[str]], ...] = (
    ("ix_field_submissions_org_category", ["organization_id", "category"]),
    (
        "ix_field_submissions_org_verification",
        ["organization_id", "verification_state"],
    ),
)


def upgrade() -> None:
    """Apply additive schema upgrades for the Needs Officer Workspace."""
    if context.is_offline_mode():
        for _, col in _FIELD_SUBMISSION_COLUMNS:
            op.add_column("field_submissions", col)
        for idx_name, cols in _FIELD_SUBMISSION_INDEXES:
            op.create_index(idx_name, "field_submissions", cols)
        op.add_column(
            "community_needs",
            sa.Column("work_order_data", sa.JSON(), nullable=True),
        )
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())

        if "field_submissions" in existing_tables:
            sub_cols = {c["name"] for c in inspector.get_columns("field_submissions")}
            missing_cols = [
                col
                for col_name, col in _FIELD_SUBMISSION_COLUMNS
                if col_name not in sub_cols
            ]
            if missing_cols:
                with op.batch_alter_table("field_submissions") as batch_op:
                    for col in missing_cols:
                        batch_op.add_column(col)
                    if "clinical_review_requested_by_user_id" not in sub_cols:
                        batch_op.create_foreign_key(
                            "fk_field_sub_clinical_req_user",
                            "users",
                            ["clinical_review_requested_by_user_id"],
                            ["id"],
                            ondelete="SET NULL",
                        )
            sub_indexes = {
                idx["name"] for idx in inspector.get_indexes("field_submissions")
            }
            for idx_name, cols in _FIELD_SUBMISSION_INDEXES:
                if idx_name not in sub_indexes:
                    op.create_index(idx_name, "field_submissions", cols)

        if "community_needs" in existing_tables:
            need_cols = {c["name"] for c in inspector.get_columns("community_needs")}
            if "work_order_data" not in need_cols:
                op.add_column(
                    "community_needs",
                    sa.Column("work_order_data", sa.JSON(), nullable=True),
                )

        if "submission_verification_logs" in existing_tables:
            return

    op.create_table(
        "submission_verification_logs",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("submission_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("contact_target_role", sa.String(length=64), nullable=False),
        sa.Column("contact_channel", sa.String(length=32), nullable=False),
        sa.Column("contact_outcome", sa.String(length=32), nullable=False),
        sa.Column("contacted_person_label", sa.String(length=255), nullable=True),
        sa.Column("summary_notes", sa.Text(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["field_submissions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.CheckConstraint(
            "contact_target_role IN ('beneficiary_representative', 'reporter_volunteer', 'local_clinic_hospital', 'community_leader', 'other')",
            name="ck_submission_verification_logs_role_valid",
        ),
        sa.CheckConstraint(
            "contact_channel IN ('phone_call', 'in_person', 'whatsapp_or_sms', 'email', 'other')",
            name="ck_submission_verification_logs_channel_valid",
        ),
        sa.CheckConstraint(
            "contact_outcome IN ('verified', 'unanswered', 'callback_scheduled', 'discrepancy_found', 'unreachable')",
            name="ck_submission_verification_logs_outcome_valid",
        ),
    )
    op.create_index(
        "ix_sub_verification_logs_submission",
        "submission_verification_logs",
        ["submission_id", "created_at"],
    )
    op.create_index(
        "ix_sub_verification_logs_org",
        "submission_verification_logs",
        ["organization_id"],
    )


def downgrade() -> None:
    """Revert Needs Officer workspace upgrade schema changes cleanly."""
    if context.is_offline_mode():
        op.drop_index(
            "ix_sub_verification_logs_org", table_name="submission_verification_logs"
        )
        op.drop_index(
            "ix_sub_verification_logs_submission",
            table_name="submission_verification_logs",
        )
        op.drop_table("submission_verification_logs")
        op.drop_column("community_needs", "work_order_data")
        for idx_name, _ in reversed(_FIELD_SUBMISSION_INDEXES):
            op.drop_index(idx_name, table_name="field_submissions")
        for col_name, _ in reversed(_FIELD_SUBMISSION_COLUMNS):
            op.drop_column("field_submissions", col_name)
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "submission_verification_logs" in existing_tables:
        op.drop_index(
            "ix_sub_verification_logs_org", table_name="submission_verification_logs"
        )
        op.drop_index(
            "ix_sub_verification_logs_submission",
            table_name="submission_verification_logs",
        )
        op.drop_table("submission_verification_logs")

    if "community_needs" in existing_tables:
        need_cols = {c["name"] for c in inspector.get_columns("community_needs")}
        if "work_order_data" in need_cols:
            op.drop_column("community_needs", "work_order_data")

    if "field_submissions" in existing_tables:
        sub_indexes = {
            idx["name"] for idx in inspector.get_indexes("field_submissions")
        }
        for idx_name, _ in reversed(_FIELD_SUBMISSION_INDEXES):
            if idx_name in sub_indexes:
                op.drop_index(idx_name, table_name="field_submissions")
        sub_cols = {c["name"] for c in inspector.get_columns("field_submissions")}
        cols_to_drop = [
            col_name
            for col_name, _ in reversed(_FIELD_SUBMISSION_COLUMNS)
            if col_name in sub_cols
        ]
        if cols_to_drop:
            fks = {
                fk["name"]
                for fk in inspector.get_foreign_keys("field_submissions")
                if fk.get("name")
            }
            with op.batch_alter_table("field_submissions") as batch_op:
                if "fk_field_sub_clinical_req_user" in fks:
                    batch_op.drop_constraint(
                        "fk_field_sub_clinical_req_user", type_="foreignkey"
                    )
                for col_name in cols_to_drop:
                    batch_op.drop_column(col_name)
