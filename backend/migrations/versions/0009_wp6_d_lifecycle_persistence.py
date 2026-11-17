"""WP6-D Organization Lifecycle Persistence schema.

Revision ID: 0009_wp6_d_lifecycle_persistence
Revises: 0008_wp6_c_governance_and_invitations
Create Date: 2026-11-16 11:00:00.000000

Creates eight lifecycle-owned persistence tables:
1. lifecycle_entity_states: current lifecycle state and independent inactivity clocks
2. lifecycle_activity_events: immutable qualifying/non-qualifying activity event log (unique event_id)
3. lifecycle_standby_records: standby durations, automatic resumption, and extension approvals
4. lifecycle_reactivation_requests: formal reactivation workflows and reverification audit
5. lifecycle_closure_assessments: immutable snapshot history of closure obligations
6. lifecycle_reminder_logs: idempotent milestone delivery logs per lifecycle clock
7. lifecycle_audit_events: append-only immutable state transition and governance audit trail
8. lifecycle_outbox_messages: transactional outbox for durable lifecycle event publication
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009_wp6_d_lifecycle_persistence"
down_revision: str | Sequence[str] | None = "0008_wp6_c_governance_and_invitations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create all seven lifecycle-owned tables, constraints, and indexes."""
    # ------------------------------------------------------------------
    # 1. lifecycle_entity_states
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_entity_states",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("current_state", sa.String(length=32), nullable=False),
        sa.Column(
            "last_meaningful_activity_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lifecycle_entity_states")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_entity_states_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_entity_states_branch_id_organization_branches"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "current_state IN ('active', 'standby', 'inactive', 'suspended', 'closure_pending', 'closed', 'pending_activation')",
            name="ck_lifecycle_entity_states_current_state_valid",
        ),
    )
    op.create_index(
        op.f("ix_lifecycle_entity_states_organization_id"),
        "lifecycle_entity_states",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_lifecycle_entity_states_branch_id"),
        "lifecycle_entity_states",
        ["branch_id"],
        unique=False,
    )
    op.create_index(
        "uq_lifecycle_entity_states_organization",
        "lifecycle_entity_states",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("branch_id IS NULL"),
        sqlite_where=sa.text("branch_id IS NULL"),
    )
    op.create_index(
        "uq_lifecycle_entity_states_branch",
        "lifecycle_entity_states",
        ["branch_id"],
        unique=True,
        postgresql_where=sa.text("branch_id IS NOT NULL"),
        sqlite_where=sa.text("branch_id IS NOT NULL"),
    )

    # ------------------------------------------------------------------
    # 2. lifecycle_activity_events
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_activity_events",
        sa.Column("event_id", sa.String(length=255), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("activity_type", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column(
            "source",
            sa.String(length=100),
            server_default=sa.text("'system'"),
            nullable=False,
        ),
        sa.Column("is_qualifying", sa.Boolean(), nullable=False),
        sa.Column(
            "metadata",
            sa.JSON(),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("event_id", name=op.f("pk_lifecycle_activity_events")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_activity_events_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_activity_events_branch_id_organization_branches"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_lifecycle_activity_events_actor_id_users"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_lifecycle_activity_org_occurred",
        "lifecycle_activity_events",
        ["organization_id", "occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_activity_branch_occurred",
        "lifecycle_activity_events",
        ["branch_id", "occurred_at"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # 3. lifecycle_standby_records
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_standby_records",
        sa.Column("standby_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_duration_days", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resumed_reason", sa.Text(), nullable=True),
        sa.Column("extension_requested_days", sa.Integer(), nullable=True),
        sa.Column("extension_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extension_reason", sa.Text(), nullable=True),
        sa.Column("extension_approved", sa.Boolean(), nullable=True),
        sa.Column("extension_reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("extension_reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("extension_review_notes", sa.Text(), nullable=True),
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
        sa.PrimaryKeyConstraint(
            "standby_id", name=op.f("pk_lifecycle_standby_records")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_standby_records_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_standby_records_branch_id_organization_branches"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_lifecycle_standby_records_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["extension_reviewed_by"],
            ["users.id"],
            name=op.f("fk_lifecycle_standby_records_extension_reviewed_by_users"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'resumed', 'expired', 'extended')",
            name="ck_lifecycle_standby_records_status_valid",
        ),
        sa.CheckConstraint(
            "approved_duration_days > 0",
            name="ck_lifecycle_standby_records_approved_duration_positive",
        ),
    )
    op.create_index(
        "uq_lifecycle_standby_active_organization",
        "lifecycle_standby_records",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text(
            "branch_id IS NULL AND status IN ('active', 'extended')"
        ),
        sqlite_where=sa.text("branch_id IS NULL AND status IN ('active', 'extended')"),
    )
    op.create_index(
        "uq_lifecycle_standby_active_branch",
        "lifecycle_standby_records",
        ["branch_id"],
        unique=True,
        postgresql_where=sa.text(
            "branch_id IS NOT NULL AND status IN ('active', 'extended')"
        ),
        sqlite_where=sa.text(
            "branch_id IS NOT NULL AND status IN ('active', 'extended')"
        ),
    )

    # ------------------------------------------------------------------
    # 4. lifecycle_reactivation_requests
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_reactivation_requests",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_information", sa.JSON(), nullable=False),
        sa.Column("document_reference_ids", sa.JSON(), nullable=False),
        sa.Column(
            "reverification_completed",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("reverification_notes", sa.Text(), nullable=True),
        sa.Column("reverified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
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
        sa.PrimaryKeyConstraint(
            "request_id", name=op.f("pk_lifecycle_reactivation_requests")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_reactivation_requests_org_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_reactivation_requests_branch_id_org_branches"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by"],
            ["users.id"],
            name=op.f("fk_lifecycle_reactivation_requests_requested_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_lifecycle_reactivation_requests_reviewed_by_users"),
            ondelete="SET NULL",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')",
            name="ck_lifecycle_reactivation_requests_status_valid",
        ),
    )
    op.create_index(
        "ix_lifecycle_reactivation_status_requested",
        "lifecycle_reactivation_requests",
        ["status", "requested_at"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_reactivation_org_requested",
        "lifecycle_reactivation_requests",
        ["organization_id", "requested_at"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_reactivation_branch_requested",
        "lifecycle_reactivation_requests",
        ["branch_id", "requested_at"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # 5. lifecycle_closure_assessments
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_closure_assessments",
        sa.Column("assessment_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column(
            "active_branches_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "assessment_id", name=op.f("pk_lifecycle_closure_assessments")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_closure_assessments_org_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_closure_assessments_branch_id_org_branches"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "active_branches_count >= 0",
            name="ck_lifecycle_closure_assessments_branches_count_non_negative",
        ),
    )
    op.create_index(
        "ix_lifecycle_closure_org_evaluated",
        "lifecycle_closure_assessments",
        ["organization_id", "evaluated_at"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_closure_branch_evaluated",
        "lifecycle_closure_assessments",
        ["branch_id", "evaluated_at"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # 6. lifecycle_reminder_logs
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_reminder_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("lifecycle_state_id", sa.Uuid(), nullable=False),
        sa.Column("cycle_anchor", sa.DateTime(timezone=True), nullable=False),
        sa.Column("milestone", sa.String(length=16), nullable=False),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("delivery_reference", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lifecycle_reminder_logs")),
        sa.ForeignKeyConstraint(
            ["lifecycle_state_id"],
            ["lifecycle_entity_states.id"],
            name=op.f("fk_lifecycle_reminder_logs_state_id_lifecycle_states"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "milestone IN ('day_30', 'day_14', 'day_7', 'day_1', 'day_0')",
            name="ck_lifecycle_reminder_logs_milestone_valid",
        ),
        sa.UniqueConstraint(
            "lifecycle_state_id",
            "cycle_anchor",
            "milestone",
            name="uq_lifecycle_reminder_cycle_milestone",
        ),
    )

    # ------------------------------------------------------------------
    # 7. lifecycle_audit_events
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_audit_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("event_name", sa.String(length=160), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("previous_state", sa.String(length=32), nullable=True),
        sa.Column("new_state", sa.String(length=32), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("approval_reference", sa.String(length=255), nullable=True),
        sa.Column(
            "source",
            sa.String(length=100),
            server_default=sa.text("'lifecycle_engine'"),
            nullable=False,
        ),
        sa.Column(
            "payload_version",
            sa.String(length=16),
            server_default=sa.text("'1.0'"),
            nullable=False,
        ),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lifecycle_audit_events")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_audit_events_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_audit_events_branch_id_organization_branches"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_lifecycle_audit_events_actor_id_users"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_lifecycle_audit_org_timestamp",
        "lifecycle_audit_events",
        ["organization_id", "timestamp"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_audit_branch_timestamp",
        "lifecycle_audit_events",
        ["branch_id", "timestamp"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_audit_event_name",
        "lifecycle_audit_events",
        ["event_name"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # 8. lifecycle_outbox_messages
    # ------------------------------------------------------------------
    op.create_table(
        "lifecycle_outbox_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(length=255), nullable=False),
        sa.Column("event_name", sa.String(length=160), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column(
            "payload_version",
            sa.String(length=16),
            server_default=sa.text("'1.0'"),
            nullable=False,
        ),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column(
            "attempts",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            server_default=sa.text("5"),
            nullable=False,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lifecycle_outbox_messages")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_lifecycle_outbox_messages_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"],
            ["organization_branches.id"],
            name=op.f("fk_lifecycle_outbox_messages_branch_id_organization_branches"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'published', 'failed')",
            name="ck_lifecycle_outbox_messages_status_valid",
        ),
        sa.CheckConstraint(
            "attempts >= 0",
            name="ck_lifecycle_outbox_messages_attempts_non_negative",
        ),
    )
    op.create_index(
        "ix_lifecycle_outbox_messages_event_id",
        "lifecycle_outbox_messages",
        ["event_id"],
        unique=True,
    )
    op.create_index(
        "ix_lifecycle_outbox_status_retry",
        "lifecycle_outbox_messages",
        ["status", "next_retry_at", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_lifecycle_outbox_org_status",
        "lifecycle_outbox_messages",
        ["organization_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    """Drop lifecycle tables in reverse dependency order."""
    op.drop_index(
        "ix_lifecycle_outbox_org_status", table_name="lifecycle_outbox_messages"
    )
    op.drop_index(
        "ix_lifecycle_outbox_status_retry", table_name="lifecycle_outbox_messages"
    )
    op.drop_index(
        "ix_lifecycle_outbox_messages_event_id", table_name="lifecycle_outbox_messages"
    )
    op.drop_table("lifecycle_outbox_messages")

    op.drop_index("ix_lifecycle_audit_event_name", table_name="lifecycle_audit_events")
    op.drop_index(
        "ix_lifecycle_audit_branch_timestamp", table_name="lifecycle_audit_events"
    )
    op.drop_index(
        "ix_lifecycle_audit_org_timestamp", table_name="lifecycle_audit_events"
    )
    op.drop_table("lifecycle_audit_events")

    op.drop_table("lifecycle_reminder_logs")

    op.drop_index(
        "ix_lifecycle_closure_branch_evaluated",
        table_name="lifecycle_closure_assessments",
    )
    op.drop_index(
        "ix_lifecycle_closure_org_evaluated",
        table_name="lifecycle_closure_assessments",
    )
    op.drop_table("lifecycle_closure_assessments")

    op.drop_index(
        "ix_lifecycle_reactivation_branch_requested",
        table_name="lifecycle_reactivation_requests",
    )
    op.drop_index(
        "ix_lifecycle_reactivation_org_requested",
        table_name="lifecycle_reactivation_requests",
    )
    op.drop_index(
        "ix_lifecycle_reactivation_status_requested",
        table_name="lifecycle_reactivation_requests",
    )
    op.drop_table("lifecycle_reactivation_requests")

    op.drop_index(
        "uq_lifecycle_standby_active_branch",
        table_name="lifecycle_standby_records",
    )
    op.drop_index(
        "uq_lifecycle_standby_active_organization",
        table_name="lifecycle_standby_records",
    )
    op.drop_table("lifecycle_standby_records")

    op.drop_index(
        "ix_lifecycle_activity_branch_occurred",
        table_name="lifecycle_activity_events",
    )
    op.drop_index(
        "ix_lifecycle_activity_org_occurred",
        table_name="lifecycle_activity_events",
    )
    op.drop_table("lifecycle_activity_events")

    op.drop_index(
        "uq_lifecycle_entity_states_branch",
        table_name="lifecycle_entity_states",
    )
    op.drop_index(
        "uq_lifecycle_entity_states_organization",
        table_name="lifecycle_entity_states",
    )
    op.drop_index(
        op.f("ix_lifecycle_entity_states_branch_id"),
        table_name="lifecycle_entity_states",
    )
    op.drop_index(
        op.f("ix_lifecycle_entity_states_organization_id"),
        table_name="lifecycle_entity_states",
    )
    op.drop_table("lifecycle_entity_states")
