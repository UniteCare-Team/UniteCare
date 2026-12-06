"""WP7 Needs Officer Workspace schema and role extensions.

Revision ID: 0012_wp7_needs_officer_workspace
Revises: 0011_needs_and_collaboration
Create Date: 2026-12-05 13:00:00.000000

Purely additive and reversible migration:
1. Extends role_code CHECK constraints on user_role_grants and
   organization_membership_requests to support 'needs_officer' and 'field_coordinator'.
2. Adds formal Need workflow, privacy scoping, skills, manpower, contact, and approval
   columns + justified indexes to existing community_needs table (preserving existing Need Pool rows).
3. Creates minimal WP7 operational tables:
   - ngo_need_approval_policies
   - field_submissions
   - field_submission_attachments
   - assessment_groups
   - assessment_group_submissions
   - need_source_submissions
   - need_approval_records
   - need_collaboration_requests
   - needs_officer_audit_logs
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0012_wp7_needs_officer_workspace"
down_revision: str | Sequence[str] | None = "0011_needs_and_collaboration"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply additive WP7 Needs Officer Workspace schema changes."""
    # 1. Extend role CHECK constraints on PostgreSQL (SQLite uses model-level checks on create)
    if not context.is_offline_mode():
        bind = op.get_bind()
        if bind.dialect.name == "postgresql":
            # Dynamically drop existing role CHECK constraints regardless of SQLAlchemy truncation
            op.execute(
                sa.text(
                    """
                    DO $$
                    DECLARE
                        con_name text;
                    BEGIN
                        FOR con_name IN
                            SELECT c.conname
                            FROM pg_constraint c
                            JOIN pg_class t ON c.conrelid = t.oid
                            WHERE t.relname = 'user_role_grants'
                              AND c.contype = 'c'
                              AND pg_get_constraintdef(c.oid) LIKE '%role_code%'
                        LOOP
                            EXECUTE format('ALTER TABLE user_role_grants DROP CONSTRAINT %I', con_name);
                        END LOOP;

                        FOR con_name IN
                            SELECT c.conname
                            FROM pg_constraint c
                            JOIN pg_class t ON c.conrelid = t.oid
                            WHERE t.relname = 'organization_membership_requests'
                              AND c.contype = 'c'
                              AND pg_get_constraintdef(c.oid) LIKE '%requested_role%'
                        LOOP
                            EXECUTE format('ALTER TABLE organization_membership_requests DROP CONSTRAINT %I', con_name);
                        END LOOP;
                    END $$;
                    """
                )
            )
            op.create_check_constraint(
                "ck_user_role_grants_role_code_valid",
                "user_role_grants",
                "role_code IN ("
                "'platform_admin', 'ngo_owner', 'ngo_hq_admin', 'branch_admin', "
                "'department_operations_manager', 'finance_manager', "
                "'needs_officer', 'field_coordinator', 'volunteer', "
                "'independent_social_worker', 'field_reporter', 'donor', "
                "'government_district', 'government_state', 'government_central')",
            )
            op.create_check_constraint(
                "ck_user_role_grants_role_scope_valid",
                "user_role_grants",
                "("
                "role_code IN ('platform_admin', 'independent_social_worker', 'field_reporter', 'donor') AND scope_type = 'platform' OR "
                "role_code IN ('ngo_owner', 'ngo_hq_admin') AND scope_type = 'organization' OR "
                "role_code = 'branch_admin' AND scope_type = 'branch' OR "
                "role_code IN ('department_operations_manager', 'finance_manager', 'needs_officer', 'field_coordinator') AND scope_type IN ('organization', 'branch') OR "
                "role_code = 'volunteer' AND scope_type IN ('platform', 'organization', 'branch') OR "
                "role_code IN ('government_district', 'government_state', 'government_central') AND scope_type = 'government_jurisdiction'"
                ")",
            )
            op.create_check_constraint(
                "ck_membership_request_role_valid",
                "organization_membership_requests",
                "requested_role IN ('ngo_hq_admin', 'branch_admin', 'department_operations_manager', "
                "'finance_manager', 'needs_officer', 'field_coordinator', 'volunteer')",
            )

    # 2. Extend community_needs with additive workflow & formal need fields
    with op.batch_alter_table("community_needs") as batch_op:
        batch_op.add_column(
            sa.Column(
                "visibility_scope",
                sa.String(length=32),
                server_default="public_pool",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "workflow_status",
                sa.String(length=40),
                server_default="approved",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("branch_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("assessment_group_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("parent_internal_need_id", sa.Uuid(), nullable=True)
        )
        batch_op.add_column(sa.Column("address_line", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "required_skills",
                sa.JSON(),
                server_default=sa.text("'[]'"),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "manpower_required",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("min_manpower_required", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("contact_name", sa.String(length=255), nullable=True)
        )
        batch_op.add_column(
            sa.Column("contact_phone", sa.String(length=32), nullable=True)
        )
        batch_op.add_column(
            sa.Column("contact_email", sa.String(length=320), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "is_sensitive_or_high_impact",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "required_approvals_count",
                sa.Integer(),
                server_default="1",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column(
                "submitted_for_approval_at",
                sa.DateTime(timezone=True),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("approved_by_user_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column("rejection_or_return_reason", sa.Text(), nullable=True)
        )
        batch_op.add_column(sa.Column("ai_provenance", sa.JSON(), nullable=True))
        batch_op.create_foreign_key(
            "fk_community_needs_branch_id",
            "organization_branches",
            ["branch_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_community_needs_parent_internal",
            "community_needs",
            ["parent_internal_need_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_foreign_key(
            "fk_community_needs_approved_by",
            "users",
            ["approved_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_check_constraint(
            "community_needs_visibility_scope_valid",
            "visibility_scope IN ('public_pool', 'ngo_internal')",
        )
        batch_op.create_check_constraint(
            "community_needs_workflow_status_valid",
            "workflow_status IN ('draft', 'pending_approval', 'awaiting_additional_approval', "
            "'returned_for_correction', 'approved', 'rejected')",
        )

    op.create_index("ix_community_needs_branch_id", "community_needs", ["branch_id"])
    op.create_index(
        "ix_community_needs_visibility_status",
        "community_needs",
        ["visibility_scope", "workflow_status", "status"],
    )
    op.create_index(
        "ix_community_needs_org_workflow",
        "community_needs",
        ["submitting_organization_id", "workflow_status"],
    )

    # 3. Create ngo_need_approval_policies
    op.create_table(
        "ngo_need_approval_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column(
            "ordinary_required_approvers",
            sa.Integer(),
            server_default="1",
            nullable=False,
        ),
        sa.Column(
            "sensitive_required_approvers",
            sa.Integer(),
            server_default="2",
            nullable=False,
        ),
        sa.Column(
            "require_additional_approval_for_critical",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "high_manpower_threshold",
            sa.Integer(),
            server_default="25",
            nullable=True,
        ),
        sa.Column(
            "allow_ngo_admin_additional_approval",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "allow_self_approval_ordinary",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["updated_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
        sa.CheckConstraint(
            "ordinary_required_approvers >= 1 AND ordinary_required_approvers <= 2",
            name="ck_need_policy_ordinary_approvers",
        ),
        sa.CheckConstraint(
            "sensitive_required_approvers >= 1 AND sensitive_required_approvers <= 2",
            name="ck_need_policy_sensitive_approvers",
        ),
        sa.CheckConstraint(
            "high_manpower_threshold IS NULL OR high_manpower_threshold >= 1",
            name="ck_need_policy_manpower_threshold",
        ),
    )

    # 4. Create field_submissions
    op.create_table(
        "field_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("submitter_role", sa.String(length=64), nullable=False),
        sa.Column("submitter_membership_ref", sa.String(length=100), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("locality", sa.String(length=150), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=100), nullable=True),
        sa.Column("state_province", sa.String(length=100), nullable=False),
        sa.Column(
            "country_code", sa.String(length=2), server_default="IN", nullable=False
        ),
        sa.Column("address_line", sa.Text(), nullable=True),
        sa.Column("affected_people_count", sa.Integer(), nullable=True),
        sa.Column("affected_families_count", sa.Integer(), nullable=True),
        sa.Column(
            "urgency", sa.String(length=16), server_default="medium", nullable=False
        ),
        sa.Column("source_of_information", sa.String(length=255), nullable=True),
        sa.Column("additional_notes", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.String(length=32), server_default="submitted", nullable=False
        ),
        sa.Column("duplicate_of_submission_id", sa.Uuid(), nullable=True),
        sa.Column("duplicate_reason", sa.Text(), nullable=True),
        sa.Column("linked_need_id", sa.Uuid(), nullable=True),
        sa.Column(
            "is_follow_up", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("clarification_request_notes", sa.Text(), nullable=True),
        sa.Column("clarification_response_notes", sa.Text(), nullable=True),
        sa.Column(
            "clarification_responded_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ai_extraction_result", sa.JSON(), nullable=True),
        sa.Column(
            "submitted_at",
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
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["duplicate_of_submission_id"],
            ["field_submissions.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["linked_need_id"], ["community_needs.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('submitted', 'under_review', 'clarification_required', "
            "'processed', 'rejected', 'duplicate_linked')",
            name="ck_field_submissions_status_valid",
        ),
        sa.CheckConstraint(
            "urgency IN ('low', 'medium', 'high', 'critical')",
            name="ck_field_submissions_urgency_valid",
        ),
        sa.CheckConstraint(
            "affected_people_count IS NULL OR affected_people_count >= 0",
            name="ck_field_submissions_people_nonneg",
        ),
        sa.CheckConstraint(
            "affected_families_count IS NULL OR affected_families_count >= 0",
            name="ck_field_submissions_families_nonneg",
        ),
    )
    op.create_index(
        "ix_field_submissions_org_status",
        "field_submissions",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_field_submissions_org_branch_status",
        "field_submissions",
        ["organization_id", "branch_id", "status"],
    )
    op.create_index(
        "ix_field_submissions_org_urgency",
        "field_submissions",
        ["organization_id", "urgency"],
    )
    op.create_index(
        "ix_field_submissions_org_submitted_at",
        "field_submissions",
        ["organization_id", "submitted_at"],
    )
    op.create_index(
        "ix_field_submissions_linked_need", "field_submissions", ["linked_need_id"]
    )

    # 5. Create field_submission_attachments
    op.create_table(
        "field_submission_attachments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "attachment_kind",
            sa.String(length=32),
            server_default="supporting_document",
            nullable=False,
        ),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=120), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(length=500), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("caption", sa.String(length=255), nullable=True),
        sa.Column("geo_latitude", sa.Float(), nullable=True),
        sa.Column("geo_longitude", sa.Float(), nullable=True),
        sa.Column("geo_captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("geo_location_label", sa.String(length=255), nullable=True),
        sa.Column("is_private", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["field_submissions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "attachment_kind IN ('form_document', 'photograph', 'geo_tagged_photograph', 'supporting_document')",
            name="ck_field_submission_attachments_kind_valid",
        ),
        sa.CheckConstraint(
            "file_size_bytes > 0",
            name="ck_field_submission_attachments_size_pos",
        ),
    )
    op.create_index(
        "ix_field_submission_attachments_submission",
        "field_submission_attachments",
        ["submission_id"],
    )
    op.create_index(
        "ix_field_submission_attachments_org",
        "field_submission_attachments",
        ["organization_id"],
    )

    # 6. Create assessment_groups & assessment_group_submissions
    op.create_table(
        "assessment_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("locality", sa.String(length=200), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.String(length=32), server_default="open", nullable=False
        ),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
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
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('open', 'in_review', 'draft_created', 'closed')",
            name="ck_assessment_groups_status_valid",
        ),
    )
    op.create_index(
        "ix_assessment_groups_org_status",
        "assessment_groups",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_assessment_groups_org_branch",
        "assessment_groups",
        ["organization_id", "branch_id"],
    )

    op.create_table(
        "assessment_group_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column(
            "relation_type",
            sa.String(length=32),
            server_default="supporting",
            nullable=False,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("added_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "added_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["group_id"], ["assessment_groups.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["field_submissions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["added_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "submission_id", name="uq_group_submission"),
        sa.CheckConstraint(
            "relation_type IN ('primary', 'supporting', 'follow_up', 'duplicate', 'kept_separate')",
            name="ck_group_submission_relation_valid",
        ),
    )
    op.create_index(
        "ix_assessment_group_submissions_group",
        "assessment_group_submissions",
        ["group_id"],
    )
    op.create_index(
        "ix_assessment_group_submissions_submission",
        "assessment_group_submissions",
        ["submission_id"],
    )

    # 7. Create need_source_submissions
    op.create_table(
        "need_source_submissions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("need_id", sa.Uuid(), nullable=False),
        sa.Column("submission_id", sa.Uuid(), nullable=False),
        sa.Column(
            "link_type",
            sa.String(length=32),
            server_default="source_evidence",
            nullable=False,
        ),
        sa.Column("linked_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "linked_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["need_id"], ["community_needs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["submission_id"], ["field_submissions.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["linked_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "need_id", "submission_id", name="uq_need_source_submission"
        ),
        sa.CheckConstraint(
            "link_type IN ('source_evidence', 'follow_up', 'duplicate_reference')",
            name="ck_need_source_link_type_valid",
        ),
    )
    op.create_index(
        "ix_need_source_submissions_need", "need_source_submissions", ["need_id"]
    )
    op.create_index(
        "ix_need_source_submissions_submission",
        "need_source_submissions",
        ["submission_id"],
    )

    # 8. Create need_approval_records
    op.create_table(
        "need_approval_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("need_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("step_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("approver_user_id", sa.Uuid(), nullable=False),
        sa.Column("approver_role", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("policy_applied", sa.String(length=120), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["need_id"], ["community_needs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["approver_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "decision IN ('approved', 'returned_for_correction', 'rejected')",
            name="ck_need_approval_decision_valid",
        ),
        sa.CheckConstraint(
            "step_number >= 1 AND step_number <= 2",
            name="ck_need_approval_step",
        ),
    )
    op.create_index(
        "ix_need_approval_records_need", "need_approval_records", ["need_id"]
    )
    op.create_index(
        "ix_need_approval_records_org", "need_approval_records", ["organization_id"]
    )

    # 9. Create need_collaboration_requests
    op.create_table(
        "need_collaboration_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("source_need_id", sa.Uuid(), nullable=False),
        sa.Column("pool_need_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("assistance_sought", sa.Text(), nullable=False),
        sa.Column(
            "assistance_type",
            sa.String(length=32),
            server_default="mixed",
            nullable=False,
        ),
        sa.Column(
            "requested_resources",
            sa.JSON(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column(
            "requested_skills",
            sa.JSON(),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column("manpower_needed", sa.Integer(), nullable=True),
        sa.Column(
            "urgency", sa.String(length=16), server_default="medium", nullable=False
        ),
        sa.Column(
            "status", sa.String(length=32), server_default="draft", nullable=False
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("issue_notes", sa.Text(), nullable=True),
        sa.Column("issue_raised_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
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
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["source_need_id"], ["community_needs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["pool_need_id"], ["community_needs.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["published_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'responded', 'accepted', 'in_progress', "
            "'completed', 'issue_raised', 'cancelled')",
            name="ck_collab_req_status_valid",
        ),
        sa.CheckConstraint(
            "assistance_type IN ('resource', 'skill', 'manpower', 'mixed')",
            name="ck_collab_req_assistance_type_valid",
        ),
        sa.CheckConstraint(
            "urgency IN ('low', 'medium', 'high', 'critical')",
            name="ck_collab_req_urgency_valid",
        ),
        sa.CheckConstraint(
            "manpower_needed IS NULL OR manpower_needed >= 0",
            name="ck_collab_req_manpower_nonneg",
        ),
    )
    op.create_index(
        "ix_collab_req_org_status",
        "need_collaboration_requests",
        ["organization_id", "status"],
    )
    op.create_index(
        "ix_collab_req_source_need", "need_collaboration_requests", ["source_need_id"]
    )
    op.create_index(
        "ix_collab_req_pool_need", "need_collaboration_requests", ["pool_need_id"]
    )

    # 10. Create needs_officer_audit_logs
    op.create_table(
        "needs_officer_audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("from_status", sa.String(length=40), nullable=True),
        sa.Column("to_status", sa.String(length=40), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("actor_role", sa.String(length=64), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "entity_type IN ('field_submission', 'assessment_group', 'community_need', "
            "'collaboration_request', 'approval_policy')",
            name="ck_needs_officer_audit_entity_valid",
        ),
    )
    op.create_index(
        "ix_needs_officer_audit_org_created",
        "needs_officer_audit_logs",
        ["organization_id", "created_at"],
    )
    op.create_index(
        "ix_needs_officer_audit_entity",
        "needs_officer_audit_logs",
        ["entity_type", "entity_id", "created_at"],
    )


def downgrade() -> None:
    """Cleanly reverse WP7 Needs Officer Workspace schema changes."""
    op.drop_index(
        "ix_needs_officer_audit_entity", table_name="needs_officer_audit_logs"
    )
    op.drop_index(
        "ix_needs_officer_audit_org_created", table_name="needs_officer_audit_logs"
    )
    op.drop_table("needs_officer_audit_logs")

    op.drop_index("ix_collab_req_pool_need", table_name="need_collaboration_requests")
    op.drop_index("ix_collab_req_source_need", table_name="need_collaboration_requests")
    op.drop_index("ix_collab_req_org_status", table_name="need_collaboration_requests")
    op.drop_table("need_collaboration_requests")

    op.drop_index("ix_need_approval_records_org", table_name="need_approval_records")
    op.drop_index("ix_need_approval_records_need", table_name="need_approval_records")
    op.drop_table("need_approval_records")

    op.drop_index(
        "ix_need_source_submissions_submission", table_name="need_source_submissions"
    )
    op.drop_index(
        "ix_need_source_submissions_need", table_name="need_source_submissions"
    )
    op.drop_table("need_source_submissions")

    op.drop_index(
        "ix_assessment_group_submissions_submission",
        table_name="assessment_group_submissions",
    )
    op.drop_index(
        "ix_assessment_group_submissions_group",
        table_name="assessment_group_submissions",
    )
    op.drop_table("assessment_group_submissions")

    op.drop_index("ix_assessment_groups_org_branch", table_name="assessment_groups")
    op.drop_index("ix_assessment_groups_org_status", table_name="assessment_groups")
    op.drop_table("assessment_groups")

    op.drop_index(
        "ix_field_submission_attachments_org", table_name="field_submission_attachments"
    )
    op.drop_index(
        "ix_field_submission_attachments_submission",
        table_name="field_submission_attachments",
    )
    op.drop_table("field_submission_attachments")

    op.drop_index("ix_field_submissions_linked_need", table_name="field_submissions")
    op.drop_index(
        "ix_field_submissions_org_submitted_at", table_name="field_submissions"
    )
    op.drop_index("ix_field_submissions_org_urgency", table_name="field_submissions")
    op.drop_index(
        "ix_field_submissions_org_branch_status", table_name="field_submissions"
    )
    op.drop_index("ix_field_submissions_org_status", table_name="field_submissions")
    op.drop_table("field_submissions")

    op.drop_table("ngo_need_approval_policies")

    op.drop_index("ix_community_needs_org_workflow", table_name="community_needs")
    op.drop_index("ix_community_needs_visibility_status", table_name="community_needs")
    op.drop_index("ix_community_needs_branch_id", table_name="community_needs")

    with op.batch_alter_table("community_needs") as batch_op:
        batch_op.drop_constraint("community_needs_workflow_status_valid", type_="check")
        batch_op.drop_constraint(
            "community_needs_visibility_scope_valid", type_="check"
        )
        batch_op.drop_constraint("fk_community_needs_approved_by", type_="foreignkey")
        batch_op.drop_constraint(
            "fk_community_needs_parent_internal", type_="foreignkey"
        )
        batch_op.drop_constraint("fk_community_needs_branch_id", type_="foreignkey")
        batch_op.drop_column("ai_provenance")
        batch_op.drop_column("rejection_or_return_reason")
        batch_op.drop_column("approved_by_user_id")
        batch_op.drop_column("approved_at")
        batch_op.drop_column("submitted_for_approval_at")
        batch_op.drop_column("required_approvals_count")
        batch_op.drop_column("is_sensitive_or_high_impact")
        batch_op.drop_column("contact_email")
        batch_op.drop_column("contact_phone")
        batch_op.drop_column("contact_name")
        batch_op.drop_column("min_manpower_required")
        batch_op.drop_column("manpower_required")
        batch_op.drop_column("required_skills")
        batch_op.drop_column("address_line")
        batch_op.drop_column("parent_internal_need_id")
        batch_op.drop_column("assessment_group_id")
        batch_op.drop_column("branch_id")
        batch_op.drop_column("workflow_status")
        batch_op.drop_column("visibility_scope")

    if not context.is_offline_mode():
        bind = op.get_bind()
        if bind.dialect.name == "postgresql":
            op.execute(
                sa.text(
                    "DELETE FROM organization_membership_requests "
                    "WHERE requested_role IN ('needs_officer', 'field_coordinator')"
                )
            )
            op.execute(
                sa.text(
                    "DELETE FROM user_role_grants "
                    "WHERE role_code IN ('needs_officer', 'field_coordinator')"
                )
            )
            op.execute(
                sa.text(
                    """
                    DO $$
                    DECLARE
                        con_name text;
                    BEGIN
                        FOR con_name IN
                            SELECT c.conname
                            FROM pg_constraint c
                            JOIN pg_class t ON c.conrelid = t.oid
                            WHERE t.relname = 'user_role_grants'
                              AND c.contype = 'c'
                              AND pg_get_constraintdef(c.oid) LIKE '%role_code%'
                        LOOP
                            EXECUTE format('ALTER TABLE user_role_grants DROP CONSTRAINT %I', con_name);
                        END LOOP;

                        FOR con_name IN
                            SELECT c.conname
                            FROM pg_constraint c
                            JOIN pg_class t ON c.conrelid = t.oid
                            WHERE t.relname = 'organization_membership_requests'
                              AND c.contype = 'c'
                              AND pg_get_constraintdef(c.oid) LIKE '%requested_role%'
                        LOOP
                            EXECUTE format('ALTER TABLE organization_membership_requests DROP CONSTRAINT %I', con_name);
                        END LOOP;
                    END $$;
                    """
                )
            )
            op.create_check_constraint(
                "ck_membership_request_role_valid",
                "organization_membership_requests",
                "requested_role IN ('ngo_hq_admin', 'branch_admin', 'department_operations_manager', "
                "'finance_manager', 'volunteer')",
            )
            op.create_check_constraint(
                "ck_user_role_grants_role_code_valid",
                "user_role_grants",
                "role_code IN ("
                "'platform_admin', 'ngo_owner', 'ngo_hq_admin', 'branch_admin', "
                "'department_operations_manager', 'finance_manager', 'volunteer', "
                "'independent_social_worker', 'field_reporter', 'donor', "
                "'government_district', 'government_state', 'government_central')",
            )
            op.create_check_constraint(
                "ck_user_role_grants_role_scope_valid",
                "user_role_grants",
                "("
                "role_code IN ('platform_admin', 'independent_social_worker', 'field_reporter', 'donor') AND scope_type = 'platform' OR "
                "role_code IN ('ngo_owner', 'ngo_hq_admin') AND scope_type = 'organization' OR "
                "role_code = 'branch_admin' AND scope_type = 'branch' OR "
                "role_code IN ('department_operations_manager', 'finance_manager') AND scope_type IN ('organization', 'branch') OR "
                "role_code = 'volunteer' AND scope_type IN ('platform', 'organization', 'branch') OR "
                "role_code IN ('government_district', 'government_state', 'government_central') AND scope_type = 'government_jurisdiction'"
                ")",
            )
