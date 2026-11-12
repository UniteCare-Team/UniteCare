"""ORM model, repository, and service behavior tests for WP5-A identity core."""

from collections.abc import Generator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.database.base import Base
from app.identity import (
    AccountStatus,
    AccountStatusBlockedError,
    AuthAssuranceLevel,
    AuthMethod,
    DuplicateIdentifierError,
    DuplicateRoleGrantError,
    IdentifierNotVerifiedError,
    IdentifierType,
    IdentityRepository,
    IdentityService,
    InvalidAuthMethodError,
    InvalidIdentifierError,
    InvalidRoleGrantError,
    RoleCode,
    ScopeContext,
    ScopeType,
    UserAccount,
    UserIdentifier,
    UserRoleGrant,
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


# ==============================================================================
# Identity Model & Constraint Tests
# ==============================================================================


def test_user_creation_generates_uuid_and_valid_statuses(db_session: Session) -> None:
    """Creating UserAccount generates a UUID PK and supports all valid statuses."""
    repo = IdentityRepository(db_session)
    for status in AccountStatus:
        user = repo.create_user(status=status, status_reason=f"status:{status.value}")
        assert isinstance(user.id, UUID)
        assert user.account_status == status
        assert user.created_at is not None
        assert user.updated_at is not None


def test_user_invalid_status_rejected_by_db_constraint(db_session: Session) -> None:
    """Database CHECK constraint rejects arbitrary invalid account statuses."""
    bad_user = UserAccount(status="deleted_forever")
    db_session.add(bad_user)
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_identifier_relationships_multiple_per_user_and_uniqueness(
    db_session: Session,
) -> None:
    """A single user may hold multiple identifiers; global duplicates are rejected."""
    service = IdentityService(db_session)
    user, email_ident = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "Krishnendu@UniteCare.org",
        is_verified=True,
        is_primary=True,
    )
    phone_ident = service.register_identifier(
        user.id,
        IdentifierType.PHONE,
        "+91 98765 43210",
        is_verified=True,
        make_primary=True,
    )
    secondary_email = service.register_identifier(
        user.id,
        IdentifierType.EMAIL,
        "secondary@unitecare.org",
        is_verified=False,
        make_primary=False,
    )

    assert len(user.identifiers) == 3
    assert email_ident.user_id == user.id
    assert email_ident.is_primary is True
    assert phone_ident.normalized_value == "+919876543210"
    assert phone_ident.is_primary is True
    assert secondary_email.is_verified is False
    assert secondary_email.is_primary is False

    # Attempting to claim the same normalized email on another account fails
    other_user = service.repository.create_user()
    with pytest.raises(DuplicateIdentifierError):
        service.register_identifier(
            other_user.id,
            IdentifierType.EMAIL,
            "  krishnendu@unitecare.org ",
            is_verified=True,
        )


def test_primary_identifier_rules_and_verification_state(db_session: Session) -> None:
    """Unverified identifiers cannot be primary; promoting switches primary atomically."""
    service = IdentityService(db_session)
    user, first_email = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "first@unitecare.org",
        is_verified=True,
        is_primary=True,
    )
    second_email = service.register_identifier(
        user.id,
        IdentifierType.EMAIL,
        "second@unitecare.org",
        is_verified=False,
        make_primary=True,  # Ignored while unverified
    )
    assert second_email.is_verified is False
    assert second_email.is_primary is False

    # Direct repository attempt to add unverified primary raises IdentifierNotVerifiedError
    with pytest.raises(IdentifierNotVerifiedError):
        service.repository.add_identifier(
            user.id,
            IdentifierType.PHONE,
            "+919999999999",
            is_verified=False,
            is_primary=True,
        )

    # DB constraint also enforces primary requires verified
    bad_ident = UserIdentifier(
        user_id=user.id,
        identifier_type=IdentifierType.PHONE.value,
        normalized_value="+918888888888",
        is_verified=False,
        verified_at=None,
        is_primary=True,
    )
    db_session.add(bad_ident)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Re-create clean state and test verifying + promoting second email
    user, first_email = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "first@unitecare.org",
        is_verified=True,
        is_primary=True,
    )
    second_email = service.register_identifier(
        user.id,
        IdentifierType.EMAIL,
        "second@unitecare.org",
        is_verified=False,
    )
    verified_second = service.verify_identifier(second_email.id, make_primary=True)
    db_session.refresh(first_email)

    assert verified_second.is_verified is True
    assert verified_second.verified_at is not None
    assert verified_second.is_primary is True
    assert first_email.is_primary is False


