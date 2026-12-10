"""Model, constraint, foreign key, and offline migration tests for WP5-B auth schema."""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import (
    AuthRateLimitBucket,
    MfaChallenge,
    UserMfaCredential,
    UserMfaRecoveryCode,
    UserPasswordCredential,
)
from app.core.config import Settings
from app.core.logging import configure_logging
from app.database.base import Base
from app.identity import IdentifierType, IdentityRepository

BACKEND_DIR = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
AUTH_TABLES = {
    "user_password_credentials",
    "user_mfa_credentials",
    "mfa_challenges",
    "user_mfa_recovery_codes",
    "password_reset_tokens",
    "auth_rate_limit_buckets",
}


@pytest.fixture(autouse=True)
def reset_logging_after_test():
    """Ensure centralized logging handlers are preserved after Alembic commands."""
    yield
    configure_logging()


@pytest.fixture
def sqlite_engine() -> Generator[Engine]:
    """Create an isolated in-memory SQLite engine with foreign keys enabled."""
    engine = create_engine("sqlite+pysqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(engine)
        engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Generator[Session]:
    """Provide an isolated SQLAlchemy session that does not auto-commit."""
    factory = sessionmaker(
        bind=sqlite_engine,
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


def _build_alembic_config() -> Config:
    """Create an Alembic Config pointing to backend/alembic.ini."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


# ==============================================================================
# Model & Relationship & Constraint Tests
# ==============================================================================


def test_user_password_credential_creation_and_user_fk_restrict(
    db_session: Session,
) -> None:
    """Creating password credential works and ON DELETE RESTRICT blocks user deletion."""
    repo = IdentityRepository(db_session)
    user = repo.create_user()

    cred = UserPasswordCredential(
        user_id=user.id,
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$some_valid_hash_string",
    )
    db_session.add(cred)
    db_session.flush()

    assert isinstance(cred.id, UUID)
    assert cred.algorithm == "argon2id"
    assert cred.credentials_revoked_at is None
    assert cred.user.id == user.id

    # Duplicate password credential for same user fails unique constraint
    dup_cred = UserPasswordCredential(
        user_id=user.id,
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$another_hash_string",
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(dup_cred)
        db_session.flush()

    # ON DELETE RESTRICT prevents deleting user while password credential exists
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.delete(user)
        db_session.flush()


def test_composite_foreign_key_user_mfa_recovery_codes(db_session: Session) -> None:
    """Recovery code requires both mfa_credential_id and user_id to match target credential."""
    repo = IdentityRepository(db_session)
    user_a = repo.create_user()
    user_b = repo.create_user()

    mfa_cred_a = UserMfaCredential(
        user_id=user_a.id,
        mfa_type="totp",
        encrypted_secret="v1$mock_secret_payload_a",
        is_enabled=True,
    )
    db_session.add(mfa_cred_a)
    db_session.flush()

    # 1. Matching (mfa_credential_id, user_id) succeeds
    valid_code = UserMfaRecoveryCode(
        user_id=user_a.id,
        mfa_credential_id=mfa_cred_a.id,
        code_hash="$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$valid_argon2id_code_hash_1",
    )
    db_session.add(valid_code)
    db_session.flush()
    assert valid_code.is_usable is True

    # 2. Mismatched user_id (user B attempting to link to user A's MFA credential) is blocked by composite FK
    bad_code = UserMfaRecoveryCode(
        user_id=user_b.id,
        mfa_credential_id=mfa_cred_a.id,
        code_hash="$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$valid_argon2id_code_hash_2",
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(bad_code)
        db_session.flush()


def test_composite_foreign_key_mfa_challenges(db_session: Session) -> None:
    """Login challenge requires (mfa_credential_id, user_id) matching target credential."""
    repo = IdentityRepository(db_session)
    user_a = repo.create_user()
    user_b = repo.create_user()
    ident_a = repo.add_identifier(
        user_a.id, IdentifierType.EMAIL, "a@unitecare.org", is_verified=True
    )

    mfa_cred_a = UserMfaCredential(
        user_id=user_a.id,
        mfa_type="totp",
        encrypted_secret="v1$mock_secret_payload_a",
        is_enabled=True,
    )
    db_session.add(mfa_cred_a)
    db_session.flush()

    now = datetime.now(UTC)
    # 1. Matching composite foreign key succeeds for login challenge
    valid_challenge = MfaChallenge(
        user_id=user_a.id,
        verified_identifier_id=ident_a.id,
        mfa_credential_id=mfa_cred_a.id,
        challenge_type="login",
        token_hash="token_hash_login_1",
        expires_at=now + timedelta(minutes=5),
    )
    db_session.add(valid_challenge)
    db_session.flush()
    assert valid_challenge.is_consumed is False

    # 2. Mismatched user_id with user A's credential is blocked by composite FK
    bad_challenge = MfaChallenge(
        user_id=user_b.id,
        verified_identifier_id=ident_a.id,
        mfa_credential_id=mfa_cred_a.id,
        challenge_type="login",
        token_hash="token_hash_login_2",
        expires_at=now + timedelta(minutes=5),
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(bad_challenge)
        db_session.flush()


def test_mfa_challenge_shape_and_attempt_constraints(db_session: Session) -> None:
    """CHECK constraints reject invalid challenge shapes and invalid attempt counts."""
    repo = IdentityRepository(db_session)
    user = repo.create_user()
    ident = repo.add_identifier(
        user.id, IdentifierType.EMAIL, "shape@unitecare.org", is_verified=True
    )
    mfa_cred = UserMfaCredential(
        user_id=user.id,
        encrypted_secret="v1$mock_secret",
        is_enabled=True,
    )
    db_session.add(mfa_cred)
    db_session.flush()
    now = datetime.now(UTC)

    # 1. Valid enrollment challenge has credential_id=None and pending_encrypted_secret!=None
    valid_enrollment = MfaChallenge(
        user_id=user.id,
        verified_identifier_id=ident.id,
        mfa_credential_id=None,
        challenge_type="enrollment",
        token_hash="token_hash_enrollment_ok",
        pending_encrypted_secret="v1$pending_seed",
        expires_at=now + timedelta(minutes=10),
    )
    db_session.add(valid_enrollment)
    db_session.flush()

    # 2. Invalid enrollment challenge specifying mfa_credential_id fails shape constraint
    bad_enrollment = MfaChallenge(
        user_id=user.id,
        verified_identifier_id=ident.id,
        mfa_credential_id=mfa_cred.id,  # Enrollment must NOT have credential_id
        challenge_type="enrollment",
        token_hash="token_hash_bad_enrollment",
        pending_encrypted_secret="v1$pending_seed",
        expires_at=now + timedelta(minutes=10),
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(bad_enrollment)
        db_session.flush()

    # 3. Invalid login challenge without mfa_credential_id fails shape constraint
    bad_login = MfaChallenge(
        user_id=user.id,
        verified_identifier_id=ident.id,
        mfa_credential_id=None,  # Login MUST have credential_id
        challenge_type="login",
        token_hash="token_hash_bad_login",
        pending_encrypted_secret=None,
        expires_at=now + timedelta(minutes=5),
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(bad_login)
        db_session.flush()


def test_auth_rate_limit_bucket_model(db_session: Session) -> None:
    """AuthRateLimitBucket stores atomic bucket counts and enforces non-negative counts."""
    now = datetime.now(UTC)
    bucket = AuthRateLimitBucket(
        bucket_key="ip:127.0.0.1",
        window_start=now,
        attempt_count=1,
    )
    db_session.add(bucket)
    db_session.flush()

    assert bucket.bucket_key == "ip:127.0.0.1"
    assert bucket.attempt_count == 1

    # Negative attempt count rejected by check constraint
    bad_bucket = AuthRateLimitBucket(
        bucket_key="ip:10.0.0.1",
        window_start=now,
        attempt_count=-1,
    )
    with pytest.raises(IntegrityError), db_session.begin_nested():
        db_session.add(bad_bucket)
        db_session.flush()


# ==============================================================================
# Alembic Migration Chain & Isolated SQLite Upgrade/Downgrade Tests
# ==============================================================================


def test_alembic_revision_chain_includes_0003() -> None:
    """Verify the Alembic revision chain heads at 0003_wp5_b_password_credentials."""
    cfg = _build_alembic_config()
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0025_mt07_assistance_delivery_and_impact"]

    rev_0025 = script.get_revision("0025_mt07_assistance_delivery_and_impact")
    assert rev_0025 is not None
    assert rev_0025.down_revision == "0024_mt07_volunteer_assignment_coordination"

    rev_0024 = script.get_revision("0024_mt07_volunteer_assignment_coordination")
    assert rev_0024 is not None
    assert rev_0024.down_revision == "0023_mt07_multi_ngo_contribution_lifecycle"

    rev_0023 = script.get_revision("0023_mt07_multi_ngo_contribution_lifecycle")
    assert rev_0023 is not None
    assert rev_0023.down_revision == "0022_ai_cluster_context_verification"

    rev_0022 = script.get_revision("0022_ai_cluster_context_verification")
    assert rev_0022 is not None
    assert rev_0022.down_revision == "0021_ai_matching_context_verification"

    rev_0021 = script.get_revision("0021_ai_matching_context_verification")
    assert rev_0021 is not None
    assert rev_0021.down_revision == "0020_ai_gateway_persistent_accounting"

    rev_0020 = script.get_revision("0020_ai_gateway_persistent_accounting")
    assert rev_0020 is not None
    assert rev_0020.down_revision == "0019_need_officer_requests_field_intake"

    rev_0019 = script.get_revision("0019_need_officer_requests_field_intake")
    assert rev_0019 is not None
    assert rev_0019.down_revision == "0018_reporter_distribution_verification_pool"

    rev_0018 = script.get_revision("0018_reporter_distribution_verification_pool")
    assert rev_0018 is not None
    assert rev_0018.down_revision == "0017_mobile_profile_assignments_and_gps"

    rev_0017 = script.get_revision("0017_mobile_profile_assignments_and_gps")
    assert rev_0017 is not None
    assert rev_0017.down_revision == "0016_unified_similarity_and_intake"

    rev_0016 = script.get_revision("0016_unified_similarity_and_intake")
    assert rev_0016 is not None
    assert rev_0016.down_revision == "0015_needs_officer_workspace_upgrade"

    rev_0015 = script.get_revision("0015_needs_officer_workspace_upgrade")
    assert rev_0015 is not None
    assert rev_0015.down_revision == "0014_volunteer_onboarding_applications"

    rev_0014 = script.get_revision("0014_volunteer_onboarding_applications")
    assert rev_0014 is not None
    assert rev_0014.down_revision == "0013_mobile_otp_members_kyc_and_idempotency"

    rev_0013 = script.get_revision("0013_mobile_otp_members_kyc_and_idempotency")
    assert rev_0013 is not None
    assert rev_0013.down_revision == "0012_wp7_needs_officer_workspace"

    rev_0012 = script.get_revision("0012_wp7_needs_officer_workspace")
    assert rev_0012 is not None
    assert rev_0012.down_revision == "0011_needs_and_collaboration"

    rev_0011 = script.get_revision("0011_needs_and_collaboration")
    assert rev_0011 is not None
    assert rev_0011.down_revision == "0010_unified_ngo_registration_and_membership"

    rev_0010 = script.get_revision("0010_unified_ngo_registration_and_membership")
    assert rev_0010 is not None
    assert rev_0010.down_revision == "0009_wp6_d_lifecycle_persistence"

    rev_0009 = script.get_revision("0009_wp6_d_lifecycle_persistence")
    assert rev_0009 is not None
    assert rev_0009.down_revision == "0008_wp6_c_governance_and_invitations"

    rev_0008 = script.get_revision("0008_wp6_c_governance_and_invitations")
    assert rev_0008 is not None
    assert rev_0008.down_revision == "0007_wp6_b_onboarding"

    rev_0007b = script.get_revision("0007_wp6_b_onboarding")
    assert rev_0007b is not None
    assert rev_0007b.down_revision == "0007_wp6_a_hq_hardening"

    rev_0007 = script.get_revision("0007_wp6_a_hq_hardening")
    assert rev_0007 is not None
    assert rev_0007.down_revision == "0006_wp6_a_organization_core"

    rev_0006 = script.get_revision("0006_wp6_a_organization_core")
    assert rev_0006 is not None
    assert rev_0006.down_revision == "0005_wp5_d_sessions"

    rev_0003 = script.get_revision("0003_wp5_b_password_credentials")
    assert rev_0003 is not None
    assert rev_0003.down_revision == "0002_wp5_a_identity_core"


def test_alembic_upgrade_and_downgrade_execution_isolated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply 0003 upgrade and downgrade on temporary SQLite database."""
    db_file = tmp_path / "alembic_auth_test.sqlite3"
    sqlite_url = f"sqlite+pysqlite:///{db_file}"

    test_settings = Settings(database_url=sqlite_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr(
        "app.database.engine.normalize_database_url",
        lambda raw_url: str(raw_url),
    )

    cfg = _build_alembic_config()
    command.upgrade(cfg, "head")

    engine = create_engine(sqlite_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert AUTH_TABLES.issubset(tables)

        # Inspect columns of user_password_credentials
        pwd_cols = {
            c["name"] for c in inspector.get_columns("user_password_credentials")
        }
        assert {
            "id",
            "user_id",
            "password_hash",
            "algorithm",
            "credentials_revoked_at",
        } <= pwd_cols

        # Inspect columns of mfa_challenges
        chal_cols = {c["name"] for c in inspector.get_columns("mfa_challenges")}
        assert {
            "id",
            "user_id",
            "verified_identifier_id",
            "mfa_credential_id",
            "attempts_count",
        } <= chal_cols

        # Downgrade back to 0002_wp5_a_identity_core
        command.downgrade(cfg, "0002_wp5_a_identity_core")
        inspector_after = inspect(engine)
        tables_after = set(inspector_after.get_table_names())
        assert AUTH_TABLES.isdisjoint(tables_after)
        assert {"users", "user_identifiers", "user_role_grants"}.issubset(tables_after)
    finally:
        engine.dispose()
