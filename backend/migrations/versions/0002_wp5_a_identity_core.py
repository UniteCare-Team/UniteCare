"""WP5-A Identity Core & Database Foundation schema.

Revision ID: 0002_wp5_a_identity_core
Revises: 0001_initial_baseline
Create Date: 2026-11-12 17:15:00.000000

Creates canonical identity tables:
- users: Canonical user accounts and lifecycle status
- user_identifiers: Login identifiers (email, phone), verification and primary state
- user_role_grants: Role capabilities scoped to platform, organization, branch, or jurisdiction
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_wp5_a_identity_core"
down_revision: str | Sequence[str] | None = "0001_initial_baseline"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create identity core tables, constraints, and indexes."""
    # ------------------------------------------------------------------
    # 1. users
    # ------------------------------------------------------------------
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "status_changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("status_reason", sa.String(length=255), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.CheckConstraint(
            "status IN ('active', 'restricted', 'suspended', 'deactivated', 'banned')",
            name=op.f("ck_users_status_valid"),
        ),
    )
    op.create_index(op.f("ix_users_status"), "users", ["status"], unique=False)

    # ------------------------------------------------------------------
    # 2. user_identifiers
    # ------------------------------------------------------------------
    op.create_table(
        "user_identifiers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("identifier_type", sa.String(length=16), nullable=False),
        sa.Column("normalized_value", sa.String(length=320), nullable=False),
        sa.Column(
            "is_verified",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "is_primary",
            sa.Boolean(),
            server_default=sa.false(),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_identifiers")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_identifiers_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "identifier_type",
            "normalized_value",
            name=op.f("uq_user_identifiers_type_value"),
        ),
        sa.CheckConstraint(
            "identifier_type IN ('email', 'phone')",
            name=op.f("ck_user_identifiers_type_valid"),
        ),
        sa.CheckConstraint(
            "length(trim(normalized_value)) > 0",
            name=op.f("ck_user_identifiers_normalized_value_non_empty"),
        ),
        sa.CheckConstraint(
            "(NOT is_primary) OR is_verified",
            name=op.f("ck_user_identifiers_primary_verified"),
        ),
        sa.CheckConstraint(
            "(is_verified AND verified_at IS NOT NULL) OR "
            "((NOT is_verified) AND verified_at IS NULL)",
            name=op.f("ck_user_identifiers_verified_timestamp"),
        ),
    )
    op.create_index(
        op.f("ix_user_identifiers_user_id"),
        "user_identifiers",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_identifiers_primary",
        "user_identifiers",
        ["user_id", "identifier_type"],
        unique=True,
        postgresql_where=sa.text("is_primary IS TRUE"),
        sqlite_where=sa.text("is_primary = 1"),
    )

    # ------------------------------------------------------------------
    # 3. user_role_grants
    # ------------------------------------------------------------------
    op.create_table(
        "user_role_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("role_code", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=True),
        sa.Column("jurisdiction_code", sa.String(length=64), nullable=True),
        sa.Column("scope_key", sa.String(length=128), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("granted_by_user_id", sa.Uuid(), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_role_grants")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_role_grants_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["granted_by_user_id"],
            ["users.id"],
            name=op.f("fk_user_role_grants_granted_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by_user_id"],
            ["users.id"],
            name=op.f("fk_user_role_grants_revoked_by_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "role_code IN ("
            "'platform_admin', 'ngo_owner', 'ngo_hq_admin', 'branch_admin', "
            "'department_operations_manager', 'finance_manager', 'volunteer', "
            "'independent_social_worker', 'field_reporter', 'donor', "
            "'government_district', 'government_state', 'government_central')",
            name=op.f("ck_user_role_grants_role_code_valid"),
        ),
        sa.CheckConstraint(
            "scope_type IN ('platform', 'organization', 'branch', 'government_jurisdiction')",
            name=op.f("ck_user_role_grants_scope_type_valid"),
        ),
        sa.CheckConstraint(
            "length(trim(scope_key)) > 0",
            name=op.f("ck_user_role_grants_scope_key_non_empty"),
        ),
        sa.CheckConstraint(
            "(scope_type != 'platform') OR "
            "(scope_id IS NULL AND jurisdiction_code IS NULL)",
            name=op.f("ck_user_role_grants_platform_scope_shape"),
        ),
        sa.CheckConstraint(
            "(scope_type NOT IN ('organization', 'branch')) OR "
            "(scope_id IS NOT NULL AND jurisdiction_code IS NULL)",
            name=op.f("ck_user_role_grants_org_branch_scope_shape"),
        ),
        sa.CheckConstraint(
            "(scope_type != 'government_jurisdiction') OR "
            "(scope_id IS NOT NULL OR jurisdiction_code IS NOT NULL)",
            name=op.f("ck_user_role_grants_gov_scope_shape"),
        ),
        sa.CheckConstraint(
            "("
            "role_code IN ('platform_admin', 'independent_social_worker', 'field_reporter', 'donor') AND scope_type = 'platform' OR "
            "role_code IN ('ngo_owner', 'ngo_hq_admin') AND scope_type = 'organization' OR "
            "role_code = 'branch_admin' AND scope_type = 'branch' OR "
            "role_code IN ('department_operations_manager', 'finance_manager') AND scope_type IN ('organization', 'branch') OR "
            "role_code = 'volunteer' AND scope_type IN ('platform', 'organization', 'branch') OR "
            "role_code IN ('government_district', 'government_state', 'government_central') AND scope_type = 'government_jurisdiction'"
            ")",
            name=op.f("ck_user_role_grants_role_scope_valid"),
        ),
    )
    op.create_index(
        op.f("ix_user_role_grants_user_id"),
        "user_role_grants",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_grants_role_code"),
        "user_role_grants",
        ["role_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_grants_scope_type"),
        "user_role_grants",
        ["scope_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_grants_scope_id"),
        "user_role_grants",
        ["scope_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_grants_jurisdiction_code"),
        "user_role_grants",
        ["jurisdiction_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_grants_scope_key"),
        "user_role_grants",
        ["scope_key"],
        unique=False,
    )
    op.create_index(
        op.f("ix_user_role_grants_revoked_at"),
        "user_role_grants",
        ["revoked_at"],
        unique=False,
    )
    op.create_index(
        "ix_user_role_grants_scope_lookup",
        "user_role_grants",
        ["scope_type", "scope_id", "jurisdiction_code"],
        unique=False,
    )
    op.create_index(
        "ix_user_role_grants_unique_active",
        "user_role_grants",
        ["user_id", "role_code", "scope_key"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
        sqlite_where=sa.text("revoked_at IS NULL"),
    )


def downgrade() -> None:
    """Drop identity core tables in reverse dependency order."""
    op.drop_table("user_role_grants")
    op.drop_table("user_identifiers")
    op.drop_table("users")
