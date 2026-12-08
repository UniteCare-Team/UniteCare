"""Mobile Volunteer Profile Editing, Assignments, Availability Locking & Field GPS Metadata.

Revision ID: 0017_mobile_profile_assignments_and_gps
Revises: 0016_unified_similarity_and_intake
Create Date: 2026-12-08 12:30:00.000000

Purely additive and reversible migration:
1. Extends `worker_profiles` with editable profile fields (`contact_email`, `profile_photo_url`,
   `address_line`, `location_locality`, `location_district`, `qualifications`, `role_specific_notes`)
   and authoritative backend availability/lock fields (`is_available`, `availability_locked`,
   `availability_lock_reason`, `manual_unavailable_reason`), and allows `'donor'` in
   `account_category`.
2. Creates `volunteer_assignments` table for NGO-dispatched volunteer assignments with
   accept/decline/progress/completion lifecycle linked to `organizations`, `organization_branches`,
   `community_needs`, and `users`.
3. Extends `field_submissions` with optional `additional_categories`, GPS coordinate metadata
   (`geo_latitude`, `geo_longitude`, `geo_accuracy_meters`, `geo_captured_at`), and
   `observed_at` (separate from server-authoritative `submitted_at`).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0017_mobile_profile_assignments_and_gps"
down_revision: str | Sequence[str] | None = "0016_unified_similarity_and_intake"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_postgresql() -> bool:
    if context.is_offline_mode():
        return context.get_context().dialect.name == "postgresql"
    bind = op.get_bind()
    return bind.dialect.name == "postgresql"


def _existing_columns(table_name: str) -> set[str]:
    if context.is_offline_mode():
        return set()
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def _table_exists(table_name: str) -> bool:
    if context.is_offline_mode():
        return False
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table_name)


def _table_exists_for_downgrade(table_name: str) -> bool:
    if context.is_offline_mode():
        return True
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table_name)


def _existing_columns_for_downgrade(
    table_name: str, expected: tuple[str, ...]
) -> set[str]:
    if context.is_offline_mode():
        return set(expected)
    return _existing_columns(table_name)


def upgrade() -> None:
    is_pg = _is_postgresql()

    # 1. Additive columns on worker_profiles
    wp_cols = _existing_columns("worker_profiles")
    wp_additions: list[tuple[str, sa.Column]] = [
        (
            "contact_email",
            sa.Column("contact_email", sa.String(length=320), nullable=True),
        ),
        ("profile_photo_url", sa.Column("profile_photo_url", sa.Text(), nullable=True)),
        ("address_line", sa.Column("address_line", sa.Text(), nullable=True)),
        (
            "location_locality",
            sa.Column("location_locality", sa.String(length=150), nullable=True),
        ),
        (
            "location_district",
            sa.Column("location_district", sa.String(length=128), nullable=True),
        ),
        (
            "qualifications",
            sa.Column(
                "qualifications",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
        ),
        (
            "role_specific_notes",
            sa.Column("role_specific_notes", sa.Text(), nullable=True),
        ),
        (
            "is_available",
            sa.Column(
                "is_available",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        ),
        (
            "availability_locked",
            sa.Column(
                "availability_locked",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        ),
        (
            "availability_lock_reason",
            sa.Column("availability_lock_reason", sa.String(length=255), nullable=True),
        ),
        (
            "manual_unavailable_reason",
            sa.Column(
                "manual_unavailable_reason", sa.String(length=255), nullable=True
            ),
        ),
    ]
    for col_name, col_def in wp_additions:
        if col_name not in wp_cols:
            op.add_column("worker_profiles", col_def)

    if is_pg:
        op.execute(
            "ALTER TABLE worker_profiles DROP CONSTRAINT IF EXISTS ck_worker_profiles_category_valid"
        )
        op.execute(
            "ALTER TABLE worker_profiles ADD CONSTRAINT ck_worker_profiles_category_valid "
            "CHECK (account_category IN ('volunteer', 'independent_worker', 'donor'))"
        )

    # 2. Volunteer Assignments table
    if not _table_exists("volunteer_assignments"):
        op.create_table(
            "volunteer_assignments",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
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
                "need_id",
                sa.Uuid(),
                sa.ForeignKey("community_needs.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "assigned_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="RESTRICT"),
                nullable=False,
            ),
            sa.Column(
                "assigned_by_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("title", sa.String(length=200), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("instructions", sa.Text(), nullable=True),
            sa.Column("location_text", sa.Text(), nullable=True),
            sa.Column("city", sa.String(length=100), nullable=True),
            sa.Column("state_province", sa.String(length=100), nullable=True),
            sa.Column(
                "required_skills",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
            sa.Column(
                "urgency",
                sa.String(length=16),
                nullable=False,
                server_default=sa.text("'medium'"),
            ),
            sa.Column(
                "status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'pending_acceptance'"),
            ),
            sa.Column("scheduled_date", sa.DateTime(timezone=True), nullable=True),
            sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("coordinator_name", sa.String(length=255), nullable=True),
            sa.Column("coordinator_phone", sa.String(length=32), nullable=True),
            sa.Column("coordinator_email", sa.String(length=320), nullable=True),
            sa.Column(
                "progress_percent",
                sa.Integer(),
                nullable=False,
                server_default=sa.text("0"),
            ),
            sa.Column("progress_notes", sa.Text(), nullable=True),
            sa.Column("completion_notes", sa.Text(), nullable=True),
            sa.Column(
                "completion_evidence",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("declined_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("decline_reason", sa.Text(), nullable=True),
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
                "urgency IN ('low', 'medium', 'high', 'critical')",
                name="ck_vol_assignments_urgency_valid",
            ),
            sa.CheckConstraint(
                "status IN ('pending_acceptance', 'accepted', 'in_progress', "
                "'completed', 'declined', 'cancelled')",
                name="ck_vol_assignments_status_valid",
            ),
            sa.CheckConstraint(
                "progress_percent >= 0 AND progress_percent <= 100",
                name="ck_vol_assignments_progress_range",
            ),
        )
        op.create_index(
            "ix_vol_assignments_user_status",
            "volunteer_assignments",
            ["assigned_user_id", "status"],
        )
        op.create_index(
            "ix_vol_assignments_org_status",
            "volunteer_assignments",
            ["organization_id", "status"],
        )
        op.create_index(
            "ix_vol_assignments_need_id",
            "volunteer_assignments",
            ["need_id"],
        )

    # 3. Additive GPS, multi-category & observation timestamp columns on field_submissions
    fs_cols = _existing_columns("field_submissions")
    fs_additions: list[tuple[str, sa.Column]] = [
        (
            "additional_categories",
            sa.Column("additional_categories", sa.JSON(), nullable=True),
        ),
        ("geo_latitude", sa.Column("geo_latitude", sa.Float(), nullable=True)),
        ("geo_longitude", sa.Column("geo_longitude", sa.Float(), nullable=True)),
        (
            "geo_accuracy_meters",
            sa.Column("geo_accuracy_meters", sa.Float(), nullable=True),
        ),
        (
            "geo_captured_at",
            sa.Column("geo_captured_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "observed_at",
            sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        ),
    ]
    for col_name, col_def in fs_additions:
        if col_name not in fs_cols:
            op.add_column("field_submissions", col_def)


def downgrade() -> None:
    is_pg = _is_postgresql()

    fs_expected = (
        "observed_at",
        "geo_captured_at",
        "geo_accuracy_meters",
        "geo_longitude",
        "geo_latitude",
        "additional_categories",
    )
    fs_cols = _existing_columns_for_downgrade("field_submissions", fs_expected)
    for col_name in fs_expected:
        if col_name in fs_cols:
            op.drop_column("field_submissions", col_name)

    if _table_exists_for_downgrade("volunteer_assignments"):
        op.drop_index("ix_vol_assignments_need_id", table_name="volunteer_assignments")
        op.drop_index(
            "ix_vol_assignments_org_status", table_name="volunteer_assignments"
        )
        op.drop_index(
            "ix_vol_assignments_user_status", table_name="volunteer_assignments"
        )
        op.drop_table("volunteer_assignments")

    if is_pg:
        op.execute(
            "ALTER TABLE worker_profiles DROP CONSTRAINT IF EXISTS ck_worker_profiles_category_valid"
        )
        op.execute(
            "ALTER TABLE worker_profiles ADD CONSTRAINT ck_worker_profiles_category_valid "
            "CHECK (account_category IN ('volunteer', 'independent_worker'))"
        )

    wp_expected = (
        "manual_unavailable_reason",
        "availability_lock_reason",
        "availability_locked",
        "is_available",
        "role_specific_notes",
        "qualifications",
        "location_district",
        "location_locality",
        "address_line",
        "profile_photo_url",
        "contact_email",
    )
    wp_cols = _existing_columns_for_downgrade("worker_profiles", wp_expected)
    for col_name in wp_expected:
        if col_name in wp_cols:
            op.drop_column("worker_profiles", col_name)
