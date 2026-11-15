"""WP6-C NGO Governance, Ownership & Invitations schema.

Revision ID: 0008_wp6_c_governance_and_invitations
Revises: 0007_wp6_b_onboarding_and_verification
Create Date: 2026-11-15 15:00:00.000000

Creates organization_owners, organization_admin_invitations, ownership_transfer_requests,
governance_approvals, organization_governance_policies, organization_governance_history,
and organization_outbox_events tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008_wp6_c_governance_and_invitations"
down_revision: str | Sequence[str] | None = "0007_wp6_b_onboarding_and_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create governance and invitations tables, constraints, and indexes."""
    # ------------------------------------------------------------------
    # 1. organization_owners
    # ------------------------------------------------------------------
    op.create_table(
        "organization_owners",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("is_primary_representative", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("appointed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("appointed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["appointed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("status IN ('active', 'removed', 'transferred')", name="ck_owner_status_valid"),
    )
    op.create_index("ix_organization_owners_organization_id", "organization_owners", ["organization_id"])
    op.create_index(
        "uq_organization_owner_active",
        "organization_owners",
        ["organization_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_organization_owner_primary",
        "organization_owners",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND is_primary_representative IS TRUE"),
    )

    # ------------------------------------------------------------------
    # 2. organization_admin_invitations
    # ------------------------------------------------------------------
    op.create_table(
        "organization_admin_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("intended_role", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("intended_user_id", sa.Uuid(), nullable=True),
        sa.Column("personal_message", sa.Text(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["branch_id"], ["organization_branches.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["intended_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["revoked_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_organization_admin_invitations_token_hash"),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'expired', 'revoked')",
            name="ck_invitation_status_valid",
        ),
    )
    op.create_index("ix_organization_admin_invitations_org_id", "organization_admin_invitations", ["organization_id"])
    op.create_index("ix_organization_admin_invitations_recipient_email", "organization_admin_invitations", ["recipient_email"])

    # ------------------------------------------------------------------
    # 3. ownership_transfer_requests
    # ------------------------------------------------------------------
    op.create_table(
        "ownership_transfer_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("current_owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("proposed_owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="submitted", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approval_mode", sa.String(length=32), server_default="single", nullable=False),
        sa.Column("governance_policy_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("initiated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["current_owner_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["proposed_owner_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("current_owner_user_id <> proposed_owner_user_id", name="ck_distinct_owners"),
    )

    # ------------------------------------------------------------------
    # 4. governance_approvals
    # ------------------------------------------------------------------
    op.create_table(
        "governance_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transfer_request_id", sa.Uuid(), nullable=False),
        sa.Column("approver_user_id", sa.Uuid(), nullable=False),
        sa.Column("approval_type", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["transfer_request_id"], ["ownership_transfer_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transfer_request_id", "approver_user_id", "approval_type", name="uq_transfer_approval_record"),
    )

    # ------------------------------------------------------------------
    # 5. organization_governance_policies
    # ------------------------------------------------------------------
    op.create_table(
        "organization_governance_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("approval_mode", sa.String(length=32), server_default="single", nullable=False),
        sa.Column("required_quorum", sa.Integer(), server_default="1", nullable=False),
        sa.Column("allow_transfer_without_platform_approval", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "version", name="uq_org_policy_version"),
    )

    # ------------------------------------------------------------------
    # 6. organization_governance_history
    # ------------------------------------------------------------------
    op.create_table(
        "organization_governance_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )

    # ------------------------------------------------------------------
    # 7. organization_outbox_events
    # ------------------------------------------------------------------
    op.create_table(
        "organization_outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_name", sa.String(length=128), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    """Drop governance and invitations tables in reverse dependency order."""
    op.drop_table("organization_outbox_events")
    op.drop_table("organization_governance_history")
    op.drop_table("organization_governance_policies")
    op.drop_table("governance_approvals")
    op.drop_table("ownership_transfer_requests")
    op.drop_table("organization_admin_invitations")
    op.drop_table("organization_owners")
