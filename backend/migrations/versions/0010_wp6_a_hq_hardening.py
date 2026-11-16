"""WP6-A Headquarters Uniqueness and Coordinate Hardening.

Revision ID: 0010_wp6_a_hq_hardening
Revises: 0009_wp6_d_lifecycle_and_activity
Create Date: 2026-11-15 14:15:00.000000

Hardens data integrity for organization branches:
- Replaces non-unique is_headquarters index with a database-level partial unique index:
  uq_org_branches_one_hq_per_org on organization_branches(organization_id) WHERE is_headquarters = TRUE
  guaranteeing at most one operational headquarters branch per organization at the database level.
- Adds check constraints enforcing valid coordinate ranges:
  ck_org_branches_latitude_valid: latitude in [-90.0, 90.0]
  ck_org_branches_longitude_valid: longitude in [-180.0, 180.0]
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

# revision identifiers, used by Alembic.
revision: str = "0010_wp6_a_hq_hardening"
down_revision: str | Sequence[str] | None = "0009_wp6_d_lifecycle_and_activity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply partial unique index for headquarters and coordinate bounds constraints."""
    if not context.is_offline_mode():
        bind = op.get_bind()
        insp = sa.inspect(bind)
        if not insp.has_table("organization_branches"):
            return

    # 1. Drop existing non-unique is_headquarters index if present
    op.execute("DROP INDEX IF EXISTS ix_organization_branches_is_headquarters")

    # 2. Create partial unique index guaranteeing at most 1 HQ per organization
    op.create_index(
        "uq_org_branches_one_hq_per_org",
        "organization_branches",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("is_headquarters = TRUE"),
        sqlite_where=sa.text("is_headquarters = 1"),
    )

    # 3. Add coordinate bounds check constraints using batch mode for SQLite/PostgreSQL compatibility
    with op.batch_alter_table("organization_branches") as batch_op:
        batch_op.create_check_constraint(
            "ck_org_branches_latitude_valid",
            "latitude IS NULL OR (latitude >= -90.0 AND latitude <= 90.0)",
        )
        batch_op.create_check_constraint(
            "ck_org_branches_longitude_valid",
            "longitude IS NULL OR (longitude >= -180.0 AND longitude <= 180.0)",
        )


def downgrade() -> None:
    """Revert partial unique index and coordinate constraints."""
    if not context.is_offline_mode():
        bind = op.get_bind()
        insp = sa.inspect(bind)
        if not insp.has_table("organization_branches"):
            return

    # 1. Drop coordinate bounds constraints using batch mode for SQLite/PostgreSQL compatibility
    with op.batch_alter_table("organization_branches") as batch_op:
        batch_op.drop_constraint(
            "ck_org_branches_longitude_valid",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_org_branches_latitude_valid",
            type_="check",
        )

    # 2. Drop partial unique index
    op.execute("DROP INDEX IF EXISTS uq_org_branches_one_hq_per_org")

    # 3. Recreate non-unique is_headquarters index
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_organization_branches_is_headquarters ON organization_branches (is_headquarters)"
    )