def test_history_preservation_blocks_user_deletion(db_session: Session) -> None:
    """Deleting a user with child identity records is blocked by ON DELETE RESTRICT."""
    service = IdentityService(db_session)
    user, _ = service.create_user_with_identifier(
        IdentifierType.PHONE,
        "+442079460958",
        is_verified=True,
    )
    db_session.flush()

    db_session.delete(user)
    with pytest.raises(IntegrityError):
        db_session.flush()


# ==============================================================================
# Role & Scope Tests
# ==============================================================================


def test_multiple_role_grants_scoped_and_duplicate_prevention(
    db_session: Session,
) -> None:
    """One user can hold multiple roles across scopes; duplicate active grants fail."""
    service = IdentityService(db_session)
    user, _ = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "multi@unitecare.org",
        is_verified=True,
    )
    org_id = uuid4()
    branch_id = uuid4()

    service.grant_role(user.id, RoleCode.DONOR, ScopeType.PLATFORM)
    service.grant_role(
        user.id,
        RoleCode.NGO_OWNER,
        ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    service.grant_role(
        user.id,
        RoleCode.BRANCH_ADMIN,
        ScopeType.BRANCH,
        scope_id=branch_id,
    )
    service.grant_role(
        user.id,
        RoleCode.GOVERNMENT_DISTRICT,
        ScopeType.GOVERNMENT_JURISDICTION,
        jurisdiction_code="in-wb-kol",
    )

    grants = service.list_role_grants(user.id)
    assert len(grants) == 4
    assert {g.role_code for g in grants} == {
        RoleCode.DONOR,
        RoleCode.NGO_OWNER,
        RoleCode.BRANCH_ADMIN,
        RoleCode.GOVERNMENT_DISTRICT,
    }

    # Duplicate active grant in same scope is rejected
    with pytest.raises(DuplicateRoleGrantError):
        service.grant_role(
            user.id,
            RoleCode.NGO_OWNER,
            ScopeType.ORGANIZATION,
            scope_id=org_id,
        )

    # Incompatible role/scope is rejected
    with pytest.raises(InvalidRoleGrantError):
        service.grant_role(user.id, RoleCode.NGO_OWNER, ScopeType.PLATFORM)

    # Revoking preserves history and allows re-granting later
    revoked = service.revoke_role(
        user.id,
        RoleCode.NGO_OWNER,
        ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    assert revoked is not None
    assert revoked.revoked_at is not None
    assert len(service.list_role_grants(user.id)) == 3

    regranted = service.grant_role(
        user.id,
        RoleCode.NGO_OWNER,
        ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    assert regranted.id != revoked.id
    assert len(service.list_role_grants(user.id)) == 4


def test_role_grant_invalid_db_values_rejected(db_session: Session) -> None:
    """Database CHECK constraints reject unknown role codes and malformed scopes."""
    repo = IdentityRepository(db_session)
    user = repo.create_user()

    bad_role = UserRoleGrant(
        user_id=user.id,
        role_code="super_hacker",
        scope_type=ScopeType.PLATFORM.value,
        scope_key="platform",
        granted_at=datetime.now(UTC),
    )
    db_session.add(bad_role)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    user = repo.create_user()
    bad_org_scope = UserRoleGrant(
        user_id=user.id,
        role_code=RoleCode.NGO_OWNER.value,
        scope_type=ScopeType.ORGANIZATION.value,
        scope_id=None,  # Missing required org UUID
        scope_key="org:missing",
        granted_at=datetime.now(UTC),
    )
    db_session.add(bad_org_scope)
    with pytest.raises(IntegrityError):
        db_session.flush()


# ==============================================================================
# Repository & Service Lookup + Principal + Transaction Ownership Tests
# ==============================================================================


def test_lookup_by_uuid_email_phone_and_unknown_identifiers(
    db_session: Session,
) -> None:
    """Lookups normalize inputs, respect require_verified, and return None when unknown."""
    service = IdentityService(db_session)
    user, _ = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "Admin.User@UniteCare.org",
        is_verified=True,
    )
    service.register_identifier(
        user.id,
        IdentifierType.PHONE,
        "+91 98765-43210",
        is_verified=False,
    )

    assert service.get_user(user.id) is not None
    assert service.get_user(uuid4()) is None

    found_email = service.find_user_by_identifier(
        IdentifierType.EMAIL,
        "  admin.user@unitecare.org ",
    )
    assert found_email is not None
    assert found_email[0].id == user.id

    # Unverified phone is hidden when require_verified=True, found when False
    assert (
        service.find_user_by_identifier(
            IdentifierType.PHONE,
            "+919876543210",
            require_verified=True,
        )
        is None
    )
    found_unverified = service.find_user_by_identifier(
        IdentifierType.PHONE,
        "+91 (98765) 43210",
        require_verified=False,
    )
    assert found_unverified is not None
    assert found_unverified[0].id == user.id

    assert (
        service.find_user_by_identifier(
            IdentifierType.EMAIL,
            "unknown@unitecare.org",
        )
        is None
    )


def test_repository_never_commits_transactions(sqlite_engine: Engine) -> None:
    """Repository and Service never commit; caller rollback discards all changes."""
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)

    session1 = factory()
    service = IdentityService(session1)
    user, _ = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "uncommitted@unitecare.org",
        is_verified=True,
    )
    user_id = user.id
    session1.rollback()
    session1.close()

    session2 = factory()
    try:
        persisted = session2.scalars(
            select(UserAccount).where(UserAccount.id == user_id)
        ).first()
        assert persisted is None
    finally:
        session2.close()


