"""Independent Reporter Distribution, Verification Lifecycle, Exclusive Occupancy,
Verified Needs Pool Enforcement, Audit Trail & AI Default Preference.

Revision ID: 0018_reporter_distribution_verification_pool
Revises: 0017_mobile_profile_assignments_and_gps
Create Date: 2026-12-08 15:30:00.000000

Purely additive and reversible migration:
1. Extends `worker_profiles` with `ai_assist_enabled` (Boolean, server_default=true)
   so AI assistance defaults to ON for new and existing users while preserving explicit
   opt-out choices.
2. Extends `community_needs` with:
   - Distribution & provenance (`distribution_mode`, `target_organization_id`)
   - Separate NGO legitimacy verification lifecycle (`verification_status`,
     `verified_by_organization_id`, `verified_by_user_id`, `verified_at`,
     `verification_notes`)
   - Exclusive operational ownership & pool release (`claimed_by_organization_id`,
     `claimed_by_user_id`, `claimed_at`, `occupancy_status`, `released_to_pool_at`,
     `release_reason`)
   - Unified field-survey, GPS, private evidence metadata, and advisory review flags
     (`additional_categories`, `pin_code`, `ward_or_gp`, `landmark`,
     `affected_people_count`, `affected_families_count`, `geo_latitude`,
     `geo_longitude`, `geo_accuracy_meters`, `geo_captured_at`, `observed_at`,
     `evidence_attachments`, `review_flags`, `content_fingerprint`).
3. Creates immutable `need_lifecycle_audit_logs` table for auditable transitions
   (submission, verification, rejection, exclusive acceptance, release, pool publication,
   and closure).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0018_reporter_distribution_verification_pool"
down_revision: str | Sequence[str] | None = "0017_mobile_profile_assignments_and_gps"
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


def _existing_indexes(table_name: str) -> set[str]:
    if context.is_offline_mode():
        return set()
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table_name) if idx.get("name")}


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

    # 1. AI preference column on worker_profiles (default ON)
    wp_cols = _existing_columns("worker_profiles")
    if "ai_assist_enabled" not in wp_cols:
        op.add_column(
            "worker_profiles",
            sa.Column(
                "ai_assist_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            ),
        )

    # 2. Distribution, Verification, Exclusive Occupancy, GPS & Evidence columns on community_needs
    cn_cols = _existing_columns("community_needs")
    cn_additions: list[tuple[str, sa.Column]] = [
        (
            "distribution_mode",
            sa.Column(
                "distribution_mode",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'ngo_direct'"),
            ),
        ),
        (
            "target_organization_id",
            sa.Column("target_organization_id", sa.Uuid(), nullable=True),
        ),
        (
            "verification_status",
            sa.Column(
                "verification_status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'verified'"),
            ),
        ),
        (
            "verified_by_organization_id",
            sa.Column("verified_by_organization_id", sa.Uuid(), nullable=True),
        ),
        (
            "verified_by_user_id",
            sa.Column("verified_by_user_id", sa.Uuid(), nullable=True),
        ),
        (
            "verified_at",
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "verification_notes",
            sa.Column("verification_notes", sa.Text(), nullable=True),
        ),
        (
            "claimed_by_organization_id",
            sa.Column("claimed_by_organization_id", sa.Uuid(), nullable=True),
        ),
        (
            "claimed_by_user_id",
            sa.Column("claimed_by_user_id", sa.Uuid(), nullable=True),
        ),
        (
            "claimed_at",
            sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "occupancy_status",
            sa.Column(
                "occupancy_status",
                sa.String(length=32),
                nullable=False,
                server_default=sa.text("'unclaimed'"),
            ),
        ),
        (
            "released_to_pool_at",
            sa.Column("released_to_pool_at", sa.DateTime(timezone=True), nullable=True),
        ),
        (
            "release_reason",
            sa.Column("release_reason", sa.Text(), nullable=True),
        ),
        (
            "additional_categories",
            sa.Column("additional_categories", sa.JSON(), nullable=True),
        ),
        (
            "pin_code",
            sa.Column("pin_code", sa.String(length=16), nullable=True),
        ),
        (
            "ward_or_gp",
            sa.Column("ward_or_gp", sa.String(length=120), nullable=True),
        ),
        (
            "landmark",
            sa.Column("landmark", sa.String(length=255), nullable=True),
        ),
        (
            "affected_people_count",
            sa.Column("affected_people_count", sa.Integer(), nullable=True),
        ),
        (
            "affected_families_count",
            sa.Column("affected_families_count", sa.Integer(), nullable=True),
        ),
        (
            "geo_latitude",
            sa.Column("geo_latitude", sa.Float(), nullable=True),
        ),
        (
            "geo_longitude",
            sa.Column("geo_longitude", sa.Float(), nullable=True),
        ),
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
        (
            "evidence_attachments",
            sa.Column(
                "evidence_attachments",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
        ),
        (
            "review_flags",
            sa.Column(
                "review_flags",
                sa.JSON(),
                nullable=False,
                server_default=sa.text("'[]'"),
            ),
        ),
        (
            "content_fingerprint",
            sa.Column("content_fingerprint", sa.String(length=64), nullable=True),
        ),
    ]
    for col_name, col_obj in cn_additions:
        if col_name not in cn_cols:
            op.add_column("community_needs", col_obj)

    if is_pg:
        op.execute(
            """
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_community_needs_distribution_mode_valid'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT ck_community_needs_distribution_mode_valid
                    CHECK (distribution_mode IN ('ngo_direct', 'specific_ngo', 'all_eligible_ngos'));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_community_needs_verification_status_valid'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT ck_community_needs_verification_status_valid
                    CHECK (verification_status IN ('unverified', 'under_verification', 'verified', 'rejected'));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'ck_community_needs_occupancy_status_valid'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT ck_community_needs_occupancy_status_valid
                    CHECK (occupancy_status IN ('unclaimed', 'claimed', 'in_progress', 'released_to_pool', 'completed'));
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_target_org'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_target_org
                    FOREIGN KEY (target_organization_id) REFERENCES organizations(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_verified_org'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_verified_org
                    FOREIGN KEY (verified_by_organization_id) REFERENCES organizations(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_verified_user'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_verified_user
                    FOREIGN KEY (verified_by_user_id) REFERENCES users(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_claimed_org'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_claimed_org
                    FOREIGN KEY (claimed_by_organization_id) REFERENCES organizations(id) ON DELETE SET NULL;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM pg_constraint WHERE conname = 'fk_community_needs_claimed_user'
                ) THEN
                    ALTER TABLE community_needs
                    ADD CONSTRAINT fk_community_needs_claimed_user
                    FOREIGN KEY (claimed_by_user_id) REFERENCES users(id) ON DELETE SET NULL;
                END IF;
            END $$;
            """
        )

    cn_indexes = _existing_indexes("community_needs")
    if "ix_community_needs_verification_pool" not in cn_indexes:
        op.create_index(
            "ix_community_needs_verification_pool",
            "community_needs",
            ["verification_status", "visibility_scope", "workflow_status", "status"],
        )
    if "ix_community_needs_distribution_target" not in cn_indexes:
        op.create_index(
            "ix_community_needs_distribution_target",
            "community_needs",
            ["distribution_mode", "target_organization_id"],
        )
    if "ix_community_needs_claimed_org" not in cn_indexes:
        op.create_index(
            "ix_community_needs_claimed_org",
            "community_needs",
            ["claimed_by_organization_id"],
        )
    if "ix_community_needs_fingerprint" not in cn_indexes:
        op.create_index(
            "ix_community_needs_fingerprint",
            "community_needs",
            ["content_fingerprint"],
        )

    # 3. Immutable need_lifecycle_audit_logs table
    if not _table_exists("need_lifecycle_audit_logs"):
        op.create_table(
            "need_lifecycle_audit_logs",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column(
                "need_id",
                sa.Uuid(),
                sa.ForeignKey("community_needs.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "organization_id",
                sa.Uuid(),
                sa.ForeignKey("organizations.id", ondelete="SET NULL"),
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
            sa.Column("from_state", sa.String(length=64), nullable=True),
            sa.Column("to_state", sa.String(length=64), nullable=True),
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
            "ix_need_lifecycle_audit_need_created",
            "need_lifecycle_audit_logs",
            ["need_id", "created_at"],
        )
        op.create_index(
            "ix_need_lifecycle_audit_org_created",
            "need_lifecycle_audit_logs",
            ["organization_id", "created_at"],
        )
        op.create_index(
            "ix_need_lifecycle_audit_actor",
            "need_lifecycle_audit_logs",
            ["actor_user_id", "created_at"],
        )


def downgrade() -> None:
    is_pg = _is_postgresql()

    if _table_exists_for_downgrade("need_lifecycle_audit_logs"):
        op.drop_index(
            "ix_need_lifecycle_audit_actor", table_name="need_lifecycle_audit_logs"
        )
        op.drop_index(
            "ix_need_lifecycle_audit_org_created",
            table_name="need_lifecycle_audit_logs",
        )
        op.drop_index(
            "ix_need_lifecycle_audit_need_created",
            table_name="need_lifecycle_audit_logs",
        )
        op.drop_table("need_lifecycle_audit_logs")

    cn_indexes = _existing_indexes("community_needs")
    for idx_name in (
        "ix_community_needs_fingerprint",
        "ix_community_needs_claimed_org",
        "ix_community_needs_distribution_target",
        "ix_community_needs_verification_pool",
    ):
        if context.is_offline_mode() or idx_name in cn_indexes:
            op.drop_index(idx_name, table_name="community_needs")

    if is_pg:
        op.execute(
            """
            ALTER TABLE community_needs
                DROP CONSTRAINT IF EXISTS fk_community_needs_claimed_user,
                DROP CONSTRAINT IF EXISTS fk_community_needs_claimed_org,
                DROP CONSTRAINT IF EXISTS fk_community_needs_verified_user,
                DROP CONSTRAINT IF EXISTS fk_community_needs_verified_org,
                DROP CONSTRAINT IF EXISTS fk_community_needs_target_org,
                DROP CONSTRAINT IF EXISTS ck_community_needs_occupancy_status_valid,
                DROP CONSTRAINT IF EXISTS ck_community_needs_verification_status_valid,
                DROP CONSTRAINT IF EXISTS ck_community_needs_distribution_mode_valid
            """
        )

    cn_cols_to_drop = (
        "content_fingerprint",
        "review_flags",
        "evidence_attachments",
        "observed_at",
        "geo_captured_at",
        "geo_accuracy_meters",
        "geo_longitude",
        "geo_latitude",
        "affected_families_count",
        "affected_people_count",
        "landmark",
        "ward_or_gp",
        "pin_code",
        "additional_categories",
        "release_reason",
        "released_to_pool_at",
        "occupancy_status",
        "claimed_at",
        "claimed_by_user_id",
        "claimed_by_organization_id",
        "verification_notes",
        "verified_at",
        "verified_by_user_id",
        "verified_by_organization_id",
        "verification_status",
        "target_organization_id",
        "distribution_mode",
    )
    existing_cn = _existing_columns_for_downgrade("community_needs", cn_cols_to_drop)
    if is_pg:
        for col in cn_cols_to_drop:
            if col in existing_cn:
                op.drop_column("community_needs", col)
    else:
        with op.batch_alter_table("community_needs") as batch_op:
            for col in cn_cols_to_drop:
                if col in existing_cn:
                    batch_op.drop_column(col)

    wp_cols = _existing_columns_for_downgrade("worker_profiles", ("ai_assist_enabled",))
    if "ai_assist_enabled" in wp_cols:
        if is_pg:
            op.drop_column("worker_profiles", "ai_assist_enabled")
        else:
            with op.batch_alter_table("worker_profiles") as batch_op:
                batch_op.drop_column("ai_assist_enabled")
