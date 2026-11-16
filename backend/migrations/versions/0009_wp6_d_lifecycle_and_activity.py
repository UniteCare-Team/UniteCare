"""WP6-D NGO Lifecycle, Inactivity & Standby schema.

Revision ID: 0009_wp6_d_lifecycle_and_activity
Revises: 0008_wp6_c_governance_and_invitations
Create Date: 2026-11-15 16:00:00.000000

Creates organization_activity_logs, organization_standby_periods,
and branch_closure_readiness_checks tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009_wp6_d_lifecycle_and_activity"
down_revision: str | Sequence[str] | None = "0008_wp6_c_governance_and_invitations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create lifecycle, inactivity, standby, and closure readiness tables."""
    # ------------------------------------------------------------------
    # 1. organization_activity_logs
    # ------------------------------------------------------------------
    op.create_table(
        "organization_activity_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("activity_type", sa.String(length=64), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_org_activity_org_id", "organization_activity_logs", ["organization_id"]
    )
    op.create_index(
        "ix_org_activity_branch_id", "organization_activity_logs", ["branch_id"]
    )
    op.create_index(
        "ix_org_activity_recorded_at", "organization_activity_logs", ["recorded_at"]
    )

    # ------------------------------------------------------------------
    # 2. organization_standby_periods
    # ------------------------------------------------------------------
    op.create_table(
        "organization_standby_periods",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("declared_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("start_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expected_end_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actual_resumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status", sa.String(length=32), server_default="active", nullable=False
        ),
        sa.Column(
            "extension_requested",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("extension_reason", sa.Text(), nullable=True),
        sa.Column("extension_approved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["declared_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["extension_approved_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_standby_org_id", "organization_standby_periods", ["organization_id"]
    )
    op.create_index("ix_standby_status", "organization_standby_periods", ["status"])

    # ------------------------------------------------------------------
    # 3. branch_closure_readiness_checks
    # ------------------------------------------------------------------
    op.create_table(
        "branch_closure_readiness_checks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default="pending", nullable=False
        ),
        sa.Column(
            "volunteers_cleared",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "inventory_cleared",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "assistance_cleared",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "checklist_notes", postgresql.JSONB(astext_type=sa.Text()), nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_closure_readiness_branch_id",
        "branch_closure_readiness_checks",
        ["branch_id"],
    )


def downgrade() -> None:
    """Drop lifecycle and standby tables in reverse dependency order."""
    tables = [
        "branch_closure_readiness_checks",
        "organization_standby_periods",
        "organization_activity_logs",
    ]
    if not context.is_offline_mode():
        bind = op.get_bind()
        insp = sa.inspect(bind)
        for table in tables:
            if insp.has_table(table):
                op.drop_table(table)
    else:
        for table in tables:
            op.drop_table(table)
