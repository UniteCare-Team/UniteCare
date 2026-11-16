"""WP6-A Organization Core schema.

Revision ID: 0006_wp6_a_organization_core
Revises: 0005_wp5_d_sessions
Create Date: 2026-11-15 13:00:00.000000

Creates organizations and organization_branches tables for NGO domain:
- organizations: NGO organization profile, legal identifiers, verification status, HQ details
- organization_branches: Operational branch offices belonging to an organization
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0006_wp6_a_organization_core"
down_revision: str | Sequence[str] | None = "0005_wp5_d_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create organizations and organization_branches tables, constraints, and indexes."""
    # Ensure alembic_version can accommodate long revision IDs on PostgreSQL
    try:
        op.execute(
            "ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(128);"
        )
    except Exception:  # noqa: BLE001, S110
        pass

    # ------------------------------------------------------------------
    # 1. organizations
    # ------------------------------------------------------------------
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=True),
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column(
            "category",
            sa.String(length=64),
            server_default=sa.text("'community_development'"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("mission_statement", sa.Text(), nullable=True),
        sa.Column("registration_number", sa.String(length=100), nullable=True),
        sa.Column("tax_identifier", sa.String(length=100), nullable=True),
        sa.Column("registration_date", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column(
            "verification_status",
            sa.String(length=32),
            server_default=sa.text("'unverified'"),
            nullable=False,
        ),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("website_url", sa.String(length=512), nullable=True),
        sa.Column("address_line1", sa.String(length=255), nullable=True),
        sa.Column("address_line2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state_province", sa.String(length=100), nullable=True),
        sa.Column("postal_code", sa.String(length=32), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("operating_areas", sa.Text(), nullable=True),
        sa.Column("jurisdiction", sa.String(length=100), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
        sa.CheckConstraint(
            "status IN ('active', 'pending', 'suspended', 'inactive')",
            name=op.f("ck_organizations_organizations_status_valid"),
        ),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'pending', 'verified', 'rejected')",
            name=op.f("ck_organizations_organizations_verification_status_valid"),
        ),
        sa.CheckConstraint(
            "category IN ('disaster_relief', 'healthcare', 'education', 'child_welfare', 'community_development', 'food_and_nutrition', 'housing_and_shelter', 'environment', 'other')",
            name=op.f("ck_organizations_organizations_category_valid"),
        ),
    )

    op.create_index(
        op.f("ix_organizations_slug"),
        "organizations",
        ["slug"],
        unique=True,
    )
    op.create_index(
        op.f("ix_organizations_status"),
        "organizations",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organizations_verification_status"),
        "organizations",
        ["verification_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organizations_category"),
        "organizations",
        ["category"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organizations_registration_number"),
        "organizations",
        ["registration_number"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # 2. organization_branches
    # ------------------------------------------------------------------
    op.create_table(
        "organization_branches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("branch_code", sa.String(length=64), nullable=False),
        sa.Column(
            "is_headquarters",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "operational_status",
            sa.String(length=32),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("contact_phone", sa.String(length=32), nullable=True),
        sa.Column("address_line1", sa.String(length=255), nullable=True),
        sa.Column("address_line2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state_province", sa.String(length=100), nullable=True),
        sa.Column("postal_code", sa.String(length=32), nullable=True),
        sa.Column("country_code", sa.String(length=2), nullable=True),
        sa.Column("latitude", sa.Float(), nullable=True),
        sa.Column("longitude", sa.Float(), nullable=True),
        sa.Column("coverage_area", sa.String(length=255), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_branches")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_organization_branches_organization_id_organizations"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "organization_id",
            "branch_code",
            name=op.f("uq_organization_branches_org_branch_code"),
        ),
        sa.CheckConstraint(
            "operational_status IN ('active', 'standby', 'temporarily_closed', 'inactive')",
            name=op.f(
                "ck_organization_branches_organization_branches_operational_status_valid"
            ),
        ),
    )

    op.create_index(
        op.f("ix_organization_branches_organization_id"),
        "organization_branches",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_branches_operational_status"),
        "organization_branches",
        ["operational_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_organization_branches_is_headquarters"),
        "organization_branches",
        ["is_headquarters"],
        unique=False,
    )


def downgrade() -> None:
    """Drop organization_branches and organizations tables."""
    op.execute("DROP INDEX IF EXISTS ix_organization_branches_is_headquarters")
    op.execute("DROP INDEX IF EXISTS uq_org_branches_one_hq_per_org")
    op.execute("DROP INDEX IF EXISTS ix_organization_branches_operational_status")
    op.execute("DROP INDEX IF EXISTS ix_organization_branches_organization_id")
    if not context.is_offline_mode():
        bind = op.get_bind()
        insp = sa.inspect(bind)
        if insp.has_table("organization_branches"):
            op.drop_table("organization_branches")
    else:
        op.drop_table("organization_branches")

    op.execute("DROP INDEX IF EXISTS ix_organizations_registration_number")
    op.execute("DROP INDEX IF EXISTS ix_organizations_category")
    op.execute("DROP INDEX IF EXISTS ix_organizations_verification_status")
    op.execute("DROP INDEX IF EXISTS ix_organizations_status")
    op.execute("DROP INDEX IF EXISTS ix_organizations_slug")
    if not context.is_offline_mode():
        bind = op.get_bind()
        insp = sa.inspect(bind)
        if insp.has_table("organizations"):
            op.drop_table("organizations")
    else:
        op.drop_table("organizations")
