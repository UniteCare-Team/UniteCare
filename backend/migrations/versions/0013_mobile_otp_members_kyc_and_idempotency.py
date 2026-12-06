"""Mobile OTP Members, Volunteer Invitations, Government ID KYC, Independent Workers & Idempotency.

Revision ID: 0013_mobile_otp_members_kyc_and_idempotency
Revises: 0012_wp7_needs_officer_workspace
Create Date: 2026-12-06 18:35:00.000000

Purely additive and reversible migration:
1. Alters organization_membership_requests to make applicant_email nullable (for phone-only mobile OTP volunteers),
   adds correction_notes, and expands status check constraint to include 'correction_requested'.
2. Creates organization_memberships (canonical NGO & branch member directory with one-active-primary-NGO volunteer constraint).
3. Creates volunteer_invitations (phone-first volunteer invitations for new and existing users).
4. Creates government_id_documents and government_id_access_logs (private encrypted KYC storage & audit trail).
5. Creates worker_profiles (unique member_code & Volunteer/Independent Worker registration details without email/password).
6. Creates independent_field_reports (independent field worker / reporter submissions with multi-NGO selection).
7. Creates recovery_authorizations (NGO-assisted and platform-admin lost-phone recovery tokens).
8. Creates idempotency_keys (server-side idempotency guard) and member_audit_logs.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0013_mobile_otp_members_kyc_and_idempotency"
down_revision: str | Sequence[str] | None = "0012_wp7_needs_officer_workspace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply additive schema changes for mobile OTP membership, KYC, and idempotency."""
    existing_tables: set[str] = set()

    # 1. Alter organization_membership_requests
    if context.is_offline_mode():
        op.add_column(
            "organization_membership_requests",
            sa.Column("correction_notes", sa.Text(), nullable=True),
        )
        op.alter_column(
            "organization_membership_requests",
            "applicant_email",
            existing_type=sa.String(length=320),
            nullable=True,
        )
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())
        req_cols = {
            c["name"] for c in inspector.get_columns("organization_membership_requests")
        }
        if "correction_notes" not in req_cols:
            op.add_column(
                "organization_membership_requests",
                sa.Column("correction_notes", sa.Text(), nullable=True),
            )
        if bind.dialect.name == "postgresql":
            op.alter_column(
                "organization_membership_requests",
                "applicant_email",
                existing_type=sa.String(length=320),
                nullable=True,
            )
            op.execute(
                sa.text(
                    "ALTER TABLE organization_membership_requests "
                    "DROP CONSTRAINT IF EXISTS ck_organization_membership_requests_ck_membership_reque_4305"
                )
            )
            op.execute(
                sa.text(
                    "ALTER TABLE organization_membership_requests "
                    "DROP CONSTRAINT IF EXISTS ck_membership_request_status_valid"
                )
            )
            op.create_check_constraint(
                "ck_membership_request_status_valid",
                "organization_membership_requests",
                "status IN ('pending', 'approved', 'rejected', 'revoked', 'correction_requested')",
            )
        else:
            with op.batch_alter_table("organization_membership_requests") as batch_op:
                batch_op.alter_column(
                    "applicant_email",
                    existing_type=sa.String(length=320),
                    nullable=True,
                )

    # 2. organization_memberships
    if "organization_memberships" not in existing_tables:
        op.create_table(
            "organization_memberships",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("member_code", sa.String(length=32), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("organization_id", sa.Uuid(), nullable=False),
            sa.Column("branch_id", sa.Uuid(), nullable=True),
            sa.Column(
                "role_code",
                sa.String(length=64),
                server_default="volunteer",
                nullable=False,
            ),
            sa.Column(
                "status",
                sa.String(length=32),
                server_default="pending_approval",
                nullable=False,
            ),
            sa.Column(
                "is_primary_ngo",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
            ),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status_changed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status_reason", sa.Text(), nullable=True),
            sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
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
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["created_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["updated_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "user_id", "organization_id", name="uq_org_memberships_user_org"
            ),
            sa.CheckConstraint(
                "status IN ('invited', 'registration_pending', 'membership_requested', "
                "'pending_approval', 'active', 'restricted', 'suspended', 'deactivated', 'removed')",
                name="ck_org_memberships_status_valid",
            ),
        )
        op.create_index(
            "ix_org_memberships_org_id", "organization_memberships", ["organization_id"]
        )
        op.create_index(
            "ix_org_memberships_branch_id", "organization_memberships", ["branch_id"]
        )
        op.create_index(
            "ix_org_memberships_user_id", "organization_memberships", ["user_id"]
        )
        op.create_index(
            "ix_org_memberships_status", "organization_memberships", ["status"]
        )
        op.create_index(
            "ix_org_memberships_member_code",
            "organization_memberships",
            ["member_code"],
            unique=True,
        )
        op.create_index(
            "uq_org_memberships_one_active_primary_volunteer",
            "organization_memberships",
            ["user_id"],
            unique=True,
            postgresql_where=sa.text(
                "role_code = 'volunteer' AND status = 'active' AND is_primary_ngo = true"
            ),
            sqlite_where=sa.text(
                "role_code = 'volunteer' AND status = 'active' AND is_primary_ngo = 1"
            ),
        )

    # 3. volunteer_invitations
    if "volunteer_invitations" not in existing_tables:
        op.create_table(
            "volunteer_invitations",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("organization_id", sa.Uuid(), nullable=False),
            sa.Column("branch_id", sa.Uuid(), nullable=True),
            sa.Column("invitee_phone", sa.String(length=32), nullable=False),
            sa.Column("existing_user_id", sa.Uuid(), nullable=True),
            sa.Column(
                "intended_role",
                sa.String(length=64),
                server_default="volunteer",
                nullable=False,
            ),
            sa.Column("invite_code", sa.String(length=32), nullable=False),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("message", sa.Text(), nullable=True),
            sa.Column(
                "delivery_channel",
                sa.String(length=32),
                server_default="sms",
                nullable=False,
            ),
            sa.Column(
                "delivery_status",
                sa.String(length=32),
                server_default="pending",
                nullable=False,
            ),
            sa.Column(
                "status",
                sa.String(length=32),
                server_default="pending",
                nullable=False,
            ),
            sa.Column("invited_by_user_id", sa.Uuid(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("redeemed_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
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
                ["existing_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["redeemed_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["revoked_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("token_hash"),
            sa.CheckConstraint(
                "status IN ('pending', 'accepted', 'redeemed', 'revoked', 'expired')",
                name="ck_vol_invitations_status_valid",
            ),
        )
        op.create_index(
            "ix_vol_invitations_org_id", "volunteer_invitations", ["organization_id"]
        )
        op.create_index(
            "ix_vol_invitations_branch_id", "volunteer_invitations", ["branch_id"]
        )
        op.create_index(
            "ix_vol_invitations_phone", "volunteer_invitations", ["invitee_phone"]
        )
        op.create_index(
            "ix_vol_invitations_code",
            "volunteer_invitations",
            ["invite_code"],
            unique=True,
        )
        op.create_index(
            "ix_vol_invitations_status", "volunteer_invitations", ["status"]
        )

    # 4. government_id_documents & government_id_access_logs
    if "government_id_documents" not in existing_tables:
        op.create_table(
            "government_id_documents",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("document_type", sa.String(length=64), nullable=False),
            sa.Column("document_number_masked", sa.String(length=64), nullable=True),
            sa.Column("document_number_hash", sa.String(length=128), nullable=True),
            sa.Column("front_storage_key", sa.String(length=512), nullable=False),
            sa.Column("front_mime_type", sa.String(length=128), nullable=False),
            sa.Column("front_file_size", sa.Integer(), nullable=False),
            sa.Column("front_checksum_sha256", sa.String(length=64), nullable=False),
            sa.Column("back_storage_key", sa.String(length=512), nullable=True),
            sa.Column("back_mime_type", sa.String(length=128), nullable=True),
            sa.Column("back_file_size", sa.Integer(), nullable=True),
            sa.Column("back_checksum_sha256", sa.String(length=64), nullable=True),
            sa.Column(
                "is_encrypted", sa.Boolean(), server_default=sa.true(), nullable=False
            ),
            sa.Column("encryption_key_id", sa.String(length=64), nullable=True),
            sa.Column(
                "verification_status",
                sa.String(length=32),
                server_default="pending",
                nullable=False,
            ),
            sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("review_notes", sa.Text(), nullable=True),
            sa.Column(
                "retention_expires_at", sa.DateTime(timezone=True), nullable=True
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
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "document_type IN ('masked_aadhaar', 'pan_card', 'voter_id', "
                "'driving_license', 'passport', 'other_govt_id')",
                name="ck_gov_id_doc_type_valid",
            ),
            sa.CheckConstraint(
                "verification_status IN ('pending', 'approved', 'rejected', 'correction_requested')",
                name="ck_gov_id_status_valid",
            ),
        )
        op.create_index(
            "ix_gov_id_docs_user_id", "government_id_documents", ["user_id"]
        )
        op.create_index(
            "ix_gov_id_docs_status",
            "government_id_documents",
            ["verification_status"],
        )

    if "government_id_access_logs" not in existing_tables:
        op.create_table(
            "government_id_access_logs",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("actor_user_id", sa.Uuid(), nullable=False),
            sa.Column("action", sa.String(length=32), nullable=False),
            sa.Column("organization_id", sa.Uuid(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["document_id"], ["government_id_documents.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["actor_user_id"], ["users.id"], ondelete="RESTRICT"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_gov_id_access_doc_id", "government_id_access_logs", ["document_id"]
        )
        op.create_index(
            "ix_gov_id_access_actor_id",
            "government_id_access_logs",
            ["actor_user_id"],
        )

    # 5. worker_profiles
    if "worker_profiles" not in existing_tables:
        op.create_table(
            "worker_profiles",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("member_code", sa.String(length=32), nullable=False),
            sa.Column(
                "account_category",
                sa.String(length=32),
                server_default="volunteer",
                nullable=False,
            ),
            sa.Column("skills", sa.JSON(), nullable=False),
            sa.Column("languages", sa.JSON(), nullable=False),
            sa.Column("availability", sa.String(length=128), nullable=True),
            sa.Column("experience_summary", sa.Text(), nullable=True),
            sa.Column("location_city", sa.String(length=128), nullable=True),
            sa.Column("location_state", sa.String(length=128), nullable=True),
            sa.Column("location_postal_code", sa.String(length=32), nullable=True),
            sa.Column("emergency_contact_name", sa.String(length=255), nullable=True),
            sa.Column("emergency_contact_phone", sa.String(length=32), nullable=True),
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
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "account_category IN ('volunteer', 'independent_worker')",
                name="ck_worker_profiles_category_valid",
            ),
        )
        op.create_index(
            "ix_worker_profiles_user_id", "worker_profiles", ["user_id"], unique=True
        )
        op.create_index(
            "ix_worker_profiles_member_code",
            "worker_profiles",
            ["member_code"],
            unique=True,
        )

    # 6. independent_field_reports
    if "independent_field_reports" not in existing_tables:
        op.create_table(
            "independent_field_reports",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("reporter_user_id", sa.Uuid(), nullable=False),
            sa.Column("title", sa.String(length=255), nullable=False),
            sa.Column(
                "category", sa.String(length=64), server_default="other", nullable=False
            ),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("location_text", sa.String(length=255), nullable=True),
            sa.Column(
                "urgency", sa.String(length=32), server_default="medium", nullable=False
            ),
            sa.Column("selected_organization_ids", sa.JSON(), nullable=False),
            sa.Column(
                "status",
                sa.String(length=32),
                server_default="submitted",
                nullable=False,
            ),
            sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("review_notes", sa.Text(), nullable=True),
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
                ["reporter_user_id"], ["users.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "status IN ('submitted', 'under_review', 'verified', 'rejected', 'resolved')",
                name="ck_ind_field_reports_status_valid",
            ),
            sa.CheckConstraint(
                "urgency IN ('low', 'medium', 'high', 'critical')",
                name="ck_ind_field_reports_urgency_valid",
            ),
        )
        op.create_index(
            "ix_ind_field_reports_reporter_id",
            "independent_field_reports",
            ["reporter_user_id"],
        )
        op.create_index(
            "ix_ind_field_reports_status", "independent_field_reports", ["status"]
        )

    # 7. recovery_authorizations
    if "recovery_authorizations" not in existing_tables:
        op.create_table(
            "recovery_authorizations",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("authorized_by_user_id", sa.Uuid(), nullable=False),
            sa.Column("organization_id", sa.Uuid(), nullable=True),
            sa.Column("token_hash", sa.String(length=128), nullable=False),
            sa.Column("new_phone_hint", sa.String(length=32), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(
                ["authorized_by_user_id"], ["users.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["organization_id"], ["organizations.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_recovery_auth_user_id", "recovery_authorizations", ["user_id"]
        )
        op.create_index(
            "ix_recovery_auth_token_hash",
            "recovery_authorizations",
            ["token_hash"],
            unique=True,
        )

    # 8. idempotency_keys & member_audit_logs
    if "idempotency_keys" not in existing_tables:
        op.create_table(
            "idempotency_keys",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("idempotency_key", sa.String(length=128), nullable=False),
            sa.Column("scope", sa.String(length=64), nullable=False),
            sa.Column("request_hash", sa.String(length=64), nullable=False),
            sa.Column("response_status", sa.Integer(), nullable=False),
            sa.Column("response_body", sa.JSON(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint(
                "idempotency_key", "scope", name="uq_idempotency_key_scope"
            ),
        )
        op.create_index(
            "ix_idempotency_key_scope",
            "idempotency_keys",
            ["idempotency_key", "scope"],
        )

    if "member_audit_logs" not in existing_tables:
        op.create_table(
            "member_audit_logs",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("membership_id", sa.Uuid(), nullable=True),
            sa.Column("organization_id", sa.Uuid(), nullable=False),
            sa.Column("branch_id", sa.Uuid(), nullable=True),
            sa.Column("target_user_id", sa.Uuid(), nullable=False),
            sa.Column("actor_user_id", sa.Uuid(), nullable=True),
            sa.Column("action", sa.String(length=64), nullable=False),
            sa.Column("details", sa.JSON(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["membership_id"],
                ["organization_memberships.id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["target_user_id"], ["users.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["actor_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_member_audit_org_id", "member_audit_logs", ["organization_id"]
        )
        op.create_index(
            "ix_member_audit_membership_id", "member_audit_logs", ["membership_id"]
        )
        op.create_index(
            "ix_member_audit_target_user_id",
            "member_audit_logs",
            ["target_user_id"],
        )


def downgrade() -> None:
    """Reverse additive schema changes cleanly."""
    existing_tables: set[str] | None = None
    if not context.is_offline_mode():
        existing_tables = set(sa.inspect(op.get_bind()).get_table_names())

    for tbl in (
        "member_audit_logs",
        "idempotency_keys",
        "recovery_authorizations",
        "independent_field_reports",
        "worker_profiles",
        "government_id_access_logs",
        "government_id_documents",
        "volunteer_invitations",
        "organization_memberships",
    ):
        if existing_tables is None or tbl in existing_tables:
            op.drop_table(tbl)

    if context.is_offline_mode():
        with op.batch_alter_table("organization_membership_requests") as batch_op:
            batch_op.drop_column("correction_notes")
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        req_cols = {
            c["name"] for c in inspector.get_columns("organization_membership_requests")
        }
        if "correction_notes" in req_cols:
            with op.batch_alter_table("organization_membership_requests") as batch_op:
                batch_op.drop_column("correction_notes")
