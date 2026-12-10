"""MT-07 Increment 3: Assistance Delivery, Evidence, Human Verification, and Verified Impact Records.

Revision ID: 0025_mt07_assistance_delivery_and_impact
Revises: 0024_mt07_volunteer_assignment_coordination
Create Date: 2026-12-10 15:00:00.000000

Additive and reversible migration creating:
- `assistance_deliveries`
- `delivery_evidence`
- `delivery_verifications`
- `need_impact_records` (with partial unique index `uq_need_impact_active_delivery`)
- `delivery_audit_logs`
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0025_mt07_assistance_delivery_and_impact"
down_revision: str | Sequence[str] | None = (
    "0024_mt07_volunteer_assignment_coordination"
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DELIVERY_STATUS_CHECK = (
    "status IN ('draft', 'dispatched', 'delivered_awaiting_verification', "
    "'partially_delivered', 'verified', 'failed', 'disputed', 'cancelled')"
)
_REPORTED_OUTCOME_CHECK = (
    "reported_outcome IS NULL OR reported_outcome IN ('full', 'partial', 'failed')"
)
_EVIDENCE_KIND_CHECK = "evidence_kind IN ('confirmation_document', 'photograph', 'receipt_acknowledgement', 'other')"
_EVIDENCE_REVIEW_CHECK = "review_status IN ('pending', 'accepted', 'rejected')"
_VERIFICATION_DECISION_CHECK = (
    "decision IN ('approve_full', 'approve_partial', 'reject', 'mark_disputed', "
    "'request_evidence', 'reversed', 'corrected')"
)


def _is_offline_mode() -> bool:
    try:
        return context.is_offline_mode()
    except NameError, AttributeError:
        return False


def _has_table(table_name: str) -> bool:
    if _is_offline_mode():
        return False
    inspector = sa.inspect(op.get_bind())
    return inspector.has_table(table_name)


def upgrade() -> None:
    if not _has_table("assistance_deliveries"):
        op.create_table(
            "assistance_deliveries",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column("delivery_code", sa.String(length=40), nullable=False),
            sa.Column(
                "need_id",
                sa.Uuid(),
                sa.ForeignKey("community_needs.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "collaboration_id",
                sa.Uuid(),
                sa.ForeignKey("need_collaborations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "volunteer_assignment_id",
                sa.Uuid(),
                sa.ForeignKey("volunteer_assignments.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "organization_id",
                sa.Uuid(),
                sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "branch_id",
                sa.Uuid(),
                sa.ForeignKey("organization_branches.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("category", sa.String(length=64), nullable=False),
            sa.Column("resource_name", sa.String(length=200), nullable=False),
            sa.Column("unit", sa.String(length=64), nullable=False),
            sa.Column("expected_quantity", sa.Float(), nullable=False),
            sa.Column(
                "dispatched_quantity",
                sa.Float(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("reported_delivered_quantity", sa.Float(), nullable=True),
            sa.Column(
                "verified_delivered_quantity",
                sa.Float(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("reported_outcome", sa.String(length=32), nullable=True),
            sa.Column(
                "status",
                sa.String(length=40),
                nullable=False,
                server_default=sa.text("'draft'"),
            ),
            sa.Column(
                "additional_evidence_requested",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column("evidence_request_note", sa.Text(), nullable=True),
            sa.Column("delivery_notes", sa.Text(), nullable=True),
            sa.Column("dispatch_notes", sa.Text(), nullable=True),
            sa.Column("report_notes", sa.Text(), nullable=True),
            sa.Column("cancellation_reason", sa.Text(), nullable=True),
            sa.Column("dispute_reason", sa.Text(), nullable=True),
            sa.Column(
                "created_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "dispatched_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "reported_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "verified_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "cancelled_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("dispatch_timestamp", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "delivery_report_timestamp", sa.DateTime(timezone=True), nullable=True
            ),
            sa.Column(
                "verification_timestamp", sa.DateTime(timezone=True), nullable=True
            ),
            sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "version",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("1"),
            ),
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
                _DELIVERY_STATUS_CHECK, name="ck_assistance_deliveries_status_valid"
            ),
            sa.CheckConstraint(
                _REPORTED_OUTCOME_CHECK,
                name="ck_assistance_deliveries_reported_outcome_valid",
            ),
            sa.CheckConstraint(
                "expected_quantity > 0",
                name="ck_assistance_deliveries_expected_qty_positive",
            ),
            sa.CheckConstraint(
                "dispatched_quantity >= 0",
                name="ck_assistance_deliveries_dispatched_qty_nonneg",
            ),
            sa.CheckConstraint(
                "reported_delivered_quantity IS NULL OR reported_delivered_quantity >= 0",
                name="ck_assistance_deliveries_reported_qty_nonneg",
            ),
            sa.CheckConstraint(
                "verified_delivered_quantity >= 0",
                name="ck_assistance_deliveries_verified_qty_nonneg",
            ),
            sa.CheckConstraint(
                "version >= 1", name="ck_assistance_deliveries_version_positive"
            ),
        )
        op.create_index(
            "ix_assistance_deliveries_need_id", "assistance_deliveries", ["need_id"]
        )
        op.create_index(
            "ix_assistance_deliveries_collab_id",
            "assistance_deliveries",
            ["collaboration_id"],
        )
        op.create_index(
            "ix_assistance_deliveries_assignment_id",
            "assistance_deliveries",
            ["volunteer_assignment_id"],
        )
        op.create_index(
            "ix_assistance_deliveries_org_status",
            "assistance_deliveries",
            ["organization_id", "status"],
        )
        op.create_index(
            "ix_assistance_deliveries_branch_id",
            "assistance_deliveries",
            ["branch_id"],
        )
        op.create_index(
            "ix_assistance_deliveries_code",
            "assistance_deliveries",
            ["delivery_code"],
            unique=True,
        )

    if not _has_table("delivery_evidence"):
        op.create_table(
            "delivery_evidence",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column(
                "delivery_id",
                sa.Uuid(),
                sa.ForeignKey("assistance_deliveries.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "organization_id",
                sa.Uuid(),
                sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "uploaded_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "evidence_kind",
                sa.String(length=40),
                nullable=False,
                server_default=sa.text("'confirmation_document'"),
            ),
            sa.Column("file_name", sa.String(length=255), nullable=False),
            sa.Column("mime_type", sa.String(length=100), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False),
            sa.Column("checksum_sha256", sa.String(length=128), nullable=False),
            sa.Column("storage_key", sa.String(length=512), nullable=False),
            sa.Column("caption", sa.String(length=500), nullable=True),
            sa.Column(
                "review_status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'pending'"),
            ),
            sa.Column(
                "reviewed_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.CheckConstraint(
                _EVIDENCE_KIND_CHECK, name="ck_delivery_evidence_kind_valid"
            ),
            sa.CheckConstraint(
                _EVIDENCE_REVIEW_CHECK, name="ck_delivery_evidence_review_status_valid"
            ),
            sa.CheckConstraint(
                "file_size_bytes > 0", name="ck_delivery_evidence_size_positive"
            ),
        )
        op.create_index(
            "ix_delivery_evidence_delivery_id", "delivery_evidence", ["delivery_id"]
        )
        op.create_index(
            "ix_delivery_evidence_org_id", "delivery_evidence", ["organization_id"]
        )

    if not _has_table("delivery_verifications"):
        op.create_table(
            "delivery_verifications",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column(
                "delivery_id",
                sa.Uuid(),
                sa.ForeignKey("assistance_deliveries.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "organization_id",
                sa.Uuid(),
                sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "verifier_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("verifier_role", sa.String(length=64), nullable=False),
            sa.Column("decision", sa.String(length=40), nullable=False),
            sa.Column("previous_status", sa.String(length=40), nullable=False),
            sa.Column("resulting_status", sa.String(length=40), nullable=False),
            sa.Column(
                "verified_quantity",
                sa.Float(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("reviewed_evidence_ids", sa.JSON(), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.CheckConstraint(
                _VERIFICATION_DECISION_CHECK,
                name="ck_delivery_verifications_decision_valid",
            ),
            sa.CheckConstraint(
                "verified_quantity >= 0", name="ck_delivery_verifications_qty_nonneg"
            ),
        )
        op.create_index(
            "ix_delivery_verifications_delivery_id",
            "delivery_verifications",
            ["delivery_id", "created_at"],
        )
        op.create_index(
            "ix_delivery_verifications_org_id",
            "delivery_verifications",
            ["organization_id"],
        )

    if not _has_table("need_impact_records"):
        op.create_table(
            "need_impact_records",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column(
                "need_id",
                sa.Uuid(),
                sa.ForeignKey("community_needs.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "collaboration_id",
                sa.Uuid(),
                sa.ForeignKey("need_collaborations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "delivery_id",
                sa.Uuid(),
                sa.ForeignKey("assistance_deliveries.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "verification_id",
                sa.Uuid(),
                sa.ForeignKey("delivery_verifications.id", ondelete="RESTRICT"),
                nullable=False,
                unique=True,
            ),
            sa.Column(
                "organization_id",
                sa.Uuid(),
                sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "branch_id",
                sa.Uuid(),
                sa.ForeignKey("organization_branches.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("category", sa.String(length=64), nullable=False),
            sa.Column("resource_name", sa.String(length=200), nullable=False),
            sa.Column("unit", sa.String(length=64), nullable=False),
            sa.Column("verified_quantity", sa.Float(), nullable=False),
            sa.Column(
                "is_partial",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column(
                "verified_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "is_reversed",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
            sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "reversed_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("reversal_reason", sa.Text(), nullable=True),
            sa.Column(
                "supersedes_record_id",
                sa.Uuid(),
                sa.ForeignKey("need_impact_records.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
            sa.CheckConstraint(
                "verified_quantity > 0", name="ck_need_impact_records_qty_positive"
            ),
        )
        op.create_index(
            "ix_need_impact_records_need_id", "need_impact_records", ["need_id"]
        )
        op.create_index(
            "ix_need_impact_records_collab_id",
            "need_impact_records",
            ["collaboration_id"],
        )
        op.create_index(
            "ix_need_impact_records_org_branch",
            "need_impact_records",
            ["organization_id", "branch_id"],
        )
        op.create_index(
            "ix_need_impact_records_category_verified",
            "need_impact_records",
            ["category", "verified_at"],
        )
        op.create_index(
            "uq_need_impact_active_delivery",
            "need_impact_records",
            ["delivery_id"],
            unique=True,
            postgresql_where=sa.text("is_reversed IS FALSE"),
            sqlite_where=sa.text("is_reversed = 0"),
        )

    if not _has_table("delivery_audit_logs"):
        op.create_table(
            "delivery_audit_logs",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column(
                "delivery_id",
                sa.Uuid(),
                sa.ForeignKey("assistance_deliveries.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "need_id",
                sa.Uuid(),
                sa.ForeignKey("community_needs.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "collaboration_id",
                sa.Uuid(),
                sa.ForeignKey("need_collaborations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "organization_id",
                sa.Uuid(),
                sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "branch_id",
                sa.Uuid(),
                sa.ForeignKey("organization_branches.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "actor_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column("actor_role", sa.String(length=64), nullable=False),
            sa.Column("action", sa.String(length=64), nullable=False),
            sa.Column("from_state", sa.String(length=40), nullable=True),
            sa.Column("to_state", sa.String(length=40), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column(
                "details",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'{}'"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
        op.create_index(
            "ix_delivery_audit_logs_delivery_created",
            "delivery_audit_logs",
            ["delivery_id", "created_at"],
        )
        op.create_index(
            "ix_delivery_audit_logs_need_created",
            "delivery_audit_logs",
            ["need_id", "created_at"],
        )
        op.create_index(
            "ix_delivery_audit_logs_org_created",
            "delivery_audit_logs",
            ["organization_id", "created_at"],
        )


def downgrade() -> None:
    if _is_offline_mode() or _has_table("delivery_audit_logs"):
        op.drop_table("delivery_audit_logs")
    if _is_offline_mode() or _has_table("need_impact_records"):
        op.drop_table("need_impact_records")
    if _is_offline_mode() or _has_table("delivery_verifications"):
        op.drop_table("delivery_verifications")
    if _is_offline_mode() or _has_table("delivery_evidence"):
        op.drop_table("delivery_evidence")
    if _is_offline_mode() or _has_table("assistance_deliveries"):
        op.drop_table("assistance_deliveries")
