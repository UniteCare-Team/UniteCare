"""WP6 Unified NGO-First Registration, Invitation Enhancement & Membership Requests schema.

Revision ID: 0010_unified_ngo_registration_and_membership
Revises: 0009_wp6_d_lifecycle_persistence
Create Date: 2026-11-21 18:35:00.000000

Purely additive and reversible migration:
1. Adds nullable full_name column to users table.
2. Adds nullable recipient_name and rejected_at columns to organization_admin_invitations
   and updates status check constraint to include 'rejected'.
3. Creates organization_membership_requests table for Path A (Apply to Join an Existing NGO).
Does NOT perform destructive data changes or assumption-based role/organization creation.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0010_unified_ngo_registration_and_membership"
down_revision: str | Sequence[str] | None = "0009_wp6_d_lifecycle_persistence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply additive schema changes for unified NGO registration and membership requests."""
    if context.is_offline_mode():
        op.add_column(
            "users",
            sa.Column("full_name", sa.String(length=255), nullable=True),
        )
        op.add_column(
            "organization_admin_invitations",
            sa.Column("recipient_name", sa.String(length=255), nullable=True),
        )
        op.add_column(
            "organization_admin_invitations",
            sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        )
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        user_cols = {c["name"] for c in inspector.get_columns("users")}
        if "full_name" not in user_cols:
            op.add_column(
                "users",
                sa.Column("full_name", sa.String(length=255), nullable=True),
            )

        inv_cols = {
            c["name"] for c in inspector.get_columns("organization_admin_invitations")
        }
        if "recipient_name" not in inv_cols:
            op.add_column(
                "organization_admin_invitations",
                sa.Column("recipient_name", sa.String(length=255), nullable=True),
            )
        if "rejected_at" not in inv_cols:
            op.add_column(
                "organization_admin_invitations",
                sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
            )

        if bind.dialect.name == "postgresql":
            op.execute(
                sa.text(
                    "ALTER TABLE organization_admin_invitations "
                    "DROP CONSTRAINT IF EXISTS ck_organization_admin_invitations_ck_invitation_status_valid"
                )
            )
            op.execute(
                sa.text(
                    "ALTER TABLE organization_admin_invitations "
                    "DROP CONSTRAINT IF EXISTS ck_invitation_status_valid"
                )
            )
            op.create_check_constraint(
                "ck_invitation_status_valid",
                "organization_admin_invitations",
                "status IN ('pending', 'accepted', 'rejected', 'expired', 'revoked')",
            )

    # 3. Create organization_membership_requests table (Path A)
    op.create_table(
        "organization_membership_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("applicant_user_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("applicant_full_name", sa.String(length=255), nullable=False),
        sa.Column("applicant_email", sa.String(length=320), nullable=False),
        sa.Column("applicant_phone", sa.String(length=32), nullable=True),
        sa.Column(
            "requested_role",
            sa.String(length=64),
            server_default="volunteer",
            nullable=False,
        ),
        sa.Column("assigned_role", sa.String(length=64), nullable=True),
        sa.Column(
            "scope_type",
            sa.String(length=32),
            server_default="organization",
            nullable=False,
        ),
        sa.Column("scope_id", sa.Uuid(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["applicant_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'revoked')",
            name="ck_membership_request_status_valid",
        ),
        sa.CheckConstraint(
            "requested_role IN ('ngo_hq_admin', 'branch_admin', 'department_operations_manager', 'finance_manager', 'volunteer')",
            name="ck_membership_request_role_valid",
        ),
    )
    op.create_index(
        "ix_org_membership_requests_org_id",
        "organization_membership_requests",
        ["organization_id"],
    )
    op.create_index(
        "ix_org_membership_requests_applicant_id",
        "organization_membership_requests",
        ["applicant_user_id"],
    )
    op.create_index(
        "ix_org_membership_requests_status",
        "organization_membership_requests",
        ["status"],
    )
    op.create_index(
        "ix_org_membership_requests_email",
        "organization_membership_requests",
        ["applicant_email"],
    )
    op.create_index(
        "ix_org_membership_requests_branch_id",
        "organization_membership_requests",
        ["branch_id"],
    )
    op.create_index(
        "uq_org_membership_requests_pending_user",
        "organization_membership_requests",
        ["organization_id", "applicant_user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    """Reverse additive schema changes cleanly."""
    op.drop_index(
        "uq_org_membership_requests_pending_user",
        table_name="organization_membership_requests",
    )
    op.drop_index(
        "ix_org_membership_requests_branch_id",
        table_name="organization_membership_requests",
    )
    op.drop_index(
        "ix_org_membership_requests_email",
        table_name="organization_membership_requests",
    )
    op.drop_index(
        "ix_org_membership_requests_status",
        table_name="organization_membership_requests",
    )
    op.drop_index(
        "ix_org_membership_requests_applicant_id",
        table_name="organization_membership_requests",
    )
    op.drop_index(
        "ix_org_membership_requests_org_id",
        table_name="organization_membership_requests",
    )
    op.drop_table("organization_membership_requests")

    if not context.is_offline_mode():
        bind = op.get_bind()
        if bind.dialect.name == "postgresql":
            op.execute(
                sa.text(
                    "UPDATE organization_admin_invitations "
                    "SET status = 'revoked' WHERE status = 'rejected'"
                )
            )
            op.execute(
                sa.text(
                    "ALTER TABLE organization_admin_invitations "
                    "DROP CONSTRAINT IF EXISTS ck_organization_admin_invitations_ck_invitation_status_valid"
                )
            )
            op.execute(
                sa.text(
                    "ALTER TABLE organization_admin_invitations "
                    "DROP CONSTRAINT IF EXISTS ck_invitation_status_valid"
                )
            )
            op.create_check_constraint(
                "ck_invitation_status_valid",
                "organization_admin_invitations",
                "status IN ('pending', 'accepted', 'expired', 'revoked')",
            )

    with op.batch_alter_table("organization_admin_invitations") as batch_op:
        batch_op.drop_column("rejected_at")
        batch_op.drop_column("recipient_name")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("full_name")
