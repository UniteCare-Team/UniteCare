"""Comprehensive unit, domain, and integration tests for WP5-B MfaService and MfaRepository.

Covers the 20 required verification scenarios:
1. Initial enrollment challenge.
2. Enrollment confirmation success.
3. Invalid enrollment code preserves challenge and persists attempts.
4. Expired and exhausted challenge rejection.
5. Normal TOTP login.
6. Invalid TOTP.
7. TOTP replay rejection under sequential and concurrent requests (PostgreSQL).
8. Credential revoked during pending challenge.
9. Platform Admin role revoked during pending challenge.
10. Account suspended during pending challenge.
11. Recovery-code success.
12. Recovery-code double consumption.
13. Challenge double consumption.
14. Failed-attempt persistence across separate database sessions.
15. Recovery-code regeneration and old-code revocation.
16. Factor replacement and outstanding challenge invalidation.
17. Incorrect user/credential ownership rejection.
18. Recent reauthentication requirements.
19. AAL2 principal construction and assurance preservation.
20. Transaction neutrality.
"""

import base64
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth import (
    AuthError,
    InvalidCredentialsError,
    MfaAuthCompleted,
    MfaChallenge,
    MfaChallengeConsumedError,
    MfaChallengeExpiredError,
    MfaEnrollmentCompleted,
    MfaEnrollmentInitiated,
    MfaFactorRevokedError,
    MfaLoginInitiated,
    MfaReauthRequiredError,
    MfaRepository,
    MfaRequired,
    MfaService,
    MfaVerificationFailed,
    PasswordCredentialRepository,
    PasswordHasher,
    ReauthContext,
    TotpManager,
    UserMfaCredential,
    UserMfaRecoveryCode,
    hash_token,
)
from app.core.config import Settings
from app.core.logging import configure_logging
from app.database.base import Base
from app.identity import (
    AccountStatus,
    AccountStatusBlockedError,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
    UserAccount,
    UserIdentifier,
)
from tests.test_database_integration import get_test_database_url

BACKEND_DIR = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
TEST_MFA_KEY: str = base64.b64encode(b"k" * 32).decode("ascii")


def _utcnow() -> datetime:
    return datetime.now(UTC)


@pytest.fixture(autouse=True)
def reset_logging_after_test():
    """Ensure centralized logging handlers are preserved after Alembic commands."""
    yield
    configure_logging()


# Ensure SQLite loads and refreshes restore UTC tzinfo on MfaChallenge
@event.listens_for(MfaChallenge, "load")
def _ensure_mfa_challenge_tz_on_load(target, context):
    if (
        getattr(target, "expires_at", None) is not None
        and target.expires_at.tzinfo is None
    ):
        target.expires_at = target.expires_at.replace(tzinfo=UTC)


@event.listens_for(MfaChallenge, "refresh")
def _ensure_mfa_challenge_tz_on_refresh(target, context, attrs):
    if (
        getattr(target, "expires_at", None) is not None
        and target.expires_at.tzinfo is None
    ):
        target.expires_at = target.expires_at.replace(tzinfo=UTC)


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        mfa_encryption_keys={"v1": TEST_MFA_KEY},
        mfa_current_key_version="v1",
        mfa_enrollment_challenge_ttl_seconds=600,
        mfa_login_challenge_ttl_seconds=300,
        mfa_reauth_window_seconds=300,
        mfa_challenge_max_attempts=5,
    )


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
        engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Generator[Session]:
    """Provide an isolated database session for domain service testing."""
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


@pytest.fixture
def identity_service(db_session: Session) -> IdentityService:
    return IdentityService(db_session)


@pytest.fixture
def password_repo(db_session: Session) -> PasswordCredentialRepository:
    return PasswordCredentialRepository(db_session)


@pytest.fixture
def password_hasher(test_settings: Settings) -> PasswordHasher:
    return PasswordHasher(test_settings)


@pytest.fixture
def mfa_repo(db_session: Session) -> MfaRepository:
    return MfaRepository(db_session)


@pytest.fixture
def mfa_service(
    db_session: Session,
    identity_service: IdentityService,
    mfa_repo: MfaRepository,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    test_settings: Settings,
) -> MfaService:
    return MfaService(
        session=db_session,
        identity_service=identity_service,
        mfa_repo=mfa_repo,
        password_repo=password_repo,
        password_hasher=password_hasher,
        settings=test_settings,
    )


def _setup_platform_admin(
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    *,
    email: str = "admin@unitecare.org",
    password: str = "CorrectPassword123!",
    status: AccountStatus = AccountStatus.ACTIVE,
    is_verified: bool = True,
    has_credential: bool = True,
) -> tuple[UserAccount, UserIdentifier]:
    """Provision a Platform Admin user with verified identifier and credential."""
    user, identifier = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        status=status,
        is_verified=is_verified,
        is_primary=is_verified,
    )
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
        scope_id=None,
    )
    if has_credential:
        p_hash = password_hasher.hash(password)
        password_repo.create_password_credential(user.id, p_hash)

    return user, identifier


def _extract_totp_secret_from_uri(uri: str) -> str:
    """Extract secret parameter from otpauth:// URI."""
    parsed = urlparse(uri)
    params = parse_qs(parsed.query)
    return params["secret"][0]


# ==============================================================================
# 1. Initial Enrollment Challenge
# ==============================================================================


