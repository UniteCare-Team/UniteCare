"""PostgreSQL live integration tests for WP5-B migrations, triggers, constraints, and partial indexes.

Mandatory PostgreSQL verification targeting TEST_DATABASE_URL on localhost:5433/unitecare_test_db.
Skips cleanly only if TEST_DATABASE_URL is absent.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import (
    MfaChallenge,
    PasswordResetToken,
    UserMfaCredential,
    UserMfaRecoveryCode,
)
from app.core.config import Settings
from app.core.logging import configure_logging
from app.identity import IdentifierType, IdentityRepository
from tests.test_database_integration import get_test_database_url

BACKEND_DIR = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"


@pytest.fixture(autouse=True)
def reset_logging_after_test():
    """Ensure centralized logging handlers are preserved after Alembic commands."""
    yield
    configure_logging()


def _build_alembic_config() -> Config:
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


@pytest.fixture
def pg_engine() -> Generator[Engine]:
    """Provide a SQLAlchemy Engine bound to TEST_DATABASE_URL, skipping if unset."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    engine = create_engine(test_url, pool_pre_ping=True)
    yield engine
    engine.dispose()


@pytest.fixture
def pg_migrated_db(
    pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> Generator[Engine]:
    """Ensure Alembic migration is applied to PostgreSQL before test execution."""
    test_url = get_test_database_url()
    assert test_url is not None

    test_settings = Settings(database_url=test_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    from sqlalchemy import text

    valid_revs = {
        "0001_initial_baseline",
        "0002_wp5_a_identity_core",
        "0003_wp5_b_password_credentials",
        "0003_wp5_c_otp_challenges",
        "0004_wp5_bc_auth_merge",
        "0005_wp5_d_sessions",
        "0006_wp6_a_organization_core",
        "0007_wp6_a_hq_hardening",
        "0007_wp6_b_onboarding",
        "0008_wp6_c_governance_and_invitations",
        "0009_wp6_d_lifecycle_persistence",
        "0010_unified_ngo_registration_and_membership",
        "0011_needs_and_collaboration",
        "0012_wp7_needs_officer_workspace",
        "0013_mobile_otp_members_kyc_and_idempotency",
        "0014_volunteer_onboarding_applications",
        "0015_needs_officer_workspace_upgrade",
        "0016_unified_similarity_and_intake",
        "0017_mobile_profile_assignments_and_gps",
        "0018_reporter_distribution_verification_pool",
        "0019_need_officer_requests_field_intake",
        "0020_ai_gateway_persistent_accounting",
        "0021_ai_matching_context_verification",
        "0022_ai_cluster_context_verification",
        "0023_mt07_multi_ngo_contribution_lifecycle",
        "0024_mt07_volunteer_assignment_coordination",
        "0025_mt07_assistance_delivery_and_impact",
    }
    with pg_engine.begin() as conn:
        has_alembic = conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'alembic_version')"
            )
        ).scalar()
        if has_alembic:
            curr = conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
            if curr not in valid_revs:
                tables_to_clean = [
                    "duplicate_organization_candidates",
                    "application_correction_requests",
                    "organization_verification_reviews",
                    "organization_documents",
                    "application_revisions",
                    "organization_applications",
                    "applicant_email_verifications",
                    "organization_branches",
                    "organizations",
                ]
                for tbl in tables_to_clean:
                    conn.execute(text(f"DROP TABLE IF EXISTS {tbl} CASCADE"))
                conn.execute(
                    text(
                        "UPDATE alembic_version SET version_num = '0005_wp5_d_sessions'"
                    )
                )

    cfg = _build_alembic_config()
    command.upgrade(cfg, "head")
    yield pg_engine


