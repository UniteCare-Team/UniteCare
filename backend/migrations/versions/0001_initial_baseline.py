"""Initial empty baseline migration.

Revision ID: 0001_initial_baseline
Revises: None
Create Date: 2026-11-06 18:30:00.000000

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_initial_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: baseline has no schema changes."""


def downgrade() -> None:
    """Downgrade schema: baseline has no schema changes."""