def test_build_authenticated_principal_and_status_enforcement(
    db_session: Session,
) -> None:
    """Principal generation unifies password/OTP flows and blocks inactive statuses."""
    service = IdentityService(db_session)
    user, email_ident = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "coord@unitecare.org",
        is_verified=True,
    )
    org_id = uuid4()
    service.grant_role(
        user.id,
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        scope_id=org_id,
    )

    principal = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier=email_ident,
        active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org_id),
    )
    assert principal.user_id == user.id
    assert principal.is_active is True
    assert principal.mfa_verified is True
    assert principal.has_role(RoleCode.NGO_HQ_ADMIN) is True

    # Restricted accounts may authenticate with is_restricted=True
    service.update_account_status(
        user.id,
        AccountStatus.RESTRICTED,
        reason="pending_kyc_review",
    )
    restricted_principal = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.OTP,
    )
    assert restricted_principal.is_restricted is True

    # Suspended, deactivated, and banned accounts are blocked from authentication
    for blocked_status in (
        AccountStatus.SUSPENDED,
        AccountStatus.DEACTIVATED,
        AccountStatus.BANNED,
    ):
        service.update_account_status(user.id, blocked_status)
        with pytest.raises(AccountStatusBlockedError) as exc_info:
            service.build_authenticated_principal(user.id)
        assert exc_info.value.status == blocked_status


def test_primary_identifier_atomicity_on_duplicate_failure(
    db_session: Session,
) -> None:
    """Demotion of existing primary and insert of new primary must be atomic together.

    Regression test:
    1. Create a user (User B) with a verified primary email.
    2. Attempt to register an email already belonging to another user (User A), requesting primary status.
    3. Confirm the duplicate error is raised.
    4. Confirm the original primary email remains primary.
    5. Confirm the failed identifier was not persisted.
    """
    service = IdentityService(db_session)
    repo = service.repository

    # 1. Create User B with an existing verified primary email
    user_b, original_b_email = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "owner_b@unitecare.org",
        is_verified=True,
        is_primary=True,
    )
    assert original_b_email.is_primary is True

    # Create User A with their verified primary email
    user_a, email_a = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "existing_a@unitecare.org",
        is_verified=True,
        is_primary=True,
    )
    assert email_a.is_primary is True

    # 2 & 3. User B attempts to register User A's email, requesting primary status
    with pytest.raises(DuplicateIdentifierError):
        repo.add_identifier(
            user_b.id,
            IdentifierType.EMAIL,
            "existing_a@unitecare.org",
            is_verified=True,
            is_primary=True,
        )

    # 4. Confirm User B's original primary email remains primary
    db_session.refresh(original_b_email)
    assert original_b_email.is_primary is True

    # Confirm User A's primary email remains primary
    db_session.refresh(email_a)
    assert email_a.is_primary is True
    assert email_a.user_id == user_a.id

    # 5. Confirm the failed identifier was not persisted for User B
    b_identifiers = repo.list_user_identifiers(
        user_b.id, identifier_type=IdentifierType.EMAIL
    )
    assert len(b_identifiers) == 1
    assert b_identifiers[0].id == original_b_email.id