@pytest.fixture
def pg_session(pg_migrated_db: Engine) -> Generator[Session]:
    """Provide an isolated database session on PostgreSQL, rolling back after every test."""
    factory = sessionmaker(
        bind=pg_migrated_db,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


# ==============================================================================
# Live Migration Lifecycle Tests on PostgreSQL
# ==============================================================================


def test_postgresql_migration_upgrade_and_downgrade_cycle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Full migration upgrade 0003, downgrade to 0002, and re-upgrade on PostgreSQL."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    test_settings = Settings(database_url=test_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    cfg = _build_alembic_config()

    # Ensure upgrade to 0003 head runs cleanly
    command.upgrade(cfg, "head")

    # Downgrade to 0002_wp5_a_identity_core (drops triggers, functions, and WP5-B tables)
    command.downgrade(cfg, "0002_wp5_a_identity_core")

    # Re-upgrade to head (re-creates tables, constraints, triggers)
    command.upgrade(cfg, "head")


# ==============================================================================
# Live PostgreSQL Trigger Tests
# ==============================================================================


def test_postgresql_trigger_mfa_challenge_identifier_ownership_and_type(
    pg_session: Session,
) -> None:
    """Trigger tg_mfa_challenges_identifier_check rejects cross-user, unverified, or non-email."""
    repo = IdentityRepository(pg_session)
    user_a = repo.create_user()
    user_b = repo.create_user()

    # User A identifiers
    verified_email_a = repo.add_identifier(
        user_a.id, IdentifierType.EMAIL, "a.verified@unitecare.org", is_verified=True
    )
    unverified_email_a = repo.add_identifier(
        user_a.id, IdentifierType.EMAIL, "a.unverified@unitecare.org", is_verified=False
    )
    verified_phone_a = repo.add_identifier(
        user_a.id, IdentifierType.PHONE, "+919876543210", is_verified=True
    )

    # User B identifier
    verified_email_b = repo.add_identifier(
        user_b.id, IdentifierType.EMAIL, "b.verified@unitecare.org", is_verified=True
    )

    now = datetime.now(UTC)

    # Case 1: Matching user, verified, and email -> SUCCEEDS
    valid_chal = MfaChallenge(
        user_id=user_a.id,
        verified_identifier_id=verified_email_a.id,
        challenge_type="enrollment",
        token_hash="test_token_hash_ok_pg",
        pending_encrypted_secret="v1$test_secret",
        expires_at=now + timedelta(minutes=5),
    )
    pg_session.add(valid_chal)
    pg_session.flush()

    # Case 2: Cross-user identifier (User A challenge with User B identifier) -> REJECTED BY TRIGGER
    cross_user_chal = MfaChallenge(
        user_id=user_a.id,
        verified_identifier_id=verified_email_b.id,
        challenge_type="enrollment",
        token_hash="test_token_hash_cross_pg",
        pending_encrypted_secret="v1$test_secret",
        expires_at=now + timedelta(minutes=5),
    )
    with (
        pytest.raises(DBAPIError, match="does not belong to user"),
        pg_session.begin_nested(),
    ):
        pg_session.add(cross_user_chal)
        pg_session.flush()

    # Case 3: Unverified email identifier -> REJECTED BY TRIGGER
    unverified_chal = MfaChallenge(
        user_id=user_a.id,
        verified_identifier_id=unverified_email_a.id,
        challenge_type="enrollment",
        token_hash="test_token_hash_unver_pg",
        pending_encrypted_secret="v1$test_secret",
        expires_at=now + timedelta(minutes=5),
    )
    with pytest.raises(DBAPIError, match="must be verified"), pg_session.begin_nested():
        pg_session.add(unverified_chal)
        pg_session.flush()

    # Case 4: Non-email identifier (phone) -> REJECTED BY TRIGGER
    phone_chal = MfaChallenge(
        user_id=user_a.id,
        verified_identifier_id=verified_phone_a.id,
        challenge_type="enrollment",
        token_hash="test_token_hash_phone_pg",
        pending_encrypted_secret="v1$test_secret",
        expires_at=now + timedelta(minutes=5),
    )
    with (
        pytest.raises(DBAPIError, match="must be an email identifier"),
        pg_session.begin_nested(),
    ):
        pg_session.add(phone_chal)
        pg_session.flush()


def test_postgresql_trigger_token_identifier_ownership_and_invitation_vs_reset(
    pg_session: Session,
) -> None:
    """Trigger tg_password_reset_tokens_identifier_check allows unverified for invitations only."""
    repo = IdentityRepository(pg_session)
    user_a = repo.create_user()
    user_b = repo.create_user()

    verified_email_a = repo.add_identifier(
        user_a.id, IdentifierType.EMAIL, "reset.ver@unitecare.org", is_verified=True
    )
    unverified_email_a = repo.add_identifier(
        user_a.id, IdentifierType.EMAIL, "invite.unver@unitecare.org", is_verified=False
    )
    verified_phone_a = repo.add_identifier(
        user_a.id, IdentifierType.PHONE, "+919999988888", is_verified=True
    )

    verified_email_b = repo.add_identifier(
        user_b.id, IdentifierType.EMAIL, "other.ver@unitecare.org", is_verified=True
    )

    now = datetime.now(UTC)

    # 1. Reset token with verified email belonging to user -> SUCCEEDS
    valid_reset = PasswordResetToken(
        user_id=user_a.id,
        verified_identifier_id=verified_email_a.id,
        token_type="reset",
        token_hash="valid_reset_hash_pg",
        expires_at=now + timedelta(minutes=15),
    )
    pg_session.add(valid_reset)
    pg_session.flush()

    # 2. Invitation token with unverified email belonging to user -> SUCCEEDS
    valid_invite = PasswordResetToken(
        user_id=user_a.id,
        verified_identifier_id=unverified_email_a.id,
        token_type="invitation",
        token_hash="valid_invite_hash_pg",
        expires_at=now + timedelta(hours=48),
    )
    pg_session.add(valid_invite)
    pg_session.flush()

    # 3. Reset token with unverified email -> REJECTED BY TRIGGER
    bad_reset_unver = PasswordResetToken(
        user_id=user_a.id,
        verified_identifier_id=unverified_email_a.id,
        token_type="reset",
        token_hash="bad_reset_unver_hash_pg",
        expires_at=now + timedelta(minutes=15),
    )
    with (
        pytest.raises(DBAPIError, match="requires a verified email identifier"),
        pg_session.begin_nested(),
    ):
        pg_session.add(bad_reset_unver)
        pg_session.flush()

    # 4. Token referencing non-email identifier (phone) -> REJECTED BY TRIGGER
    phone_token = PasswordResetToken(
        user_id=user_a.id,
        verified_identifier_id=verified_phone_a.id,
        token_type="reset",
        token_hash="phone_token_hash_pg",
        expires_at=now + timedelta(minutes=15),
    )
    with (
        pytest.raises(DBAPIError, match="must be an email identifier"),
        pg_session.begin_nested(),
    ):
        pg_session.add(phone_token)
        pg_session.flush()

    # 5. Token referencing cross-user email -> REJECTED BY TRIGGER
    cross_user_token = PasswordResetToken(
        user_id=user_a.id,
        verified_identifier_id=verified_email_b.id,
        token_type="reset",
        token_hash="cross_user_token_hash_pg",
        expires_at=now + timedelta(minutes=15),
    )
    with (
        pytest.raises(DBAPIError, match="does not belong to user"),
        pg_session.begin_nested(),
    ):
        pg_session.add(cross_user_token)
        pg_session.flush()


# ==============================================================================
# Live PostgreSQL Composite Foreign Keys and Partial Indexes
# ==============================================================================


def test_postgresql_composite_foreign_key_and_partial_unique_index(
    pg_session: Session,
) -> None:
    """Test composite FKs and partial unique index on live PostgreSQL."""
    repo = IdentityRepository(pg_session)
    user_1 = repo.create_user()
    user_2 = repo.create_user()

    # 1. Partial Unique Index: Only one active MFA credential per user
    cred_1 = UserMfaCredential(
        user_id=user_1.id,
        mfa_type="totp",
        encrypted_secret="v1$secret_1",
        is_enabled=True,
    )
    pg_session.add(cred_1)
    pg_session.flush()

    # Adding a second active credential for user_1 violates uq_user_mfa_credentials_active_user
    dup_active_cred = UserMfaCredential(
        user_id=user_1.id,
        mfa_type="totp",
        encrypted_secret="v1$secret_2",
        is_enabled=True,
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(dup_active_cred)
        pg_session.flush()

    # 2. Revoking cred_1 allows a new active credential to be added
    cred_1.revoked_at = datetime.now(UTC)
    cred_1.revoked_reason = "factor_replaced"
    pg_session.flush()

    cred_2 = UserMfaCredential(
        user_id=user_1.id,
        mfa_type="totp",
        encrypted_secret="v1$secret_2",
        is_enabled=True,
    )
    pg_session.add(cred_2)
    pg_session.flush()  # Succeeds because cred_1 is revoked

    # 3. Composite Foreign Key on user_mfa_recovery_codes
    recovery_code = UserMfaRecoveryCode(
        user_id=user_1.id,
        mfa_credential_id=cred_2.id,
        code_hash="$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$valid_recovery_code_hash_pg",
    )
    pg_session.add(recovery_code)
    pg_session.flush()

    # Attempting to associate recovery code with user_2 while pointing to cred_2 (owned by user_1) fails composite FK
    bad_cross_recovery = UserMfaRecoveryCode(
        user_id=user_2.id,
        mfa_credential_id=cred_2.id,
        code_hash="$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$cross_recovery_code_hash_pg",
    )
    with pytest.raises(IntegrityError), pg_session.begin_nested():
        pg_session.add(bad_cross_recovery)
        pg_session.flush()


def test_postgresql_atomic_rate_limit_upsert(pg_session: Session) -> None:
    """PostgreSQL atomic upsert increments bucket counter and serializes updates."""
    bucket_key = "ip:192.168.1.100"
    window_start = datetime.now(UTC).replace(second=0, microsecond=0)

    upsert_sql = text(
        """
        INSERT INTO auth_rate_limit_buckets (bucket_key, window_start, attempt_count, updated_at)
        VALUES (:key, :w_start, 1, now())
        ON CONFLICT (bucket_key) DO UPDATE
        SET
            attempt_count = CASE
                WHEN auth_rate_limit_buckets.window_start = EXCLUDED.window_start
                THEN auth_rate_limit_buckets.attempt_count + 1
                ELSE 1
            END,
            window_start = EXCLUDED.window_start,
            updated_at = now()
        RETURNING attempt_count;
        """
    )

    # First attempt: returns 1
    count1 = pg_session.execute(
        upsert_sql, {"key": bucket_key, "w_start": window_start}
    ).scalar()
    assert count1 == 1

    # Second attempt in same window: returns 2
    count2 = pg_session.execute(
        upsert_sql, {"key": bucket_key, "w_start": window_start}
    ).scalar()
    assert count2 == 2

    # Third attempt: returns 3
    count3 = pg_session.execute(
        upsert_sql, {"key": bucket_key, "w_start": window_start}
    ).scalar()
    assert count3 == 3
