"""Merge WP5-B password/MFA and WP5-C mobile OTP migration branches.

Revision ID: 0004_wp5_bc_auth_merge
Revises: 0003_wp5_b_password_credentials, 0003_wp5_c_otp_challenges

This revision joins the independent WP5-B and WP5-C schema branches.
It intentionally performs no schema operations.
"""

from collections.abc import Sequence

revision: str = "0004_wp5_bc_auth_merge"
down_revision: str | Sequence[str] | None = (
    "0003_wp5_b_password_credentials",
    "0003_wp5_c_otp_challenges",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Join the WP5-B and WP5-C migration branches."""


def downgrade() -> None:
    """Restore the two independent migration branches."""