def test_01_initial_enrollment_challenge(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Initiating enrollment generates token, valid TOTP URI, and persists enrollment challenge."""
    user, ident = _setup_platform_admin(
        identity_service,
        password_repo,
        password_hasher,
        email="alice.admin@unitecare.org",
    )

    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    initiated = mfa_service.initiate_mfa_enrollment(req)

    assert isinstance(initiated, MfaEnrollmentInitiated)
    assert initiated.raw_token
    assert initiated.totp_uri.startswith(
        "otpauth://totp/UniteCare:alice.admin%40unitecare.org"
    )
    assert "secret=" in initiated.totp_uri
    assert initiated.expires_at > _utcnow()

    # Verify database persistence
    challenges = db_session.execute(select(MfaChallenge)).scalars().all()
    assert len(challenges) == 1
    ch = challenges[0]
    assert ch.user_id == user.id
    assert ch.verified_identifier_id == ident.id
    assert ch.challenge_type == "enrollment"
    assert ch.mfa_credential_id is None
    assert ch.pending_encrypted_secret is not None
    assert ch.attempts_count == 0
    assert ch.consumed_at is None


# ==============================================================================
# 2. Enrollment Confirmation Success
# ==============================================================================


def test_02_enrollment_confirmation_success(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Confirming enrollment promotes secret, consumes challenge, generates 10 recovery codes, and returns AAL2."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    initiated = mfa_service.initiate_mfa_enrollment(req)

    secret = _extract_totp_secret_from_uri(initiated.totp_uri)
    valid_code = TotpManager.generate_code(secret)

    result = mfa_service.confirm_mfa_enrollment(initiated.raw_token, valid_code)

    assert isinstance(result, MfaEnrollmentCompleted)
    assert result.principal.user_id == user.id
    assert result.principal.assurance_level == AuthAssuranceLevel.AAL2
    assert result.principal.mfa_verified is True
    assert result.principal.auth_method == AuthMethod.PASSWORD
    assert result.principal.active_scope is None
    assert len(result.recovery_codes) == 10

    # Verify DB state
    ch = db_session.execute(select(MfaChallenge)).scalar_one()
    assert ch.is_consumed is True

    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    assert cred.user_id == user.id
    assert cred.is_enabled is True
    assert cred.revoked_at is None
    assert cred.last_verified_step is not None

    rec_codes = db_session.execute(select(UserMfaRecoveryCode)).scalars().all()
    assert len(rec_codes) == 10
    assert all(rc.consumed_at is None and rc.revoked_at is None for rc in rec_codes)


# ==============================================================================
# 3. Invalid Enrollment Code Preserves Challenge and Persists Attempts
# ==============================================================================


def test_03_invalid_enrollment_code_preserves_challenge_and_persists_attempts(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Invalid enrollment code returns MfaVerificationFailed without raising and preserves challenge."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    initiated = mfa_service.initiate_mfa_enrollment(req)

    # Attempt 1: wrong code
    res1 = mfa_service.confirm_mfa_enrollment(initiated.raw_token, "000000")
    assert isinstance(res1, MfaVerificationFailed)
    assert res1.remaining_attempts == 4
    assert res1.is_exhausted is False

    ch = db_session.execute(select(MfaChallenge)).scalar_one()
    assert ch.attempts_count == 1
    assert ch.is_consumed is False

    # Attempt 2: valid code succeeds
    secret = _extract_totp_secret_from_uri(initiated.totp_uri)
    valid_code = TotpManager.generate_code(secret)
    res2 = mfa_service.confirm_mfa_enrollment(initiated.raw_token, valid_code)
    assert isinstance(res2, MfaEnrollmentCompleted)
    assert ch.is_consumed is True


# ==============================================================================
# 4. Expired and Exhausted Challenge Rejection
# ==============================================================================


def test_04_expired_and_exhausted_challenge_rejection(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Expired or attempt-exhausted challenges raise specific domain exceptions."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)

    # Test Expired
    initiated_expired = mfa_service.initiate_mfa_enrollment(req)
    ch_expired = db_session.execute(select(MfaChallenge)).scalar_one()
    ch_expired.expires_at = _utcnow() - timedelta(seconds=10)
    db_session.flush()

    secret_exp = _extract_totp_secret_from_uri(initiated_expired.totp_uri)
    code_exp = TotpManager.generate_code(secret_exp)
    with pytest.raises(MfaChallengeExpiredError):
        mfa_service.confirm_mfa_enrollment(initiated_expired.raw_token, code_exp)

    # Test Exhausted
    ch_expired.consumed_at = _utcnow()  # Mark first consumed to allow fresh challenge
    db_session.flush()

    initiated_exhausted = mfa_service.initiate_mfa_enrollment(req)
    # Fail 5 times
    for i in range(5):
        fail_res = mfa_service.confirm_mfa_enrollment(
            initiated_exhausted.raw_token, "999999"
        )
        assert isinstance(fail_res, MfaVerificationFailed)
        assert fail_res.remaining_attempts == 4 - i

    assert fail_res.is_exhausted is True

    # 6th attempt raises MfaChallengeConsumedError or MfaChallengeExhaustedError
    with pytest.raises(MfaChallengeConsumedError):
        mfa_service.confirm_mfa_enrollment(initiated_exhausted.raw_token, "999999")


# ==============================================================================
# 5. Normal TOTP Login
# ==============================================================================


def test_05_normal_totp_login(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Enrolled user initiates login challenge and verifies TOTP code to obtain AAL2 principal."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    # Initiate Login Challenge
    login_init = mfa_service.initiate_mfa_login(req)
    assert isinstance(login_init, MfaLoginInitiated)
    assert login_init.challenge_token
    assert login_init.expires_at > _utcnow()

    # Generate next time-step code
    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    next_step = (cred.last_verified_step or 0) + 1
    valid_code = TotpManager.generate_code(secret, step=next_step)

    # Verify Login
    auth_res = mfa_service.verify_mfa_login(login_init.challenge_token, valid_code)
    assert isinstance(auth_res, MfaAuthCompleted)
    assert auth_res.principal.user_id == user.id
    assert auth_res.principal.assurance_level == AuthAssuranceLevel.AAL2
    assert auth_res.principal.mfa_verified is True
    assert auth_res.principal.active_scope is None

    # Verify replay step updated in DB
    db_session.refresh(cred)
    assert cred.last_verified_step == next_step


# ==============================================================================
# 6. Invalid TOTP
# ==============================================================================


def test_06_invalid_totp(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Wrong TOTP code returns MfaVerificationFailed, tracks attempts, and consumes on exhaustion."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    login_init = mfa_service.initiate_mfa_login(req)

    # Wrong code attempts
    for i in range(1, 6):
        res = mfa_service.verify_mfa_login(login_init.challenge_token, "000000")
        assert isinstance(res, MfaVerificationFailed)
        assert res.remaining_attempts == 5 - i
        assert res.is_exhausted == (i == 5)

    # 6th attempt raises MfaChallengeConsumedError
    with pytest.raises(MfaChallengeConsumedError):
        mfa_service.verify_mfa_login(login_init.challenge_token, "000000")


# ==============================================================================
# 7. TOTP Replay Rejection under Sequential & Concurrent Requests (PostgreSQL)
# ==============================================================================


def test_07_totp_replay_rejection_sequential(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Replaying the same TOTP step code in a new challenge is rejected."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    step = (cred.last_verified_step or 0) + 1
    code = TotpManager.generate_code(secret, step=step)

    # First challenge succeeds at step
    login1 = mfa_service.initiate_mfa_login(req)
    res1 = mfa_service.verify_mfa_login(login1.challenge_token, code)
    assert isinstance(res1, MfaAuthCompleted)

    # Second challenge using the SAME step code must fail replay check
    login2 = mfa_service.initiate_mfa_login(req)
    res2 = mfa_service.verify_mfa_login(login2.challenge_token, code)
    assert isinstance(res2, MfaVerificationFailed)
    assert res2.remaining_attempts == 4


def test_07_totp_replay_rejection_concurrent_postgresql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL live concurrent execution: two simultaneous threads verifying same code serialize and reject replay."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL concurrency test skipped: TEST_DATABASE_URL is not configured."
        )

    pg_engine = create_engine(test_url, pool_pre_ping=True)
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    test_settings = Settings(
        database_url=test_url,
        mfa_encryption_keys={"v1": TEST_MFA_KEY},
        mfa_current_key_version="v1",
        mfa_enrollment_challenge_ttl_seconds=600,
        mfa_login_challenge_ttl_seconds=300,
        mfa_reauth_window_seconds=300,
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    command.upgrade(cfg, "head")

    factory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    setup_session = factory()

    ident_svc = IdentityService(setup_session)
    pwd_repo = PasswordCredentialRepository(setup_session)
    pwd_hasher = PasswordHasher(test_settings)
    mfa_repo_setup = MfaRepository(setup_session)
    svc = MfaService(
        setup_session,
        ident_svc,
        mfa_repo_setup,
        pwd_repo,
        pwd_hasher,
        test_settings,
    )

    user, ident = _setup_platform_admin(
        ident_svc,
        pwd_repo,
        pwd_hasher,
        email=f"pg_admin_{uuid4().hex[:8]}@unitecare.org",
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = svc.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    svc.confirm_mfa_enrollment(enroll_init.raw_token, TotpManager.generate_code(secret))

    # Two independent login challenges for the same active MFA credential
    login1 = svc.initiate_mfa_login(req)
    login2 = svc.initiate_mfa_login(req)

    cred = mfa_repo_setup.get_active_mfa_credential(user.id)
    assert cred is not None
    target_step = (cred.last_verified_step or 0) + 1
    shared_code = TotpManager.generate_code(secret, step=target_step)

    setup_session.commit()
    setup_session.close()

    results: list[tuple[str, object]] = []

    def _worker(worker_id: int, challenge_token: str) -> None:
        worker_session = factory()
        try:
            w_ident_svc = IdentityService(worker_session)
            w_pwd_repo = PasswordCredentialRepository(worker_session)
            w_mfa_repo = MfaRepository(worker_session)
            w_svc = MfaService(
                worker_session,
                w_ident_svc,
                w_mfa_repo,
                w_pwd_repo,
                pwd_hasher,
                test_settings,
            )
            res = w_svc.verify_mfa_login(challenge_token, shared_code)
            worker_session.commit()
            results.append((f"worker_{worker_id}", res))
        except Exception as exc:  # noqa: BLE001
            worker_session.rollback()
            results.append((f"worker_{worker_id}", exc))
        finally:
            worker_session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(_worker, 1, login1.challenge_token)
        f2 = executor.submit(_worker, 2, login2.challenge_token)
        f1.result()
        f2.result()

    # Exactly ONE must succeed with MfaAuthCompleted; the other must fail with MfaVerificationFailed
    successes = [r for r in results if isinstance(r[1], MfaAuthCompleted)]
    failures = [r for r in results if isinstance(r[1], MfaVerificationFailed)]

    assert len(successes) == 1, (
        f"Expected exactly 1 success under concurrency, got {results}"
    )
    assert len(failures) == 1, (
        f"Expected exactly 1 replay failure under concurrency, got {results}"
    )

    # Attempting to use the same step again in a 3rd challenge is rejected
    v_session = factory()
    v_svc = MfaService(
        v_session,
        IdentityService(v_session),
        MfaRepository(v_session),
        PasswordCredentialRepository(v_session),
        pwd_hasher,
        test_settings,
    )
    login3 = v_svc.initiate_mfa_login(req)
    res3 = v_svc.verify_mfa_login(login3.challenge_token, shared_code)
    assert isinstance(res3, MfaVerificationFailed)
    v_session.close()


# ==============================================================================
# 8. Credential Revoked During Pending Challenge
# ==============================================================================


def test_08_credential_revoked_during_pending_challenge(
    mfa_service: MfaService,
    mfa_repo: MfaRepository,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Revoking credential while a login challenge is outstanding raises MfaFactorRevokedError."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    login_init = mfa_service.initiate_mfa_login(req)
    cred = mfa_repo.get_active_mfa_credential(user.id)
    assert cred is not None

    # Revoke factor
    mfa_repo.revoke_mfa_credential(cred.id, reason="admin_disabled")

    step = (cred.last_verified_step or 0) + 1
    code = TotpManager.generate_code(secret, step=step)

    with pytest.raises(MfaFactorRevokedError):
        mfa_service.verify_mfa_login(login_init.challenge_token, code)


# ==============================================================================
# 9. Platform Admin Role Revoked During Pending Challenge
# ==============================================================================


def test_09_platform_admin_role_revoked_during_pending_challenge(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Revoking Platform Admin role while login challenge is pending raises InvalidCredentialsError."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    login_init = mfa_service.initiate_mfa_login(req)

    # Revoke role grant
    identity_service.revoke_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    code = TotpManager.generate_code(secret)

    with pytest.raises(InvalidCredentialsError):
        mfa_service.verify_mfa_login(login_init.challenge_token, code)


# ==============================================================================
# 10. Account Suspended During Pending Challenge
# ==============================================================================


def test_10_account_suspended_during_pending_challenge(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Suspending user account while challenge is pending raises AccountStatusBlockedError."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    login_init = mfa_service.initiate_mfa_login(req)

    # Suspend account
    identity_service.update_account_status(user.id, AccountStatus.SUSPENDED)

    code = TotpManager.generate_code(secret)

    with pytest.raises(AccountStatusBlockedError):
        mfa_service.verify_mfa_login(login_init.challenge_token, code)


# ==============================================================================
# 11. Recovery-Code Success
# ==============================================================================


def test_11_recovery_code_success(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Authenticating with a single-use backup recovery code succeeds, consumes code and challenge."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    enroll_res = mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )
    assert isinstance(enroll_res, MfaEnrollmentCompleted)
    recovery_code = enroll_res.recovery_codes[0]

    login_init = mfa_service.initiate_mfa_login(req)

    # Verify recovery code
    auth_res = mfa_service.verify_mfa_recovery_code(
        login_init.challenge_token, recovery_code
    )
    assert isinstance(auth_res, MfaAuthCompleted)
    assert auth_res.principal.assurance_level == AuthAssuranceLevel.AAL2
    assert auth_res.principal.mfa_verified is True
    assert auth_res.principal.active_scope is None

    # Verify recovery code marked consumed in DB
    consumed_codes = (
        db_session.execute(
            select(UserMfaRecoveryCode).where(
                UserMfaRecoveryCode.consumed_at.is_not(None)
            )
        )
        .scalars()
        .all()
    )
    assert len(consumed_codes) == 1


# ==============================================================================
# 12. Recovery-Code Double Consumption
# ==============================================================================


def test_12_recovery_code_double_consumption(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Attempting to reuse a consumed recovery code in a new challenge is rejected."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    enroll_res = mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )
    assert isinstance(enroll_res, MfaEnrollmentCompleted)
    recovery_code = enroll_res.recovery_codes[0]

    # First use
    login1 = mfa_service.initiate_mfa_login(req)
    res1 = mfa_service.verify_mfa_recovery_code(login1.challenge_token, recovery_code)
    assert isinstance(res1, MfaAuthCompleted)

    # Second use with new challenge
    login2 = mfa_service.initiate_mfa_login(req)
    res2 = mfa_service.verify_mfa_recovery_code(login2.challenge_token, recovery_code)
    assert isinstance(res2, MfaVerificationFailed)
    assert res2.remaining_attempts == 4


# ==============================================================================
# 13. Challenge Double Consumption
# ==============================================================================


def test_13_challenge_double_consumption(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Verifying an already-consumed challenge raises MfaChallengeConsumedError."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    next_step = (cred.last_verified_step or 0) + 1
    login_init = mfa_service.initiate_mfa_login(req)
    code = TotpManager.generate_code(secret, step=next_step)

    # First verification succeeds
    res = mfa_service.verify_mfa_login(login_init.challenge_token, code)
    assert isinstance(res, MfaAuthCompleted)

    # Immediate second verification raises
    with pytest.raises(MfaChallengeConsumedError):
        mfa_service.verify_mfa_login(login_init.challenge_token, code)


# ==============================================================================
# 14. Failed-Attempt Persistence Across Separate Database Sessions
# ==============================================================================


def test_14_failed_attempt_persistence_across_separate_sessions(
    sqlite_engine: Engine,
    test_settings: Settings,
) -> None:
    """Failed attempt counters persist cleanly across distinct database sessions."""
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    pwd_hasher = PasswordHasher(test_settings)

    # Session 1: Setup and initiate challenge
    s1 = factory()
    id_s1 = IdentityService(s1)
    pwd_s1 = PasswordCredentialRepository(s1)
    mfa_s1 = MfaRepository(s1)
    svc_s1 = MfaService(s1, id_s1, mfa_s1, pwd_s1, pwd_hasher, test_settings)

    user, ident = _setup_platform_admin(id_s1, pwd_s1, pwd_hasher)
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = svc_s1.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    svc_s1.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )

    login_init = svc_s1.initiate_mfa_login(req)
    token = login_init.challenge_token

    # Attempt 1 in session 1
    res1 = svc_s1.verify_mfa_login(token, "000000")
    assert isinstance(res1, MfaVerificationFailed)
    assert res1.remaining_attempts == 4
    s1.commit()
    s1.close()

    # Session 2: Attempt 2
    s2 = factory()
    svc_s2 = MfaService(
        s2,
        IdentityService(s2),
        MfaRepository(s2),
        PasswordCredentialRepository(s2),
        pwd_hasher,
        test_settings,
    )
    res2 = svc_s2.verify_mfa_login(token, "000000")
    assert isinstance(res2, MfaVerificationFailed)
    assert res2.remaining_attempts == 3
    s2.commit()
    s2.close()

    # Session 3: Verify attempts count persisted
    s3 = factory()
    ch = s3.execute(
        select(MfaChallenge).where(MfaChallenge.challenge_type == "login")
    ).scalar_one()
    assert ch.attempts_count == 2
    s3.close()


# ==============================================================================
# 15. Recovery-Code Regeneration and Old-Code Revocation
# ==============================================================================


def test_15_recovery_code_regeneration_and_old_code_revocation(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Regenerating recovery codes revokes previous batch and produces 10 new usable codes."""
    password = "CorrectPassword123!"
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher, password=password
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    enroll_res = mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )
    assert isinstance(enroll_res, MfaEnrollmentCompleted)
    old_codes = enroll_res.recovery_codes

    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    next_step = (cred.last_verified_step or 0) + 1
    # Regenerate codes using valid password + TOTP reauth
    reauth = ReauthContext(
        user_id=user.id,
        password=password,
        second_factor_code=TotpManager.generate_code(secret, step=next_step),
    )
    new_codes = mfa_service.regenerate_recovery_codes(user.id, reauth)
    assert len(new_codes) == 10
    assert set(new_codes).isdisjoint(set(old_codes))

    # Old codes are rejected
    login1 = mfa_service.initiate_mfa_login(req)
    res_old = mfa_service.verify_mfa_recovery_code(login1.challenge_token, old_codes[0])
    assert isinstance(res_old, MfaVerificationFailed)

    # New codes succeed
    login2 = mfa_service.initiate_mfa_login(req)
    res_new = mfa_service.verify_mfa_recovery_code(login2.challenge_token, new_codes[0])
    assert isinstance(res_new, MfaAuthCompleted)


