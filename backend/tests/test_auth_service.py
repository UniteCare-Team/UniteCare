"""Focused unit and domain tests for WP5-B PasswordAuthService.

Validates:
1. Successful NGO Admin password authentication.
2. Successful principal construction with AAL1.
3. Wrong password.
4. Unknown email.
5. Unverified email.
6. Blocked account.
7. Restricted account.
8. User without password-eligible roles.
9. Missing password credential.
10. Platform Admin password success producing MFA-pending outcome, not a principal.
11. User with NGO Admin and Platform Admin grants still requiring MFA.
12. Invalid requested scope.
13. Valid requested scope.
14. Multiple grants.
15. Argon2id rehash detection and update.
16. Dummy verification on failed-login paths.
17. Generic error behavior.
18. Caller-owned transaction preservation.
"""

from collections.abc import Generator
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth import (
    InvalidCredentialsError,
    MfaRequired,
    PasswordAuthCompleted,
    PasswordAuthService,
    PasswordCredentialRepository,
    PasswordHasher,
)
from app.database.base import Base
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
    UserAccount,
    UserIdentifier,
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
def password_hasher() -> PasswordHasher:
    return PasswordHasher()


@pytest.fixture
def auth_service(
    db_session: Session,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> PasswordAuthService:
    return PasswordAuthService(
        session=db_session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=password_hasher,
    )


def _setup_user(
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    *,
    email: str = "admin@unitecare.org",
    password: str = "CorrectPassword123!",
    role: RoleCode = RoleCode.NGO_HQ_ADMIN,
    scope_type: ScopeType = ScopeType.ORGANIZATION,
    scope_id: UUID | None = None,
    status: AccountStatus = AccountStatus.ACTIVE,
    is_verified: bool = True,
    has_credential: bool = True,
) -> tuple[UserAccount, UserIdentifier, ScopeContext]:
    """Helper to provision a user with identifier, role grant, and optional credential."""
    target_scope_id = scope_id or uuid4()
    user, identifier = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        status=status,
        is_verified=is_verified,
        is_primary=is_verified,
    )

    grant = identity_service.grant_role(
        user_id=user.id,
        role_code=role,
        scope_type=scope_type,
        scope_id=target_scope_id if scope_type != ScopeType.PLATFORM else None,
    )

    if has_credential:
        p_hash = password_hasher.hash(password)
        password_repo.create_password_credential(user.id, p_hash)

    scope_ctx = ScopeContext(
        scope_type=ScopeType(grant.scope_type),
        scope_id=grant.scope_id,
        jurisdiction_code=grant.jurisdiction_code,
    )
    return user, identifier, scope_ctx


# ==============================================================================
# 1 & 2. Successful NGO Admin Authentication and AAL1 Principal Construction
# ==============================================================================


def test_successful_ngo_admin_authentication_and_principal_construction(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """NGO Admin authenticates successfully with PASSWORD and receives AAL1 principal."""
    email = "ngo.admin@unitecare.org"
    password = "AdminSecurePassword123!"
    user, identifier, _ = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        role=RoleCode.NGO_HQ_ADMIN,
    )

    result = auth_service.authenticate_with_password(email, password)

    assert isinstance(result, PasswordAuthCompleted)
    principal = result.principal
    assert principal.user_id == user.id
    assert principal.auth_method == AuthMethod.PASSWORD
    assert principal.assurance_level == AuthAssuranceLevel.AAL1
    assert principal.mfa_verified is False
    assert principal.verified_identifier_id == identifier.id
    assert principal.verified_identifier_type == IdentifierType.EMAIL
    assert principal.status == AccountStatus.ACTIVE
    assert principal.is_active is True
    assert principal.is_restricted is False
    assert RoleCode.NGO_HQ_ADMIN in principal.role_codes


# ==============================================================================
# 3. Wrong Password
# ==============================================================================


