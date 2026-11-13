"""WP5-C Mobile OTP Authentication schema.

Revision ID: 0003_wp5_c_otp_challenges
Revises: 0002_wp5_a_identity_core
Create Date: 2026-11-12 19:50:00.000000

Creates mobile OTP challenge table:
- otp_challenges: OTP challenge lifecycle, HMAC digest, attempts, rate-limiting, and delivery state
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_wp5_c_otp_challenges"
down_revision: str | Sequence[str] | None = "0002_wp5_a_identity_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create otp_challenges table, constraints, and indexes."""
    op.create_table(
        "otp_challenges",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("phone", sa.String(length=32), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "identifier_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("user_identifiers.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "purpose",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'login'"),
        ),
        sa.Column("otp_digest", sa.String(length=128), nullable=False),
        sa.Column("salt", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column(
            "delivery_status",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'pending'"),
        ),
        sa.Column(
            "attempts_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("5"),
        ),
        sa.Column("resend_cooldown_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "request_source_fingerprint",
            sa.String(length=128),
            nullable=True,
        ),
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
            "status IN ('pending', 'verified', 'failed', 'locked', 'expired', 'superseded')",
            name="ck_otp_challenges_status_valid",
        ),
        sa.CheckConstraint(
            "purpose IN ('login', 'registration', 'phone_change', 'recovery')",
            name="ck_otp_challenges_purpose_valid",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('pending', 'sent', 'failed')",
            name="ck_otp_challenges_delivery_status_valid",
        ),
        sa.CheckConstraint(
            "attempts_count >= 0",
            name="ck_otp_challenges_attempts_non_negative",
        ),
        sa.CheckConstraint(
            "max_attempts > 0",
            name="ck_otp_challenges_max_attempts_positive",
        ),
    )

    op.create_index(
        "ix_otp_challenges_phone",
        "otp_challenges",
        ["phone"],
    )
    op.create_index(
        "ix_otp_challenges_user_id",
        "otp_challenges",
        ["user_id"],
    )
    op.create_index(
        "ix_otp_challenges_identifier_id",
        "otp_challenges",
        ["identifier_id"],
    )
    op.create_index(
        "ix_otp_challenges_purpose",
        "otp_challenges",
        ["purpose"],
    )
    op.create_index(
        "ix_otp_challenges_status",
        "otp_challenges",
        ["status"],
    )
    op.create_index(
        "ix_otp_challenges_delivery_status",
        "otp_challenges",
        ["delivery_status"],
    )
    op.create_index(
        "ix_otp_challenges_phone_status",
        "otp_challenges",
        ["phone", "status"],
    )
    op.create_index(
        "ix_otp_challenges_user_purpose",
        "otp_challenges",
        ["user_id", "purpose"],
    )
    op.create_index(
        "ix_otp_challenges_expires_at",
        "otp_challenges",
        ["expires_at"],
    )
    op.create_index(
        "ix_otp_challenges_created_at",
        "otp_challenges",
        ["created_at"],
    )
    op.create_index(
        "ix_otp_challenges_source_fingerprint",
        "otp_challenges",
        ["request_source_fingerprint"],
    )


def downgrade() -> None:
    """Drop otp_challenges table and associated indexes."""
    op.drop_index("ix_otp_challenges_source_fingerprint", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_created_at", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_expires_at", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_user_purpose", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_phone_status", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_delivery_status", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_status", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_purpose", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_identifier_id", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_user_id", table_name="otp_challenges")
    op.drop_index("ix_otp_challenges_phone", table_name="otp_challenges")
    op.drop_table("otp_challenges")
