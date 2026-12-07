"""Volunteer Onboarding Applications, Supporting Documents, Consents & Invitation Enhancements.

Revision ID: 0014_volunteer_onboarding_applications
Revises: 0013_mobile_otp_members_kyc_and_idempotency
Create Date: 2026-12-07 10:15:00.000000

Purely additive and reversible migration:
1. Adds optional invitee_email, invitee_name, resend_count, and last_resent_at columns to volunteer_invitations.
2. Creates volunteer_applications (complete 13-section volunteer onboarding application lifecycle).
3. Creates volunteer_application_documents (encrypted private supporting documents).
4. Creates volunteer_consents (versioned legal & safeguarding consent records).
5. Creates volunteer_application_events (immutable review & status audit trail).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0014_volunteer_onboarding_applications"
down_revision: str | Sequence[str] | None = (
    "0013_mobile_otp_members_kyc_and_idempotency"
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply additive schema changes for complete volunteer onboarding."""
    existing_tables: set[str] = set()

    # 1. Enhance volunteer_invitations with optional email, name, and resend rate-limit tracking
    if context.is_offline_mode():
        op.add_column(
            "volunteer_invitations",
            sa.Column("invitee_email", sa.String(length=320), nullable=True),
        )
        op.add_column(
            "volunteer_invitations",
            sa.Column("invitee_name", sa.String(length=255), nullable=True),
        )
        op.add_column(
            "volunteer_invitations",
            sa.Column("resend_count", sa.Integer(), server_default="0", nullable=False),
        )
        op.add_column(
            "volunteer_invitations",
            sa.Column("last_resent_at", sa.DateTime(timezone=True), nullable=True),
        )
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        existing_tables = set(inspector.get_table_names())
        if "volunteer_invitations" in existing_tables:
            inv_cols = {
                c["name"] for c in inspector.get_columns("volunteer_invitations")
            }
            if "invitee_email" not in inv_cols:
                op.add_column(
                    "volunteer_invitations",
                    sa.Column("invitee_email", sa.String(length=320), nullable=True),
                )
            if "invitee_name" not in inv_cols:
                op.add_column(
                    "volunteer_invitations",
                    sa.Column("invitee_name", sa.String(length=255), nullable=True),
                )
            if "resend_count" not in inv_cols:
                op.add_column(
                    "volunteer_invitations",
                    sa.Column(
                        "resend_count",
                        sa.Integer(),
                        server_default="0",
                        nullable=False,
                    ),
                )
            if "last_resent_at" not in inv_cols:
                op.add_column(
                    "volunteer_invitations",
                    sa.Column(
                        "last_resent_at", sa.DateTime(timezone=True), nullable=True
                    ),
                )

    # 2. volunteer_applications
    if "volunteer_applications" not in existing_tables:
        op.create_table(
            "volunteer_applications",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("application_code", sa.String(length=32), nullable=False),
            sa.Column("tracking_token_hash", sa.String(length=128), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("organization_id", sa.Uuid(), nullable=False),
            sa.Column("branch_id", sa.Uuid(), nullable=True),
            sa.Column("full_name", sa.String(length=255), nullable=False),
            sa.Column("date_of_birth", sa.Date(), nullable=False),
            sa.Column("gender", sa.String(length=32), nullable=True),
            sa.Column("primary_phone", sa.String(length=32), nullable=False),
            sa.Column(
                "whatsapp_same_as_primary",
                sa.Boolean(),
                server_default=sa.true(),
                nullable=False,
            ),
            sa.Column("whatsapp_phone", sa.String(length=32), nullable=False),
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("address_line", sa.String(length=500), nullable=False),
            sa.Column("city_locality", sa.String(length=128), nullable=False),
            sa.Column("district", sa.String(length=128), nullable=False),
            sa.Column(
                "state",
                sa.String(length=128),
                server_default="West Bengal",
                nullable=False,
            ),
            sa.Column("pin_code", sa.String(length=32), nullable=False),
            sa.Column(
                "country", sa.String(length=100), server_default="India", nullable=False
            ),
            sa.Column("emergency_contact_name", sa.String(length=255), nullable=False),
            sa.Column(
                "emergency_contact_relationship", sa.String(length=100), nullable=False
            ),
            sa.Column("emergency_contact_phone", sa.String(length=32), nullable=False),
            sa.Column(
                "emergency_contact_alternate", sa.String(length=255), nullable=True
            ),
            sa.Column("availability_days", sa.JSON(), nullable=False),
            sa.Column("availability_time_slots", sa.JSON(), nullable=False),
            sa.Column("preferred_hours_per_week", sa.Integer(), nullable=True),
            sa.Column("availability_notes", sa.Text(), nullable=True),
            sa.Column("areas_of_interest", sa.JSON(), nullable=False),
            sa.Column("skills", sa.JSON(), nullable=False),
            sa.Column("qualifications", sa.JSON(), nullable=False),
            sa.Column(
                "occupation",
                sa.String(length=32),
                server_default="other",
                nullable=False,
            ),
            sa.Column("occupation_details", sa.String(length=255), nullable=True),
            sa.Column(
                "has_prior_experience",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            ),
            sa.Column("experience_entries", sa.JSON(), nullable=False),
            sa.Column("government_id_document_id", sa.Uuid(), nullable=True),
            sa.Column(
                "background_check_status",
                sa.String(length=32),
                server_default="not_started",
                nullable=False,
            ),
            sa.Column("background_check_notes", sa.Text(), nullable=True),
            sa.Column("background_check_updated_by_user_id", sa.Uuid(), nullable=True),
            sa.Column(
                "background_check_updated_at", sa.DateTime(timezone=True), nullable=True
            ),
            sa.Column("medical_safety_notes", sa.Text(), nullable=True),
            sa.Column(
                "medical_info_consent_given",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            ),
            sa.Column(
                "is_minor", sa.Boolean(), server_default=sa.false(), nullable=False
            ),
            sa.Column("guardian_name", sa.String(length=255), nullable=True),
            sa.Column("guardian_relationship", sa.String(length=100), nullable=True),
            sa.Column("guardian_phone", sa.String(length=32), nullable=True),
            sa.Column("guardian_email", sa.String(length=320), nullable=True),
            sa.Column(
                "status",
                sa.String(length=32),
                server_default="submitted",
                nullable=False,
            ),
            sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("additional_info_request_reason", sa.Text(), nullable=True),
            sa.Column("rejection_reason", sa.Text(), nullable=True),
            sa.Column("internal_review_notes", sa.Text(), nullable=True),
            sa.Column("approved_membership_id", sa.Uuid(), nullable=True),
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
                ["government_id_document_id"],
                ["government_id_documents.id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["background_check_updated_by_user_id"],
                ["users.id"],
                ondelete="SET NULL",
            ),
            sa.ForeignKeyConstraint(
                ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.ForeignKeyConstraint(
                ["approved_membership_id"],
                ["organization_memberships.id"],
                ondelete="SET NULL",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "status IN ('draft', 'submitted', 'under_review', "
                "'additional_info_requested', 'resubmitted', 'approved', 'rejected', 'withdrawn')",
                name="ck_vol_apps_status_valid",
            ),
            sa.CheckConstraint(
                "background_check_status IN ('not_required', 'not_started', 'pending', "
                "'submitted', 'under_review', 'verified', 'rejected', 'expired')",
                name="ck_vol_apps_bg_check_status_valid",
            ),
            sa.CheckConstraint(
                "occupation IN ('student', 'employed', 'self_employed', 'unemployed', 'retired', 'other')",
                name="ck_vol_apps_occupation_valid",
            ),
        )
        op.create_index(
            "ix_vol_apps_org_id", "volunteer_applications", ["organization_id"]
        )
        op.create_index(
            "ix_vol_apps_branch_id", "volunteer_applications", ["branch_id"]
        )
        op.create_index("ix_vol_apps_user_id", "volunteer_applications", ["user_id"])
        op.create_index("ix_vol_apps_status", "volunteer_applications", ["status"])
        op.create_index(
            "ix_vol_apps_primary_phone", "volunteer_applications", ["primary_phone"]
        )
        op.create_index(
            "ix_vol_apps_application_code",
            "volunteer_applications",
            ["application_code"],
            unique=True,
        )
        op.create_index(
            "ix_vol_apps_tracking_token_hash",
            "volunteer_applications",
            ["tracking_token_hash"],
            unique=True,
        )

    # 3. volunteer_application_documents
    if "volunteer_application_documents" not in existing_tables:
        op.create_table(
            "volunteer_application_documents",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("application_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column(
                "category",
                sa.String(length=32),
                server_default="qualification",
                nullable=False,
            ),
            sa.Column("title", sa.String(length=255), nullable=True),
            sa.Column("file_name", sa.String(length=255), nullable=False),
            sa.Column("mime_type", sa.String(length=128), nullable=False),
            sa.Column("file_size_bytes", sa.Integer(), nullable=False),
            sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
            sa.Column("storage_key", sa.String(length=512), nullable=False),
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
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["application_id"], ["volunteer_applications.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "category IN ('qualification', 'background_check', 'guardian_consent', 'other')",
                name="ck_vol_app_docs_category_valid",
            ),
        )
        op.create_index(
            "ix_vol_app_docs_app_id",
            "volunteer_application_documents",
            ["application_id"],
        )
        op.create_index(
            "ix_vol_app_docs_user_id",
            "volunteer_application_documents",
            ["user_id"],
        )

    # 4. volunteer_consents
    if "volunteer_consents" not in existing_tables:
        op.create_table(
            "volunteer_consents",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("application_id", sa.Uuid(), nullable=True),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("consent_type", sa.String(length=64), nullable=False),
            sa.Column("agreement_version", sa.String(length=32), nullable=False),
            sa.Column(
                "accepted", sa.Boolean(), server_default=sa.true(), nullable=False
            ),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("ip_address", sa.String(length=64), nullable=True),
            sa.Column("user_agent", sa.String(length=512), nullable=True),
            sa.ForeignKeyConstraint(
                ["application_id"], ["volunteer_applications.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(
                "consent_type IN ('volunteer_declaration', 'accuracy_declaration', "
                "'privacy_data_consent', 'document_processing_consent', "
                "'ngo_volunteer_terms', 'guardian_consent')",
                name="ck_vol_consents_type_valid",
            ),
        )
        op.create_index(
            "ix_vol_consents_app_id", "volunteer_consents", ["application_id"]
        )
        op.create_index("ix_vol_consents_user_id", "volunteer_consents", ["user_id"])

    # 5. volunteer_application_events
    if "volunteer_application_events" not in existing_tables:
        op.create_table(
            "volunteer_application_events",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("application_id", sa.Uuid(), nullable=False),
            sa.Column("organization_id", sa.Uuid(), nullable=False),
            sa.Column("actor_user_id", sa.Uuid(), nullable=True),
            sa.Column("event_type", sa.String(length=64), nullable=False),
            sa.Column("from_status", sa.String(length=32), nullable=True),
            sa.Column("to_status", sa.String(length=32), nullable=True),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("metadata_json", sa.JSON(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(
                ["application_id"], ["volunteer_applications.id"], ondelete="CASCADE"
            ),
            sa.ForeignKeyConstraint(
                ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
            ),
            sa.ForeignKeyConstraint(
                ["actor_user_id"], ["users.id"], ondelete="SET NULL"
            ),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "ix_vol_app_events_app_id",
            "volunteer_application_events",
            ["application_id"],
        )
        op.create_index(
            "ix_vol_app_events_org_id",
            "volunteer_application_events",
            ["organization_id"],
        )


def downgrade() -> None:
    """Reverse additive schema changes cleanly."""
    existing_tables: set[str] | None = None
    if not context.is_offline_mode():
        existing_tables = set(sa.inspect(op.get_bind()).get_table_names())

    for tbl in (
        "volunteer_application_events",
        "volunteer_consents",
        "volunteer_application_documents",
        "volunteer_applications",
    ):
        if existing_tables is None or tbl in existing_tables:
            op.drop_table(tbl)

    if context.is_offline_mode():
        with op.batch_alter_table("volunteer_invitations") as batch_op:
            batch_op.drop_column("last_resent_at")
            batch_op.drop_column("resend_count")
            batch_op.drop_column("invitee_name")
            batch_op.drop_column("invitee_email")
    else:
        bind = op.get_bind()
        inspector = sa.inspect(bind)
        if "volunteer_invitations" in set(inspector.get_table_names()):
            inv_cols = {
                c["name"] for c in inspector.get_columns("volunteer_invitations")
            }
            with op.batch_alter_table("volunteer_invitations") as batch_op:
                for col in (
                    "last_resent_at",
                    "resend_count",
                    "invitee_name",
                    "invitee_email",
                ):
                    if col in inv_cols:
                        batch_op.drop_column(col)