def test_wrong_password_raises_invalid_credentials(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """Supplying an incorrect password fails authentication with generic error."""
    email = "test.user@unitecare.org"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password="RealPassword123!",
    )

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password(email, "WrongPassword999!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "password_mismatch"
    assert "Invalid email or password." in str(exc_info.value)


# ==============================================================================
# 4 & 5. Unknown Email and Unverified Email
# ==============================================================================


def test_unknown_email_triggers_dummy_verification_and_fails(
    auth_service: PasswordAuthService,
    password_hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-existent email executes dummy verification and raises InvalidCredentialsError."""
    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password("nonexistent@unitecare.org", "Pass123!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "email_not_found_or_unverified"
    assert dummy_verified is True


def test_unverified_email_triggers_dummy_verification_and_fails(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Unverified email cannot authenticate and executes dummy verification."""
    email = "unverified@unitecare.org"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        is_verified=False,
    )

    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password(email, "Pass123!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "email_not_found_or_unverified"
    assert dummy_verified is True


# ==============================================================================
# 6 & 7. Blocked and Restricted Accounts
# ==============================================================================


@pytest.mark.parametrize(
    "blocked_status",
    [AccountStatus.SUSPENDED, AccountStatus.DEACTIVATED, AccountStatus.BANNED],
)
def test_blocked_account_triggers_dummy_verification_and_fails(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    blocked_status: AccountStatus,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Blocked accounts execute dummy verification and fail with generic error."""
    email = f"blocked.{blocked_status.value}@unitecare.org"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        status=blocked_status,
    )

    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password(email, "Pass123!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "account_blocked"
    assert dummy_verified is True


def test_restricted_account_authenticates_successfully_with_restricted_flag(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """Restricted account may authenticate, preserving status in principal for WP5-D."""
    email = "restricted@unitecare.org"
    password = "RestrictedPass123!"
    user, _, _ = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        status=AccountStatus.RESTRICTED,
    )

    result = auth_service.authenticate_with_password(email, password)

    assert isinstance(result, PasswordAuthCompleted)
    principal = result.principal
    assert principal.user_id == user.id
    assert principal.status == AccountStatus.RESTRICTED
    assert principal.is_active is False
    assert principal.is_restricted is True


# ==============================================================================
# 8 & 9. Role Ineligibility and Missing Password Credential
# ==============================================================================


@pytest.mark.parametrize(
    "ineligible_role",
    [
        RoleCode.VOLUNTEER,
        RoleCode.DONOR,
        RoleCode.FIELD_REPORTER,
        RoleCode.INDEPENDENT_SOCIAL_WORKER,
    ],
)
def test_user_without_password_eligible_role_fails(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    ineligible_role: RoleCode,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Users without approved administrative roles are rejected with dummy verification."""
    email = f"user.{ineligible_role.value}@unitecare.org"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        role=ineligible_role,
        scope_type=ScopeType.PLATFORM,
    )

    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password(email, "Pass123!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "ineligible_role"
    assert dummy_verified is True


def test_missing_password_credential_triggers_dummy_verification_and_fails(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Eligible user without a password credential record executes dummy verification."""
    email = "nocred@unitecare.org"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        has_credential=False,
    )

    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password(email, "Pass123!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "missing_password_credential"
    assert dummy_verified is True


# ==============================================================================
# 10 & 11. Platform Admin Mandatory MFA
# ==============================================================================


def test_platform_admin_password_success_produces_mfa_required_outcome(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """Platform Admin password success produces MfaRequired outcome, NOT an AuthenticatedPrincipal."""
    email = "platform.admin@unitecare.org"
    password = "PlatformAdminPass123!"
    user, identifier, _ = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        role=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    result = auth_service.authenticate_with_password(email, password)

    # Must be MfaRequired outcome
    assert isinstance(result, MfaRequired)
    assert not isinstance(result, PasswordAuthCompleted)
    assert result.user_id == user.id
    assert result.verified_identifier_id == identifier.id
    assert not hasattr(result, "principal")


def test_user_with_ngo_and_platform_admin_grants_still_requires_mfa(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """Holding both NGO Admin and Platform Admin grants mandates MFA unconditionally."""
    email = "dual.admin@unitecare.org"
    password = "DualRolePass123!"
    user, identifier, _ = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
    )

    # Add Platform Admin grant to the same user
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    result = auth_service.authenticate_with_password(email, password)

    # Must trigger mandatory MFA
    assert isinstance(result, MfaRequired)
    assert result.user_id == user.id
    assert result.verified_identifier_id == identifier.id


# ==============================================================================
# 12, 13 & 14. Scopes and Multiple Role Grants
# ==============================================================================


def test_invalid_requested_scope_triggers_dummy_verification_and_fails(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Requesting an unauthorized or ungranted scope fails with dummy verification."""
    email = "org.admin@unitecare.org"
    password = "Pass123!"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
    )

    unauthorized_scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION,
        scope_id=uuid4(),  # Different organization UUID
    )

    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password(
            email,
            password,
            requested_scope=unauthorized_scope,
        )

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "invalid_requested_scope"
    assert dummy_verified is True


def test_valid_requested_scope_is_bound_to_authenticated_principal(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """Requesting a granted scope successfully attaches active_scope to principal."""
    email = "scoped.admin@unitecare.org"
    password = "Pass123!"
    org_id = uuid4()
    _, _, granted_scope = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )

    result = auth_service.authenticate_with_password(
        email,
        password,
        requested_scope=granted_scope,
    )

    assert isinstance(result, PasswordAuthCompleted)
    assert result.principal.active_scope == granted_scope
    assert result.principal.active_scope.scope_id == org_id


def test_multiple_grants_preserved_in_authenticated_principal(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
) -> None:
    """User with multiple NGO grants has all active grants preserved in principal."""
    email = "multi.ngo@unitecare.org"
    password = "MultiPass123!"
    org_id = uuid4()
    branch_id = uuid4()

    user, _, _ = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
        role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )

    # Second grant: Branch Admin
    identity_service.grant_role(
        user_id=user.id,
        role_code=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=branch_id,
    )

    result = auth_service.authenticate_with_password(email, password)

    assert isinstance(result, PasswordAuthCompleted)
    principal = result.principal
    assert len(principal.grants) == 2
    assert RoleCode.NGO_HQ_ADMIN in principal.role_codes
    assert RoleCode.BRANCH_ADMIN in principal.role_codes
    assert principal.active_scope is None  # Unscoped by default


# ==============================================================================
# 15. Argon2id Rehash Detection and Update
# ==============================================================================


def test_argon2id_rehash_detection_and_automatic_update(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When password_hasher signals needs_rehash, the repository updates the hash."""
    email = "rehash.user@unitecare.org"
    password = "PasswordForRehash123!"
    user, _, _ = _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
    )

    cred_before = password_repo.get_password_credential(user.id)
    assert cred_before is not None
    original_hash = cred_before.password_hash

    # Simulate updated Argon2id parameters triggering needs_rehash
    monkeypatch.setattr(password_hasher, "needs_rehash", lambda h: True)

    result = auth_service.authenticate_with_password(email, password)
    assert isinstance(result, PasswordAuthCompleted)

    # Verify repository was updated with a new valid hash
    cred_after = password_repo.get_password_credential(user.id)
    assert cred_after is not None
    assert cred_after.password_hash != original_hash
    assert cred_after.password_hash.startswith("$argon2id$")
    assert password_hasher.verify(cred_after.password_hash, password) is True


# ==============================================================================
# 16 & 17. Dummy Verification on All Failed Paths & Generic Error Behavior
# ==============================================================================


def test_dummy_verification_and_generic_error_on_invalid_email_format(
    auth_service: PasswordAuthService,
    password_hasher: PasswordHasher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Invalid email syntax executes dummy verification and returns generic error."""
    dummy_verified = False
    original_dummy = password_hasher.verify_dummy

    def spy_dummy(pwd: str) -> bool:
        nonlocal dummy_verified
        dummy_verified = True
        return original_dummy(pwd)

    monkeypatch.setattr(password_hasher, "verify_dummy", spy_dummy)

    with pytest.raises(InvalidCredentialsError) as exc_info:
        auth_service.authenticate_with_password("not-an-email", "SomePass123!")

    assert exc_info.value.code == "invalid_credentials"
    assert exc_info.value.internal_reason == "invalid_email_format"
    assert "Invalid email or password." in str(exc_info.value)
    assert dummy_verified is True


# ==============================================================================
# 18. Caller-Owned Transaction Preservation
# ==============================================================================


def test_preserves_caller_owned_transaction_boundary(
    auth_service: PasswordAuthService,
    identity_service: IdentityService,
    password_repo: PasswordCredentialRepository,
    password_hasher: PasswordHasher,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PasswordAuthService never invokes session.commit() or session.rollback()."""
    email = "tx.test@unitecare.org"
    password = "TxPassword123!"
    _setup_user(
        identity_service,
        password_repo,
        password_hasher,
        email=email,
        password=password,
    )

    commit_called = False
    rollback_called = False

    def forbidden_commit() -> None:
        nonlocal commit_called
        commit_called = True
        raise AssertionError("Service illegally called session.commit()!")

    def forbidden_rollback() -> None:
        nonlocal rollback_called
        rollback_called = True
        raise AssertionError("Service illegally called session.rollback()!")

    monkeypatch.setattr(db_session, "commit", forbidden_commit)
    monkeypatch.setattr(db_session, "rollback", forbidden_rollback)

    # 1. Successful authentication
    result = auth_service.authenticate_with_password(email, password)
    assert isinstance(result, PasswordAuthCompleted)

    # 2. Failed authentication
    with pytest.raises(InvalidCredentialsError):
        auth_service.authenticate_with_password(email, "WrongPassword!")

    # Verify zero transaction boundary violations
    assert commit_called is False
    assert rollback_called is False
