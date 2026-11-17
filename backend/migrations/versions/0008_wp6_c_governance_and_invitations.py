"""WP6-C NGO Governance, Ownership & Invitations schema.

Revision ID: 0008_wp6_c_governance_and_invitations
Revises: 0007_wp6_b_onboarding
Create Date: 2026-11-15 14:15:00.000000

Creates organization_owners, organization_admin_invitations, ownership_transfer_requests,
governance_approvals, organization_governance_policies, organization_governance_history,
and organization_outbox_events tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0008_wp6_c_governance_and_invitations"
down_revision: str | Sequence[str] | None = "0007_wp6_b_onboarding"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create governance and invitations tables, constraints, and indexes."""
    if not context.is_offline_mode():
        bind = op.get_bind()
        if bind.dialect.name == "postgresql":
            op.execute(
                sa.text(
                    "ALTER TABLE IF EXISTS alembic_version ALTER COLUMN version_num TYPE VARCHAR(128)"
                )
            )

    # ------------------------------------------------------------------
    # 1. organization_owners
    # ------------------------------------------------------------------
    op.create_table(
        "organization_owners",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "is_primary_representative",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "status", sa.String(length=32), server_default="active", nullable=False
        ),
        sa.Column(
            "appointed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("appointed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("removed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("removal_reason", sa.String(length=255), nullable=True),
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
            ["appointed_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["removed_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('active', 'removed', 'transferred')",
            name="ck_owner_status_valid",
        ),
    )
    op.create_index("ix_org_owners_org_id", "organization_owners", ["organization_id"])
    op.create_index("ix_org_owners_user_id", "organization_owners", ["user_id"])
    op.create_index(
        "ix_org_owners_org_user_active",
        "organization_owners",
        ["organization_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index("ix_organization_owners_status", "organization_owners", ["status"])

    # ------------------------------------------------------------------
    # 2. organization_admin_invitations
    # ------------------------------------------------------------------
    op.create_table(
        "organization_admin_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("intended_user_id", sa.Uuid(), nullable=True),
        sa.Column("intended_role", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=True),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default="pending", nullable=False
        ),
        sa.Column("personal_message", sa.String(length=1000), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revocation_reason", sa.String(length=500), nullable=True),
        sa.Column("resend_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_resent_at", sa.DateTime(timezone=True), nullable=True),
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
            ["branch_id"], ["organization_branches.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["intended_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "token_hash", name="uq_organization_admin_invitations_token_hash"
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'expired', 'revoked')",
            name="ck_invitation_status_valid",
        ),
    )
    op.create_index(
        "ix_organization_admin_invitations_organization_id",
        "organization_admin_invitations",
        ["organization_id"],
    )
    op.create_index(
        "ix_organization_admin_invitations_recipient_email",
        "organization_admin_invitations",
        ["recipient_email"],
    )
    op.create_index(
        "ix_organization_admin_invitations_status",
        "organization_admin_invitations",
        ["status"],
    )

    # ------------------------------------------------------------------
    # 3. ownership_transfer_requests
    # ------------------------------------------------------------------
    op.create_table(
        "ownership_transfer_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("current_owner_id", sa.Uuid(), nullable=False),
        sa.Column("proposed_owner_id", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=64), server_default="submitted", nullable=False
        ),
        sa.Column("policy_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "approval_mode",
            sa.String(length=32),
            server_default="single_approver",
            nullable=False,
        ),
        sa.Column(
            "required_approvals", sa.Integer(), server_default="1", nullable=False
        ),
        sa.Column(
            "current_approval_count", sa.Integer(), server_default="0", nullable=False
        ),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.String(length=1000), nullable=True),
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
            ["current_owner_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["proposed_owner_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "current_owner_id <> proposed_owner_id", name="ck_distinct_owners"
        ),
    )
    op.create_index(
        "ix_transfer_requests_org_id",
        "ownership_transfer_requests",
        ["organization_id"],
    )
    op.create_index(
        "ix_transfer_requests_status", "ownership_transfer_requests", ["status"]
    )
    op.create_index(
        "ix_ownership_transfer_requests_current_owner_id",
        "ownership_transfer_requests",
        ["current_owner_id"],
    )
    op.create_index(
        "ix_ownership_transfer_requests_proposed_owner_id",
        "ownership_transfer_requests",
        ["proposed_owner_id"],
    )

    # ------------------------------------------------------------------
    # 4. governance_approvals
    # ------------------------------------------------------------------
    op.create_table(
        "governance_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transfer_request_id", sa.Uuid(), nullable=False),
        sa.Column(
            "approval_type",
            sa.String(length=32),
            server_default="organization_owner",
            nullable=False,
        ),
        sa.Column("approver_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "decision", sa.String(length=32), server_default="pending", nullable=False
        ),
        sa.Column("comments", sa.String(length=1000), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["transfer_request_id"],
            ["ownership_transfer_requests.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["approver_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "transfer_request_id",
            "approver_user_id",
            name="ix_gov_approvals_request_approver",
        ),
    )
    op.create_index(
        "ix_governance_approvals_decision", "governance_approvals", ["decision"]
    )
    op.create_index(
        "ix_governance_approvals_approval_type",
        "governance_approvals",
        ["approval_type"],
    )

    # ------------------------------------------------------------------
    # 5. organization_governance_policies
    # ------------------------------------------------------------------
    op.create_table(
        "organization_governance_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("policy_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "approval_mode",
            sa.String(length=32),
            server_default="single_approver",
            nullable=False,
        ),
        sa.Column("quorum_percentage", sa.Integer(), nullable=True),
        sa.Column("min_approvers", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "require_platform_admin_approval",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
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
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_gov_policies_org_active",
        "organization_governance_policies",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "ix_organization_governance_policies_organization_id",
        "organization_governance_policies",
        ["organization_id"],
    )

    # ------------------------------------------------------------------
    # 6. organization_governance_history
    # ------------------------------------------------------------------
    op.create_table(
        "organization_governance_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("target_user_id", sa.Uuid(), nullable=True),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["target_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_gov_history_org_id", "organization_governance_history", ["organization_id"]
    )
    op.create_index(
        "ix_gov_history_created_at", "organization_governance_history", ["created_at"]
    )
    op.create_index(
        "ix_organization_governance_history_event_type",
        "organization_governance_history",
        ["event_type"],
    )

    # ------------------------------------------------------------------
    # 7. organization_outbox_events
    # ------------------------------------------------------------------
    op.create_table(
        "organization_outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column(
            "schema_version", sa.String(length=16), server_default="1.0", nullable=False
        ),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default="pending", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_org_outbox_org_id", "organization_outbox_events", ["organization_id"]
    )
    op.create_index("ix_org_outbox_status", "organization_outbox_events", ["status"])
    op.create_index(
        "ix_organization_outbox_events_event_name",
        "organization_outbox_events",
        ["event_name"],
    )


def downgrade() -> None:
    """Drop governance and invitations tables in reverse dependency order."""
    tables = [
        "organization_outbox_events",
        "organization_governance_history",
        "organization_governance_policies",
        "governance_approvals",
        "ownership_transfer_requests",
        "organization_admin_invitations",
        "organization_owners",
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