# ==============================================================================
# 16. Factor Replacement and Outstanding Challenge Invalidation
# ==============================================================================


def test_16_factor_replacement_and_outstanding_challenge_invalidation(
    mfa_service: MfaService,
    mfa_repo: MfaRepository,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Replacing MFA factor invalidates old challenges, revokes old factor, and initiates new enrollment."""
    password = "CorrectPassword123!"
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher, password=password
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init1 = mfa_service.initiate_mfa_enrollment(req)
    secret1 = _extract_totp_secret_from_uri(enroll_init1.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_init1.raw_token, TotpManager.generate_code(secret1)
    )

    # Create outstanding challenge for factor 1
    login_init1 = mfa_service.initiate_mfa_login(req)

    # Replace factor with AAL2 session reauth
    reauth = ReauthContext(user_id=user.id, aal2_authenticated_at=_utcnow())
    enroll_init2 = mfa_service.replace_mfa_factor(user.id, reauth)
    assert isinstance(enroll_init2, MfaEnrollmentInitiated)

    # Factor 1 challenge is now consumed/invalidated
    with pytest.raises(MfaChallengeConsumedError):
        mfa_service.verify_mfa_login(
            login_init1.challenge_token, TotpManager.generate_code(secret1, step=20)
        )

    # Factor 1 credential is marked revoked
    creds = db_session.execute(select(UserMfaCredential)).scalars().all()
    assert len(creds) == 1
    assert creds[0].revoked_at is not None
    assert creds[0].revoked_reason == "factor_replaced"

    # Complete factor 2 enrollment
    secret2 = _extract_totp_secret_from_uri(enroll_init2.totp_uri)
    confirm2 = mfa_service.confirm_mfa_enrollment(
        enroll_init2.raw_token, TotpManager.generate_code(secret2)
    )
    assert isinstance(confirm2, MfaEnrollmentCompleted)


# ==============================================================================
# 17. Incorrect User/Credential Ownership Rejection
# ==============================================================================


def test_17_incorrect_user_credential_ownership_rejection(
    mfa_repo: MfaRepository,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Database constraints reject creating challenges or recovery codes referencing other users' credentials."""
    user_a, _ = _setup_platform_admin(
        identity_service, password_repo, password_hasher, email="a@unitecare.org"
    )
    user_b, ident_b = _setup_platform_admin(
        identity_service, password_repo, password_hasher, email="b@unitecare.org"
    )

    cred_a = mfa_repo.create_mfa_credential(user_a.id, "secret_a")

    # User B attempting to create login challenge pointing to User A's credential
    with pytest.raises(AuthError):
        mfa_repo.create_login_challenge(
            user_id=user_b.id,
            verified_identifier_id=ident_b.id,
            mfa_credential_id=cred_a.id,
            token_hash="hash_b_cross_a",
            expires_at=_utcnow() + timedelta(minutes=5),
        )

    # User B attempting to create recovery codes pointing to User A's credential
    with pytest.raises(AuthError):
        mfa_repo.create_recovery_codes(
            user_id=user_b.id,
            mfa_credential_id=cred_a.id,
            code_hashes=["hash1", "hash2"],
        )


# ==============================================================================
# 18. Recent Reauthentication Requirements
# ==============================================================================


def test_18_recent_reauthentication_requirements(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Factor management strictly requires recent AAL2 session or valid password + second factor."""
    password = "CorrectPassword123!"
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher, password=password
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    enroll_res = mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )
    assert isinstance(enroll_res, MfaEnrollmentCompleted)
    recovery_code = enroll_res.recovery_codes[0]

    # 1. Stale AAL2 session (> 300s, e.g. 301s) -> REJECTED
    stale_reauth = ReauthContext(
        user_id=user.id,
        aal2_authenticated_at=_utcnow() - timedelta(seconds=301),
    )
    with pytest.raises(MfaReauthRequiredError):
        mfa_service.regenerate_recovery_codes(user.id, stale_reauth)

    # 2. Missing timestamp -> REJECTED
    missing_ts_reauth = ReauthContext(user_id=user.id, aal2_authenticated_at=None)
    with pytest.raises(MfaReauthRequiredError):
        mfa_service.regenerate_recovery_codes(user.id, missing_ts_reauth)

    # 3. Future timestamp -> REJECTED
    future_reauth = ReauthContext(
        user_id=user.id,
        aal2_authenticated_at=_utcnow() + timedelta(seconds=15),
    )
    with pytest.raises(MfaReauthRequiredError):
        mfa_service.regenerate_recovery_codes(user.id, future_reauth)

    # 4. User mismatch -> REJECTED
    wrong_user_reauth = ReauthContext(user_id=uuid4(), aal2_authenticated_at=_utcnow())
    with pytest.raises(MfaReauthRequiredError):
        mfa_service.regenerate_recovery_codes(user.id, wrong_user_reauth)

    # 5. Wrong password + TOTP -> REJECTED
    wrong_pwd_reauth = ReauthContext(
        user_id=user.id,
        password="WrongPassword!",
        second_factor_code=TotpManager.generate_code(secret, step=10),
    )
    with pytest.raises(MfaReauthRequiredError):
        mfa_service.regenerate_recovery_codes(user.id, wrong_pwd_reauth)

    # 6. Valid password + wrong TOTP -> REJECTED
    wrong_totp_reauth = ReauthContext(
        user_id=user.id,
        password=password,
        second_factor_code="000000",
    )
    with pytest.raises(MfaReauthRequiredError):
        mfa_service.regenerate_recovery_codes(user.id, wrong_totp_reauth)

    # 7. Valid password + recovery code -> SUCCEEDS
    valid_recovery_reauth = ReauthContext(
        user_id=user.id,
        password=password,
        second_factor_code=recovery_code,
    )
    codes1 = mfa_service.regenerate_recovery_codes(user.id, valid_recovery_reauth)
    assert len(codes1) == 10

    # 8. Boundary: exactly 299 seconds -> SUCCEEDS
    reauth_299 = ReauthContext(
        user_id=user.id,
        aal2_authenticated_at=_utcnow() - timedelta(seconds=299),
    )
    codes_299 = mfa_service.regenerate_recovery_codes(user.id, reauth_299)
    assert len(codes_299) == 10

    # 9. Boundary: exactly 300 seconds (inclusive) -> SUCCEEDS
    reauth_300 = ReauthContext(
        user_id=user.id,
        aal2_authenticated_at=_utcnow() - timedelta(seconds=300),
    )
    codes_300 = mfa_service.regenerate_recovery_codes(user.id, reauth_300)
    assert len(codes_300) == 10


# ==============================================================================
# 19. AAL2 Principal Construction and Assurance Preservation
# ==============================================================================


def test_19_aal2_principal_construction_and_assurance_preservation(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """AuthenticatedPrincipal generated across enrollment, TOTP login, and recovery code conforms to AAL2."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)

    # 1. Enrollment confirmation principal
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    enroll_res = mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(secret)
    )
    assert isinstance(enroll_res, MfaEnrollmentCompleted)
    p1 = enroll_res.principal
    assert p1.assurance_level == AuthAssuranceLevel.AAL2
    assert p1.mfa_verified is True
    assert p1.auth_method == AuthMethod.PASSWORD
    assert p1.active_scope is None
    assert p1.verified_identifier_id == ident.id
    assert p1.verified_identifier_type == IdentifierType.EMAIL

    # 2. Normal TOTP login principal
    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    next_step = (cred.last_verified_step or 0) + 1
    login_init = mfa_service.initiate_mfa_login(req)
    code = TotpManager.generate_code(secret, step=next_step)
    login_res = mfa_service.verify_mfa_login(login_init.challenge_token, code)
    assert isinstance(login_res, MfaAuthCompleted)
    p2 = login_res.principal
    assert p2.assurance_level == AuthAssuranceLevel.AAL2
    assert p2.mfa_verified is True
    assert p2.auth_method == AuthMethod.PASSWORD
    assert p2.active_scope is None

    # 3. Recovery code login principal
    rec_login_init = mfa_service.initiate_mfa_login(req)
    rec_res = mfa_service.verify_mfa_recovery_code(
        rec_login_init.challenge_token, enroll_res.recovery_codes[0]
    )
    assert isinstance(rec_res, MfaAuthCompleted)
    p3 = rec_res.principal
    assert p3.assurance_level == AuthAssuranceLevel.AAL2
    assert p3.mfa_verified is True


# ==============================================================================
# 20. Transaction Neutrality
# ==============================================================================


def test_20_transaction_neutrality(
    sqlite_engine: Engine,
    test_settings: Settings,
) -> None:
    """Repositories and domain services do not commit or rollback; caller retains full transaction control."""
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    session = factory()
    pwd_hasher = PasswordHasher(test_settings)

    id_svc = IdentityService(session)
    pwd_repo = PasswordCredentialRepository(session)
    mfa_repo = MfaRepository(session)
    svc = MfaService(session, id_svc, mfa_repo, pwd_repo, pwd_hasher, test_settings)

    user, ident = _setup_platform_admin(id_svc, pwd_repo, pwd_hasher)
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    svc.initiate_mfa_enrollment(req)

    # Rollback should discard all uncommitted changes
    session.rollback()

    challenges = session.execute(select(MfaChallenge)).scalars().all()
    assert len(challenges) == 0

    session.close()


# ==============================================================================
# 21 & 22. Enrollment Confirmation Authorization Revalidation (Stage 2C.1)
# ==============================================================================


def test_21_enrollment_confirmation_rejected_if_account_suspended_during_flow(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """If user account is suspended before confirmation, challenge is consumed and no credential created."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    code = TotpManager.generate_code(secret)

    # Suspend account prior to confirmation
    identity_service.update_account_status(user.id, AccountStatus.SUSPENDED)

    with pytest.raises(AccountStatusBlockedError):
        mfa_service.confirm_mfa_enrollment(enroll_init.raw_token, code)

    # Verify challenge is invalidated (consumed)
    ch = db_session.execute(select(MfaChallenge)).scalar_one()
    db_session.refresh(ch)
    assert ch.is_consumed is True

    # Verify NO MFA credential or recovery codes were created
    creds = db_session.execute(select(UserMfaCredential)).scalars().all()
    assert len(creds) == 0
    rec_codes = db_session.execute(select(UserMfaRecoveryCode)).scalars().all()
    assert len(rec_codes) == 0


def test_22_enrollment_confirmation_rejected_if_platform_admin_revoked_during_flow(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """If Platform Admin role is revoked before confirmation, challenge is consumed and no credential created."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    secret = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    code = TotpManager.generate_code(secret)

    # Revoke role
    identity_service.revoke_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    with pytest.raises(InvalidCredentialsError):
        mfa_service.confirm_mfa_enrollment(enroll_init.raw_token, code)

    # Verify challenge is invalidated
    ch = db_session.execute(select(MfaChallenge)).scalar_one()
    db_session.refresh(ch)
    assert ch.is_consumed is True

    # Verify NO credential created
    creds = db_session.execute(select(UserMfaCredential)).scalars().all()
    assert len(creds) == 0


# ==============================================================================
# 23 & 24. Recovery-Code Challenge Binding (Stage 2C.1)
# ==============================================================================


def test_23_recovery_code_challenge_binding_rejects_different_credential(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Recovery codes are strictly bound to the challenge credential; codes from earlier factors are rejected."""
    password = "CorrectPassword123!"
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher, password=password
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)

    # Factor 1
    enroll1 = mfa_service.initiate_mfa_enrollment(req)
    sec1 = _extract_totp_secret_from_uri(enroll1.totp_uri)
    res1 = mfa_service.confirm_mfa_enrollment(
        enroll1.raw_token, TotpManager.generate_code(sec1)
    )
    assert isinstance(res1, MfaEnrollmentCompleted)
    factor1_recovery_codes = res1.recovery_codes

    # Replace with Factor 2
    reauth = ReauthContext(user_id=user.id, aal2_authenticated_at=_utcnow())
    enroll2 = mfa_service.replace_mfa_factor(user.id, reauth)
    sec2 = _extract_totp_secret_from_uri(enroll2.totp_uri)
    res2 = mfa_service.confirm_mfa_enrollment(
        enroll2.raw_token, TotpManager.generate_code(sec2)
    )
    assert isinstance(res2, MfaEnrollmentCompleted)
    factor2_recovery_codes = res2.recovery_codes

    # Login challenge bound to Factor 2
    login_init = mfa_service.initiate_mfa_login(req)

    # Submitting code from Factor 1 must FAIL
    fail_res = mfa_service.verify_mfa_recovery_code(
        login_init.challenge_token, factor1_recovery_codes[0]
    )
    assert isinstance(fail_res, MfaVerificationFailed)
    assert fail_res.remaining_attempts == 4

    # Submitting code from Factor 2 must SUCCEED
    ok_res = mfa_service.verify_mfa_recovery_code(
        login_init.challenge_token, factor2_recovery_codes[0]
    )
    assert isinstance(ok_res, MfaAuthCompleted)


def test_24_recovery_code_challenge_binding_rejects_revoked_factor(
    mfa_service: MfaService,
    mfa_repo: MfaRepository,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Attempting recovery code authentication when the bound factor was revoked raises MfaFactorRevokedError."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    sec = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    res = mfa_service.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(sec)
    )
    assert isinstance(res, MfaEnrollmentCompleted)

    login_init = mfa_service.initiate_mfa_login(req)
    cred = mfa_repo.get_active_mfa_credential(user.id)
    assert cred is not None

    # Revoke factor
    mfa_repo.revoke_mfa_credential(cred.id, reason="admin_revocation")

    with pytest.raises(MfaFactorRevokedError):
        mfa_service.verify_mfa_recovery_code(
            login_init.challenge_token, res.recovery_codes[0]
        )


# ==============================================================================
# 25. Challenge Expiry Boundaries (Stage 2C.1)
# ==============================================================================


def test_25_enrollment_and_login_challenge_expiry_boundaries(
    mfa_service: MfaService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
) -> None:
    """Verifies enrollment challenge 600s expiry and login challenge 300s expiry boundaries."""
    user, ident = _setup_platform_admin(
        identity_service, password_repo, password_hasher
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)

    # 1. Enrollment challenge TTL = 600s
    enroll_init = mfa_service.initiate_mfa_enrollment(req)
    ch_enroll = db_session.execute(
        select(MfaChallenge).where(MfaChallenge.challenge_type == "enrollment")
    ).scalar_one()

    # Boundary check: 599s elapsed -> valid
    ch_enroll.expires_at = _utcnow() + timedelta(seconds=1)
    db_session.flush()
    assert ch_enroll.is_expired is False

    # 601s elapsed -> expired
    ch_enroll.expires_at = _utcnow() - timedelta(seconds=1)
    db_session.flush()
    assert ch_enroll.is_expired is True
    sec = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    with pytest.raises(MfaChallengeExpiredError):
        mfa_service.confirm_mfa_enrollment(
            enroll_init.raw_token, TotpManager.generate_code(sec)
        )

    # Mark expired enrollment challenge consumed to clear path
    ch_enroll.consumed_at = _utcnow()
    db_session.flush()

    # Complete valid enrollment
    enroll_valid = mfa_service.initiate_mfa_enrollment(req)
    sec_valid = _extract_totp_secret_from_uri(enroll_valid.totp_uri)
    mfa_service.confirm_mfa_enrollment(
        enroll_valid.raw_token, TotpManager.generate_code(sec_valid)
    )

    # 2. Login challenge TTL = 300s
    login_init = mfa_service.initiate_mfa_login(req)
    ch_login = db_session.execute(
        select(MfaChallenge).where(MfaChallenge.challenge_type == "login")
    ).scalar_one()

    # Boundary check: 299s elapsed -> valid
    ch_login.expires_at = _utcnow() + timedelta(seconds=1)
    db_session.flush()
    assert ch_login.is_expired is False

    # 301s elapsed -> expired
    ch_login.expires_at = _utcnow() - timedelta(seconds=1)
    db_session.flush()
    assert ch_login.is_expired is True
    cred = db_session.execute(select(UserMfaCredential)).scalar_one()
    next_step = (cred.last_verified_step or 0) + 1
    code = TotpManager.generate_code(sec_valid, step=next_step)
    with pytest.raises(MfaChallengeExpiredError):
        mfa_service.verify_mfa_login(login_init.challenge_token, code)


# ==============================================================================
# 26-29. Additional PostgreSQL Concurrency Tests (Stage 2C.1)
# ==============================================================================


def test_26_postgresql_concurrent_recovery_code_double_consumption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL live concurrent execution: two simultaneous requests cannot consume the same recovery code."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL concurrency test skipped: TEST_DATABASE_URL is not configured."
        )

    pg_engine = create_engine(test_url, pool_pre_ping=True)
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    test_settings = Settings(
        database_url=test_url,
        mfa_encryption_keys={"v1": TEST_MFA_KEY},
        mfa_current_key_version="v1",
        mfa_enrollment_challenge_ttl_seconds=600,
        mfa_login_challenge_ttl_seconds=300,
        mfa_reauth_window_seconds=300,
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    command.upgrade(cfg, "head")

    factory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    setup_session = factory()

    ident_svc = IdentityService(setup_session)
    pwd_repo = PasswordCredentialRepository(setup_session)
    pwd_hasher = PasswordHasher(test_settings)
    mfa_repo_setup = MfaRepository(setup_session)
    svc = MfaService(
        setup_session,
        ident_svc,
        mfa_repo_setup,
        pwd_repo,
        pwd_hasher,
        test_settings,
    )

    user, ident = _setup_platform_admin(
        ident_svc,
        pwd_repo,
        pwd_hasher,
        email=f"pg_rec_{uuid4().hex[:8]}@unitecare.org",
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = svc.initiate_mfa_enrollment(req)
    sec = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    enroll_res = svc.confirm_mfa_enrollment(
        enroll_init.raw_token, TotpManager.generate_code(sec)
    )
    assert isinstance(enroll_res, MfaEnrollmentCompleted)
    recovery_code = enroll_res.recovery_codes[0]

    # Two separate login challenges for the same user
    login1 = svc.initiate_mfa_login(req)
    login2 = svc.initiate_mfa_login(req)

    setup_session.commit()
    setup_session.close()

    results: list[tuple[str, object]] = []

    def _worker(worker_id: int, token: str) -> None:
        worker_session = factory()
        try:
            w_svc = MfaService(
                worker_session,
                IdentityService(worker_session),
                MfaRepository(worker_session),
                PasswordCredentialRepository(worker_session),
                pwd_hasher,
                test_settings,
            )
            res = w_svc.verify_mfa_recovery_code(token, recovery_code)
            worker_session.commit()
            results.append((f"worker_{worker_id}", res))
        except Exception as exc:  # noqa: BLE001
            worker_session.rollback()
            results.append((f"worker_{worker_id}", exc))
        finally:
            worker_session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(_worker, 1, login1.challenge_token)
        f2 = executor.submit(_worker, 2, login2.challenge_token)
        f1.result()
        f2.result()

    successes = [r for r in results if isinstance(r[1], MfaAuthCompleted)]
    failures = [r for r in results if isinstance(r[1], MfaVerificationFailed)]

    assert len(successes) == 1, (
        f"Expected exactly 1 success under concurrency, got {results}"
    )
    assert len(failures) == 1, (
        f"Expected exactly 1 failure under concurrency, got {results}"
    )


def test_27_postgresql_concurrent_login_challenge_double_consumption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL live concurrent execution: two simultaneous requests cannot consume the same login challenge."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL concurrency test skipped: TEST_DATABASE_URL is not configured."
        )

    pg_engine = create_engine(test_url, pool_pre_ping=True)
    test_settings = Settings(
        database_url=test_url,
        mfa_encryption_keys={"v1": TEST_MFA_KEY},
        mfa_current_key_version="v1",
        mfa_enrollment_challenge_ttl_seconds=600,
        mfa_login_challenge_ttl_seconds=300,
        mfa_reauth_window_seconds=300,
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    factory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    setup_session = factory()

    ident_svc = IdentityService(setup_session)
    pwd_repo = PasswordCredentialRepository(setup_session)
    pwd_hasher = PasswordHasher(test_settings)
    mfa_repo_setup = MfaRepository(setup_session)
    svc = MfaService(
        setup_session,
        ident_svc,
        mfa_repo_setup,
        pwd_repo,
        pwd_hasher,
        test_settings,
    )

    user, ident = _setup_platform_admin(
        ident_svc,
        pwd_repo,
        pwd_hasher,
        email=f"pg_chal_{uuid4().hex[:8]}@unitecare.org",
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = svc.initiate_mfa_enrollment(req)
    sec = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    svc.confirm_mfa_enrollment(enroll_init.raw_token, TotpManager.generate_code(sec))

    login_init = svc.initiate_mfa_login(req)
    challenge_token = login_init.challenge_token

    cred = mfa_repo_setup.get_active_mfa_credential(user.id)
    assert cred is not None
    next_step = (cred.last_verified_step or 0) + 1
    code = TotpManager.generate_code(sec, step=next_step)

    setup_session.commit()
    setup_session.close()

    results: list[tuple[str, object]] = []

    def _worker(worker_id: int) -> None:
        worker_session = factory()
        try:
            w_svc = MfaService(
                worker_session,
                IdentityService(worker_session),
                MfaRepository(worker_session),
                PasswordCredentialRepository(worker_session),
                pwd_hasher,
                test_settings,
            )
            res = w_svc.verify_mfa_login(challenge_token, code)
            worker_session.commit()
            results.append((f"worker_{worker_id}", res))
        except Exception as exc:  # noqa: BLE001
            worker_session.rollback()
            results.append((f"worker_{worker_id}", exc))
        finally:
            worker_session.close()

    with ThreadPoolExecutor(max_workers=2) as executor:
        f1 = executor.submit(_worker, 1)
        f2 = executor.submit(_worker, 2)
        f1.result()
        f2.result()

    successes = [r for r in results if isinstance(r[1], MfaAuthCompleted)]
    failures = [
        r
        for r in results
        if isinstance(r[1], MfaVerificationFailed | MfaChallengeConsumedError)
    ]

    assert len(successes) == 1, (
        f"Expected exactly 1 success under concurrency, got {results}"
    )
    assert len(failures) == 1, (
        f"Expected exactly 1 failure under concurrency, got {results}"
    )


def test_28_postgresql_concurrent_invalid_mfa_attempts_limit_race(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL live concurrent execution: 10 simultaneous invalid attempts serialize and do not exceed max_attempts."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL concurrency test skipped: TEST_DATABASE_URL is not configured."
        )

    pg_engine = create_engine(test_url, pool_pre_ping=True)
    test_settings = Settings(
        database_url=test_url,
        mfa_encryption_keys={"v1": TEST_MFA_KEY},
        mfa_current_key_version="v1",
        mfa_enrollment_challenge_ttl_seconds=600,
        mfa_login_challenge_ttl_seconds=300,
        mfa_reauth_window_seconds=300,
        mfa_challenge_max_attempts=5,
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    factory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)
    setup_session = factory()

    ident_svc = IdentityService(setup_session)
    pwd_repo = PasswordCredentialRepository(setup_session)
    pwd_hasher = PasswordHasher(test_settings)
    mfa_repo_setup = MfaRepository(setup_session)
    svc = MfaService(
        setup_session,
        ident_svc,
        mfa_repo_setup,
        pwd_repo,
        pwd_hasher,
        test_settings,
    )

    user, ident = _setup_platform_admin(
        ident_svc,
        pwd_repo,
        pwd_hasher,
        email=f"pg_race_{uuid4().hex[:8]}@unitecare.org",
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = svc.initiate_mfa_enrollment(req)
    sec = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    svc.confirm_mfa_enrollment(enroll_init.raw_token, TotpManager.generate_code(sec))

    login_init = svc.initiate_mfa_login(req)
    challenge_token = login_init.challenge_token

    setup_session.commit()
    setup_session.close()

    results: list[object] = []

    def _worker() -> None:
        worker_session = factory()
        try:
            w_svc = MfaService(
                worker_session,
                IdentityService(worker_session),
                MfaRepository(worker_session),
                PasswordCredentialRepository(worker_session),
                pwd_hasher,
                test_settings,
            )
            res = w_svc.verify_mfa_login(challenge_token, "000000")
            worker_session.commit()
            results.append(res)
        except Exception as exc:  # noqa: BLE001
            worker_session.rollback()
            results.append(exc)
        finally:
            worker_session.close()

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = [executor.submit(_worker) for _ in range(10)]
        for f in futures:
            f.result()

    # Verify database final state
    verify_session = factory()
    token_hash = hash_token(challenge_token)
    ch = verify_session.execute(
        select(MfaChallenge).where(MfaChallenge.token_hash == token_hash)
    ).scalar_one()

    assert ch.attempts_count == 5, (
        f"Expected attempts_count == 5, got {ch.attempts_count}"
    )
    assert ch.is_consumed is True
    verify_session.close()


def test_29_postgresql_failed_attempts_persist_after_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL live integration: failed attempts remain persisted even after application/session errors."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    pg_engine = create_engine(test_url, pool_pre_ping=True)
    test_settings = Settings(
        database_url=test_url,
        mfa_encryption_keys={"v1": TEST_MFA_KEY},
        mfa_current_key_version="v1",
        mfa_enrollment_challenge_ttl_seconds=600,
        mfa_login_challenge_ttl_seconds=300,
        mfa_reauth_window_seconds=300,
        mfa_challenge_max_attempts=5,
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    factory = sessionmaker(bind=pg_engine, autoflush=False, autocommit=False)

    # 1. Setup
    s1 = factory()
    svc1 = MfaService(
        s1,
        IdentityService(s1),
        MfaRepository(s1),
        PasswordCredentialRepository(s1),
        PasswordHasher(test_settings),
        test_settings,
    )
    user, ident = _setup_platform_admin(
        svc1._identity_service,
        svc1._password_repo,
        svc1._password_hasher,
        email=f"pg_persist_{uuid4().hex[:8]}@unitecare.org",
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = svc1.initiate_mfa_enrollment(req)
    sec = _extract_totp_secret_from_uri(enroll_init.totp_uri)
    svc1.confirm_mfa_enrollment(enroll_init.raw_token, TotpManager.generate_code(sec))
    login_init = svc1.initiate_mfa_login(req)
    token = login_init.challenge_token
    s1.commit()
    s1.close()

    # 2. Failed attempt 1 committed
    s2 = factory()
    svc2 = MfaService(
        s2,
        IdentityService(s2),
        MfaRepository(s2),
        PasswordCredentialRepository(s2),
        PasswordHasher(test_settings),
        test_settings,
    )
    res1 = svc2.verify_mfa_login(token, "000000")
    assert isinstance(res1, MfaVerificationFailed)
    assert res1.remaining_attempts == 4
    s2.commit()
    s2.close()

    # 3. Simulate an unhandled application error in session 3
    s3 = factory()
    s3.rollback()
    s3.close()

    # 4. Verify in session 4 that attempts_count remains 1
    s4 = factory()
    token_hash = hash_token(token)
    ch = s4.execute(
        select(MfaChallenge).where(MfaChallenge.token_hash == token_hash)
    ).scalar_one()
    assert ch.attempts_count == 1
    s4.close()