def test_integrity_error_translation_distinct_from_uniqueness(
    db_session: Session,
) -> None:
    """Non-uniqueness IntegrityErrors (FK, check constraints) must not be misreported as duplicates."""
    repo = IdentityRepository(db_session)
    user = repo.create_user()

    # 1. Duplicate identifier -> DuplicateIdentifierError
    repo.add_identifier(
        user.id,
        IdentifierType.EMAIL,
        "unique@unitecare.org",
        is_verified=True,
    )
    other_user = repo.create_user()
    with pytest.raises(DuplicateIdentifierError):
        repo.add_identifier(
            other_user.id,
            IdentifierType.EMAIL,
            "unique@unitecare.org",
            is_verified=True,
        )

    # 2. Invalid FK in add_identifier -> IntegrityError (NOT DuplicateIdentifierError)
    non_existent_user_id = uuid4()
    with pytest.raises(IntegrityError):
        repo.add_identifier(
            non_existent_user_id,
            IdentifierType.EMAIL,
            "fk_fail@unitecare.org",
            is_verified=True,
        )

    # 3. Duplicate active role grant -> DuplicateRoleGrantError
    repo.add_role_grant(
        user.id,
        RoleCode.DONOR,
        ScopeType.PLATFORM,
        scope_key="platform",
    )
    with pytest.raises(DuplicateRoleGrantError):
        repo.add_role_grant(
            user.id,
            RoleCode.DONOR,
            ScopeType.PLATFORM,
            scope_key="platform",
        )

    # 4. Invalid FK in add_role_grant -> IntegrityError (NOT DuplicateRoleGrantError)
    with pytest.raises(IntegrityError):
        repo.add_role_grant(
            non_existent_user_id,
            RoleCode.DONOR,
            ScopeType.PLATFORM,
            scope_key="platform",
        )
    user_fk = repo.create_user()
    with pytest.raises(IntegrityError):
        repo.add_role_grant(
            user_fk.id,
            RoleCode.DONOR,
            ScopeType.PLATFORM,
            scope_key="platform",
            granted_by_user_id=non_existent_user_id,
        )

    # 5. Check constraint failure -> IntegrityError (NOT DuplicateIdentifierError)
    bad_ident = UserIdentifier(
        user_id=user.id,
        identifier_type="invalid_type",
        normalized_value="valid@email.com",
        is_verified=False,
    )
    db_session.add(bad_ident)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_build_authenticated_principal_validates_identifier_ownership(
    db_session: Session,
) -> None:
    """build_authenticated_principal validates verified_identifier user_id, verification state, and type."""
    service = IdentityService(db_session)
    _user_a, ident_a = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "usera@unitecare.org",
        is_verified=True,
    )
    user_b, ident_b = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "userb@unitecare.org",
        is_verified=True,
    )
    unverified_b = service.register_identifier(
        user_b.id,
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=False,
    )

    # 1. Reject identifier belonging to another user
    with pytest.raises(InvalidIdentifierError) as exc_info:
        service.build_authenticated_principal(
            user_b.id,
            verified_identifier=ident_a,
        )
    assert "does not belong" in str(exc_info.value)
    # Ensure sensitive identifier values are NOT leaked in exception message
    assert "usera@unitecare.org" not in str(exc_info.value)

    # 2. Reject unverified identifier
    with pytest.raises(IdentifierNotVerifiedError) as exc_info:
        service.build_authenticated_principal(
            user_b.id,
            verified_identifier=unverified_b,
        )
    assert "not verified" in str(exc_info.value).lower()
    assert "+919876543210" not in str(exc_info.value)

    # 3. Successful validation attaches verified identifier metadata
    principal = service.build_authenticated_principal(
        user_b.id,
        verified_identifier=ident_b,
    )
    assert principal.verified_identifier_id == ident_b.id
    assert principal.verified_identifier_type == IdentifierType.EMAIL


