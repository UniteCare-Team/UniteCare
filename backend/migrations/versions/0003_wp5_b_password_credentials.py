"""WP5-B Password Credentials and MFA Schema.

Revision ID: 0003_wp5_b_password_credentials
Revises: 0002_wp5_a_identity_core
Create Date: 2026-11-13 11:30:00.000000

Creates credential, MFA, challenge, recovery code, reset token, and rate limit tables:
- user_password_credentials: Argon2id password hashes and revocation timestamps
- user_mfa_credentials: Encrypted TOTP secrets, activation and revocation tracking
- mfa_challenges: Persistent MFA challenge state with attempt tracking
- user_mfa_recovery_codes: Single-use recovery codes bound via composite foreign key
- password_reset_tokens: Expiring reset and invitation tokens bound to email identifiers
- auth_rate_limit_buckets: Atomic rate limit tracking buckets for IP and target sliding windows
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_wp5_b_password_credentials"
down_revision: str | Sequence[str] | None = "0002_wp5_a_identity_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create WP5-B credential tables, constraints, indexes, and triggers."""
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # ------------------------------------------------------------------
    # 1. user_password_credentials
    # ------------------------------------------------------------------
    op.create_table(
        "user_password_credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "algorithm",
            sa.String(length=32),
            server_default=sa.text("'argon2id'"),
            nullable=False,
        ),
        sa.Column(
            "credentials_revoked_at",
            sa.DateTime(timezone=True),
            nullable=True,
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_password_credentials")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_password_credentials_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "user_id",
            name=op.f("uq_user_password_credentials_user_id"),
        ),
        sa.CheckConstraint(
            "length(trim(password_hash)) > 0",
            name=op.f("ck_user_password_credentials_hash_non_empty"),
        ),
        sa.CheckConstraint(
            "algorithm IN ('argon2id')",
            name=op.f("ck_user_password_credentials_algorithm_valid"),
        ),
    )

    # ------------------------------------------------------------------
    # 2. user_mfa_credentials
    # ------------------------------------------------------------------
    op.create_table(
        "user_mfa_credentials",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "mfa_type",
            sa.String(length=16),
            server_default=sa.text("'totp'"),
            nullable=False,
        ),
        sa.Column("encrypted_secret", sa.String(length=512), nullable=False),
        sa.Column(
            "is_enabled",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column(
            "enrolled_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_verified_step", sa.BigInteger(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(length=64), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_mfa_credentials")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_mfa_credentials_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "id",
            "user_id",
            name=op.f("uq_user_mfa_credentials_id_user_id"),
        ),
        sa.CheckConstraint(
            "mfa_type IN ('totp')",
            name=op.f("ck_user_mfa_credentials_mfa_type_valid"),
        ),
        sa.CheckConstraint(
            "length(trim(encrypted_secret)) > 0",
            name=op.f("ck_user_mfa_credentials_secret_non_empty"),
        ),
    )
    op.create_index(
        "ix_user_mfa_credentials_active_user",
        "user_mfa_credentials",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_enabled IS TRUE AND revoked_at IS NULL"),
        sqlite_where=sa.text("is_enabled = 1 AND revoked_at IS NULL"),
    )

    # ------------------------------------------------------------------
    # 3. mfa_challenges
    # ------------------------------------------------------------------
    op.create_table(
        "mfa_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("verified_identifier_id", sa.Uuid(), nullable=False),
        sa.Column("mfa_credential_id", sa.Uuid(), nullable=True),
        sa.Column("challenge_type", sa.String(length=16), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "pending_encrypted_secret",
            sa.String(length=512),
            nullable=True,
        ),
        sa.Column(
            "attempts_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "max_attempts",
            sa.Integer(),
            server_default=sa.text("5"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mfa_challenges")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_mfa_challenges_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_identifier_id"],
            ["user_identifiers.id"],
            name=op.f("fk_mfa_challenges_verified_identifier_id_user_identifiers"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["mfa_credential_id", "user_id"],
            ["user_mfa_credentials.id", "user_mfa_credentials.user_id"],
            name=op.f("fk_mfa_challenges_credential_user"),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "token_hash",
            name=op.f("uq_mfa_challenges_token_hash"),
        ),
        sa.CheckConstraint(
            "challenge_type IN ('login', 'enrollment')",
            name=op.f("ck_mfa_challenges_challenge_type_valid"),
        ),
        sa.CheckConstraint(
            "attempts_count >= 0 AND attempts_count <= max_attempts",
            name=op.f("ck_mfa_challenges_attempts_valid"),
        ),
        sa.CheckConstraint(
            "("
            "(challenge_type = 'login' AND mfa_credential_id IS NOT NULL AND pending_encrypted_secret IS NULL) OR "
            "(challenge_type = 'enrollment' AND mfa_credential_id IS NULL AND pending_encrypted_secret IS NOT NULL)"
            ")",
            name=op.f("ck_mfa_challenges_challenge_shape_valid"),
        ),
    )
    op.create_index(
        "ix_mfa_challenges_active_lookup",
        "mfa_challenges",
        ["token_hash"],
        unique=False,
        postgresql_where=sa.text("consumed_at IS NULL"),
        sqlite_where=sa.text("consumed_at IS NULL"),
    )

    # ------------------------------------------------------------------
    # 4. user_mfa_recovery_codes
    # ------------------------------------------------------------------
    op.create_table(
        "user_mfa_recovery_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mfa_credential_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=255), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_mfa_recovery_codes")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_mfa_recovery_codes_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["mfa_credential_id", "user_id"],
            ["user_mfa_credentials.id", "user_mfa_credentials.user_id"],
            name=op.f("fk_user_mfa_recovery_codes_credential_user"),
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "length(trim(code_hash)) > 0",
            name=op.f("ck_user_mfa_recovery_codes_code_hash_non_empty"),
        ),
    )
    op.create_index(
        "ix_user_mfa_recovery_codes_active",
        "user_mfa_recovery_codes",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("consumed_at IS NULL AND revoked_at IS NULL"),
        sqlite_where=sa.text("consumed_at IS NULL AND revoked_at IS NULL"),
    )

    # ------------------------------------------------------------------
    # 5. password_reset_tokens
    # ------------------------------------------------------------------
    op.create_table(
        "password_reset_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("verified_identifier_id", sa.Uuid(), nullable=False),
        sa.Column(
            "token_type",
            sa.String(length=16),
            server_default=sa.text("'reset'"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_password_reset_tokens")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_password_reset_tokens_user_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["verified_identifier_id"],
            ["user_identifiers.id"],
            name=op.f(
                "fk_password_reset_tokens_verified_identifier_id_user_identifiers"
            ),
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "token_hash",
            name=op.f("uq_password_reset_tokens_token_hash"),
        ),
        sa.CheckConstraint(
            "token_type IN ('reset', 'invitation')",
            name=op.f("ck_password_reset_tokens_token_type_valid"),
        ),
        sa.CheckConstraint(
            "length(trim(token_hash)) > 0",
            name=op.f("ck_password_reset_tokens_token_hash_non_empty"),
        ),
    )
    op.create_index(
        "ix_password_reset_tokens_active",
        "password_reset_tokens",
        ["token_hash"],
        unique=False,
        postgresql_where=sa.text("consumed_at IS NULL"),
        sqlite_where=sa.text("consumed_at IS NULL"),
    )

    # ------------------------------------------------------------------
    # 6. auth_rate_limit_buckets
    # ------------------------------------------------------------------
    op.create_table(
        "auth_rate_limit_buckets",
        sa.Column("bucket_key", sa.String(length=128), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "bucket_key",
            name=op.f("pk_auth_rate_limit_buckets"),
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name=op.f("ck_auth_rate_limit_buckets_attempt_count_non_negative"),
        ),
    )
    op.create_index(
        op.f("ix_auth_rate_limit_buckets_window"),
        "auth_rate_limit_buckets",
        ["window_start"],
        unique=False,
    )

    # ------------------------------------------------------------------
    # 7. PostgreSQL Ownership Integrity Triggers
    # ------------------------------------------------------------------
    if is_postgres:
        # Trigger 1: MFA Challenge Identifier Ownership & Verification
        op.execute(
            """
            CREATE OR REPLACE FUNCTION fn_enforce_mfa_challenge_identifier()
            RETURNS TRIGGER AS $$
            DECLARE
                v_user_id UUID;
                v_is_verified BOOLEAN;
                v_type VARCHAR;
            BEGIN
                SELECT user_id, is_verified, identifier_type INTO v_user_id, v_is_verified, v_type
                FROM user_identifiers
                WHERE id = NEW.verified_identifier_id;

                IF NOT FOUND THEN
                    RAISE EXCEPTION 'MFA challenge identifier % does not exist', NEW.verified_identifier_id;
                END IF;

                IF v_user_id != NEW.user_id THEN
                    RAISE EXCEPTION 'MFA challenge identifier % does not belong to user %',
                        NEW.verified_identifier_id, NEW.user_id;
                END IF;

                IF v_type != 'email' THEN
                    RAISE EXCEPTION 'MFA challenge identifier % must be an email identifier, got %',
                        NEW.verified_identifier_id, v_type;
                END IF;

                IF v_is_verified IS NOT TRUE THEN
                    RAISE EXCEPTION 'MFA challenge identifier % must be verified', NEW.verified_identifier_id;
                END IF;

                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER tg_mfa_challenges_identifier_check
            BEFORE INSERT OR UPDATE ON mfa_challenges
            FOR EACH ROW EXECUTE FUNCTION fn_enforce_mfa_challenge_identifier();
            """
        )

        # Trigger 2: Password Reset vs Invitation Token Identifier Verification
        op.execute(
            """
            CREATE OR REPLACE FUNCTION fn_enforce_token_identifier()
            RETURNS TRIGGER AS $$
            DECLARE
                v_user_id UUID;
                v_is_verified BOOLEAN;
                v_type VARCHAR;
            BEGIN
                SELECT user_id, is_verified, identifier_type INTO v_user_id, v_is_verified, v_type
                FROM user_identifiers
                WHERE id = NEW.verified_identifier_id;

                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Token identifier % does not exist', NEW.verified_identifier_id;
                END IF;

                IF v_user_id != NEW.user_id THEN
                    RAISE EXCEPTION 'Token identifier % does not belong to user %',
                        NEW.verified_identifier_id, NEW.user_id;
                END IF;

                IF v_type != 'email' THEN
                    RAISE EXCEPTION 'Token identifier % must be an email identifier, got %',
                        NEW.verified_identifier_id, v_type;
                END IF;

                IF NEW.token_type = 'reset' AND v_is_verified IS NOT TRUE THEN
                    RAISE EXCEPTION 'Password reset token % requires a verified email identifier', NEW.id;
                END IF;

                -- Note: 'invitation' tokens allow unverified email identifiers
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER tg_password_reset_tokens_identifier_check
            BEFORE INSERT OR UPDATE ON password_reset_tokens
            FOR EACH ROW EXECUTE FUNCTION fn_enforce_token_identifier();
            """
        )


def downgrade() -> None:
    """Drop WP5-B triggers, functions, and tables in reverse dependency order."""
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    # Drop triggers and functions if postgresql
    if is_postgres:
        op.execute(
            "DROP TRIGGER IF EXISTS tg_password_reset_tokens_identifier_check ON password_reset_tokens;"
        )
        op.execute("DROP FUNCTION IF EXISTS fn_enforce_token_identifier();")
        op.execute(
            "DROP TRIGGER IF EXISTS tg_mfa_challenges_identifier_check ON mfa_challenges;"
        )
        op.execute("DROP FUNCTION IF EXISTS fn_enforce_mfa_challenge_identifier();")

    # Drop tables in reverse dependency order
    op.drop_table("auth_rate_limit_buckets")
    op.drop_table("password_reset_tokens")
    op.drop_table("user_mfa_recovery_codes")
    op.drop_table("mfa_challenges")
    op.drop_table("user_mfa_credentials")
    op.drop_table("user_password_credentials")
