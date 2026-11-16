"""WP6-B NGO Onboarding & Verification schema.

Revision ID: 0007_wp6_b_onboarding_and_verification
Revises: 0006_wp6_a_organization_core
Create Date: 2026-11-15 14:00:00.000000

Creates onboarding, applications, revisions, documents, reviews, corrections,
and duplicate detection candidate tables for the UniteCare platform.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0007_wp6_b_onboarding_and_verification"
down_revision: str | Sequence[str] | None = "0006_wp6_a_organization_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create onboarding and verification tables, constraints, and indexes."""
    # ------------------------------------------------------------------
    # 1. applicant_email_verifications
    # ------------------------------------------------------------------
    op.create_table(
        "applicant_email_verifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "token_hash", name="uq_applicant_email_verifications_token_hash"
        ),
        sa.CheckConstraint(
            "length(trim(token_hash)) > 0",
            name="ck_applicant_email_verifications_token_hash_non_empty",
        ),
        sa.CheckConstraint(
            "length(trim(email)) > 0",
            name="ck_applicant_email_verifications_email_non_empty",
        ),
    )
    op.create_index(
        "ix_applicant_email_verifications_email",
        "applicant_email_verifications",
        ["email"],
    )
    op.create_index(
        "ix_applicant_email_verifications_active",
        "applicant_email_verifications",
        ["token_hash"],
        postgresql_where=sa.text("consumed_at IS NULL"),
    )

    # ------------------------------------------------------------------
    # 2. organization_applications
    # ------------------------------------------------------------------
    op.create_table(
        "organization_applications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("applicant_user_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=True),
        sa.Column(
            "status", sa.String(length=32), server_default="draft", nullable=False
        ),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            server_default="not_submitted",
            nullable=False,
        ),
        sa.Column(
            "current_revision_number", sa.Integer(), server_default="1", nullable=False
        ),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.Column(
            "ngo_category",
            sa.String(length=64),
            server_default="society",
            nullable=False,
        ),
        sa.Column("registration_number", sa.String(length=128), nullable=False),
        sa.Column("registration_date", sa.Date(), nullable=True),
        sa.Column("official_email", sa.String(length=320), nullable=False),
        sa.Column("official_phone", sa.String(length=32), nullable=False),
        sa.Column("website_url", sa.String(length=255), nullable=True),
        sa.Column("address_line1", sa.String(length=255), nullable=False),
        sa.Column("address_line2", sa.String(length=255), nullable=True),
        sa.Column(
            "city", sa.String(length=100), server_default="Kolkata", nullable=False
        ),
        sa.Column(
            "district", sa.String(length=100), server_default="Kolkata", nullable=False
        ),
        sa.Column(
            "state", sa.String(length=100), server_default="West Bengal", nullable=False
        ),
        sa.Column("postal_code", sa.String(length=20), nullable=False),
        sa.Column(
            "country", sa.String(length=50), server_default="India", nullable=False
        ),
        sa.Column("mission_statement", sa.Text(), nullable=True),
        sa.Column("assistance_categories", sa.JSON(), nullable=False),
        sa.Column("areas_of_operation", sa.JSON(), nullable=False),
        sa.Column("primary_representative_name", sa.String(length=255), nullable=False),
        sa.Column(
            "primary_representative_designation", sa.String(length=128), nullable=False
        ),
        sa.Column(
            "primary_representative_email", sa.String(length=320), nullable=False
        ),
        sa.Column("primary_representative_phone", sa.String(length=32), nullable=False),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("previous_application_id", sa.Uuid(), nullable=True),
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
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["applicant_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["previous_application_id"],
            ["organization_applications.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_org_applications_applicant_id",
        "organization_applications",
        ["applicant_user_id"],
    )
    op.create_index(
        "ix_org_applications_status", "organization_applications", ["status"]
    )
    op.create_index(
        "ix_org_applications_reg_num",
        "organization_applications",
        ["registration_number"],
    )
    op.create_index(
        "ix_org_applications_district", "organization_applications", ["district"]
    )

    # ------------------------------------------------------------------
    # 3. application_revisions
    # ------------------------------------------------------------------
    op.create_table(
        "application_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("snapshot_data", sa.JSON(), nullable=False),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("submission_notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["application_id"], ["organization_applications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "application_id", "revision_number", name="uq_app_revisions_app_rev"
        ),
    )
    op.create_index(
        "ix_app_revisions_application_id", "application_revisions", ["application_id"]
    )

    # ------------------------------------------------------------------
    # 4. organization_documents
    # ------------------------------------------------------------------
    op.create_table(
        "organization_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=100), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("storage_path", sa.String(length=1000), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "scan_status",
            sa.String(length=50),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "verification_status",
            sa.String(length=50),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("reviewer_notes", sa.Text(), nullable=True),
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
            ["application_id"], ["organization_applications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_org_documents_application_id", "organization_documents", ["application_id"]
    )
    op.create_index(
        "ix_org_documents_doc_type", "organization_documents", ["document_type"]
    )

    # ------------------------------------------------------------------
    # 5. organization_verification_reviews
    # ------------------------------------------------------------------
    op.create_table(
        "organization_verification_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=True),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=False),
        sa.Column("decision", sa.String(length=50), nullable=False),
        sa.Column("decision_reason", sa.Text(), nullable=False),
        sa.Column("review_checklist", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["application_id"], ["organization_applications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["application_revisions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_org_reviews_application_id",
        "organization_verification_reviews",
        ["application_id"],
    )

    # ------------------------------------------------------------------
    # 6. application_correction_requests
    # ------------------------------------------------------------------
    op.create_table(
        "application_correction_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("revision_id", sa.Uuid(), nullable=True),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=False),
        sa.Column("requested_changes", sa.JSON(), nullable=False),
        sa.Column("general_comments", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=32), server_default="pending", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["application_id"], ["organization_applications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["revision_id"], ["application_revisions.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('pending', 'resolved')", name="ck_app_corrections_status_valid"
        ),
    )
    op.create_index(
        "ix_app_corrections_application_id",
        "application_correction_requests",
        ["application_id"],
    )

    # ------------------------------------------------------------------
    # 7. duplicate_organization_candidates
    # ------------------------------------------------------------------
    op.create_table(
        "duplicate_organization_candidates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("application_id", sa.Uuid(), nullable=False),
        sa.Column("matched_application_id", sa.Uuid(), nullable=True),
        sa.Column("matched_organization_id", sa.Uuid(), nullable=True),
        sa.Column("match_signals", sa.JSON(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False),
        sa.Column(
            "is_reviewed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("reviewer_user_id", sa.Uuid(), nullable=True),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["application_id"], ["organization_applications.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["matched_application_id"],
            ["organization_applications.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["matched_organization_id"], ["organizations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_dup_candidates_application_id",
        "duplicate_organization_candidates",
        ["application_id"],
    )


def downgrade() -> None:
    """Drop onboarding and verification tables in reverse dependency order."""
    tables = [
        "duplicate_organization_candidates",
        "application_correction_requests",
        "organization_verification_reviews",
        "organization_documents",
        "application_revisions",
        "organization_applications",
        "applicant_email_verifications",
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