def test_database_role_scope_consistency_constraint(db_session: Session) -> None:
    """Database check constraint rejects incompatible role_code and scope_type combinations."""
    repo = IdentityRepository(db_session)
    user = repo.create_user()

    # Platform role in organization scope rejected by DB check constraint
    bad_grant_1 = UserRoleGrant(
        user_id=user.id,
        role_code=RoleCode.PLATFORM_ADMIN.value,
        scope_type=ScopeType.ORGANIZATION.value,
        scope_id=uuid4(),
        scope_key=f"org:{uuid4()}",
        granted_at=datetime.now(UTC),
    )
    db_session.add(bad_grant_1)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Government role in platform scope rejected by DB check constraint
    user = repo.create_user()
    bad_grant_2 = UserRoleGrant(
        user_id=user.id,
        role_code=RoleCode.GOVERNMENT_DISTRICT.value,
        scope_type=ScopeType.PLATFORM.value,
        scope_key="platform",
        granted_at=datetime.now(UTC),
    )
    db_session.add(bad_grant_2)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Government scope with neither scope_id nor jurisdiction_code rejected
    user = repo.create_user()
    bad_gov_grant = UserRoleGrant(
        user_id=user.id,
        role_code=RoleCode.GOVERNMENT_DISTRICT.value,
        scope_type=ScopeType.GOVERNMENT_JURISDICTION.value,
        scope_id=None,
        jurisdiction_code=None,
        scope_key="gov:missing",
        granted_at=datetime.now(UTC),
    )
    db_session.add(bad_gov_grant)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_session_assurance_preservation_via_service(db_session: Session) -> None:
    """Session-backed principal preserves original auth method and assurance level."""
    service = IdentityService(db_session)
    user, email_ident = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "session_assurance@unitecare.org",
        is_verified=True,
    )
    original_auth_time = datetime(2026, 11, 12, 10, 0, 0, tzinfo=UTC)

    principal = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.SESSION,
        original_auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier=email_ident,
        authenticated_at=original_auth_time,
    )

    assert principal.auth_method == AuthMethod.SESSION
    assert principal.original_auth_method == AuthMethod.PASSWORD
    assert principal.assurance_level == AuthAssuranceLevel.AAL2
    assert principal.mfa_verified is True
    assert principal.authenticated_at == original_auth_time
    assert principal.verified_identifier_id == email_ident.id


def test_build_authenticated_principal_auth_method_matrix(db_session: Session) -> None:
    """Enforce original authentication method rules across PASSWORD, OTP, and SESSION."""
    service = IdentityService(db_session)
    user, _ = service.create_user_with_identifier(
        IdentifierType.EMAIL,
        "auth_matrix@unitecare.org",
        is_verified=True,
    )

    # 1. SESSION with original_auth_method=PASSWORD -> succeeds
    p1 = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.SESSION,
        original_auth_method=AuthMethod.PASSWORD,
    )
    assert p1.auth_method == AuthMethod.SESSION
    assert p1.original_auth_method == AuthMethod.PASSWORD

    # 2. SESSION with original_auth_method=OTP -> succeeds
    p2 = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.SESSION,
        original_auth_method=AuthMethod.OTP,
    )
    assert p2.auth_method == AuthMethod.SESSION
    assert p2.original_auth_method == AuthMethod.OTP

    # 3. SESSION with original_auth_method omitted -> must fail
    with pytest.raises(InvalidAuthMethodError) as exc_omitted:
        service.build_authenticated_principal(
            user.id,
            auth_method=AuthMethod.SESSION,
            original_auth_method=None,
        )
    assert "mandatory when auth_method is SESSION" in str(exc_omitted.value)

    # 4. SESSION with original_auth_method=SESSION -> must fail
    with pytest.raises(InvalidAuthMethodError) as exc_session:
        service.build_authenticated_principal(
            user.id,
            auth_method=AuthMethod.SESSION,
            original_auth_method=AuthMethod.SESSION,
        )
    assert "cannot be used as original_auth_method" in str(exc_session.value)

    # 5. PASSWORD with original_auth_method omitted -> defaults to PASSWORD
    p5 = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        original_auth_method=None,
    )
    assert p5.auth_method == AuthMethod.PASSWORD
    assert p5.original_auth_method == AuthMethod.PASSWORD

    # 6. OTP with original_auth_method omitted -> defaults to OTP
    p6 = service.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.OTP,
        original_auth_method=None,
    )
    assert p6.auth_method == AuthMethod.OTP
    assert p6.original_auth_method == AuthMethod.OTP
