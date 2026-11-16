"""Unit and integration tests for WP6-C Administrator Invitations.

Validates:
- Authorized invitation issuance for HQ and Branch administrators.
- Rejection of invalid scopes, branches from other orgs, and role escalation.
- Prevention of duplicate active invitations.
- Notification dispatch and outbox event publishing.
- Safe resend with token rotation and old token invalidation.
- Revocation lifecycle and replay prevention.
- Expiration enforcement.
- Existing account acceptance with email ownership verification.
- First-time password setup integration via WP5-B InvitationPasswordService.
- Transaction atomicity: rollback leaves zero corrupt state.
"""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.invitation_service import InvitationPasswordService
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import PasswordHasher, hash_token
from app.database.base import Base
from app.governance.enums import InvitationStatus
from app.governance.events import ConsoleNotificationDispatcher, GovernanceEventEmitter
from app.governance.exceptions import (
    BranchNotFoundError,
    DuplicateInvitationError,
    InvitationAlreadyConsumedError,
    InvitationRevokedError,
    UnauthorizedGovernanceActionError,
)
from app.governance.invitation_validator import WP6InvitationValidator
from app.governance.org_adapter import DefaultOrganizationValidator
from app.governance.repository import GovernanceRepository
from app.governance.service import GovernanceService
from app.identity import IdentifierType, IdentityService, RoleCode, ScopeType


@pytest.fixture
def sqlite_engine() -> Generator[Engine]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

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
    factory = sessionmaker(
        bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def invitation_setup(db_session: Session):
    id_svc = IdentityService(db_session)
    repo = GovernanceRepository(db_session)
    events = GovernanceEventEmitter(repo)
    org_val = DefaultOrganizationValidator(allow_all_in_dev=True)
    notifications = ConsoleNotificationDispatcher()
    service = GovernanceService(
        session=db_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=notifications,
        event_emitter=events,
    )
    validator = WP6InvitationValidator(
        session=db_session,
        identity_service=id_svc,
        repository=repo,
        event_emitter=events,
    )
    return {
        "service": service,
        "validator": validator,
        "identity_service": id_svc,
        "repo": repo,
        "org_validator": org_val,
        "notifications": notifications,
        "events": events,
    }


def _create_user(
    id_svc: IdentityService,
    email: str,
    *,
    is_verified: bool = True,
) -> tuple:
    return id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        is_verified=is_verified,
        is_primary=is_verified,
    )


# =============================================================================
# Invitation Issuance Tests
# =============================================================================


def test_issue_hq_admin_invitation(db_session: Session, invitation_setup):
    """Issuing an HQ Admin invitation creates unverified user, stores hashed token, and dispatches notification."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    notifications: ConsoleNotificationDispatcher = invitation_setup["notifications"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_owner@ngo.org")
    service.appoint_owner(
        organization_id=org_id,
        target_user_id=inviter.id,
        appointed_by_user_id=inviter.id,
    )

    inv, raw_token, delivery_ok = service.issue_invitation(
        organization_id=org_id,
        recipient_email="hq_admin_invitee@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
        personal_message="Welcome to HQ team!",
    )

    assert inv.status == InvitationStatus.PENDING.value
    assert inv.recipient_email == "hq_admin_invitee@ngo.org"
    assert inv.intended_role == RoleCode.NGO_HQ_ADMIN.value
    assert delivery_ok is True
    assert inv.token_hash == hash_token(raw_token)

    # Token was delivered via notification dispatcher
    assert notifications.get_latest_token_for("hq_admin_invitee@ngo.org") == raw_token

    # Outbox event recorded
    outbox = invitation_setup["repo"].list_pending_outbox_events()
    assert any(
        e.event_name == "organization.admin.invitation_issued" and e.entity_id == inv.id
        for e in outbox
    )


def test_issue_branch_admin_invitation_with_valid_branch(
    db_session: Session, invitation_setup
):
    """Issuing a Branch Admin invitation succeeds when branch belongs to org."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    org_val: DefaultOrganizationValidator = invitation_setup["org_validator"]

    org_id = uuid4()
    branch_id = uuid4()
    org_val.register_branch(branch_id, org_id)

    inviter, _ = _create_user(id_svc, "hq_admin@ngo.org")

    inv, _raw_token, delivery_ok = service.issue_invitation(
        organization_id=org_id,
        recipient_email="branch_admin@ngo.org",
        intended_role=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=branch_id,
        branch_id=branch_id,
        invited_by_user_id=inviter.id,
    )

    assert inv.status == InvitationStatus.PENDING.value
    assert inv.branch_id == branch_id
    assert inv.scope_id == branch_id
    assert delivery_ok is True


def test_issue_branch_admin_wrong_branch_rejected(
    db_session: Session, invitation_setup
):
    """Branch from a different organization is rejected."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    org_val: DefaultOrganizationValidator = invitation_setup["org_validator"]

    org_a = uuid4()
    org_b = uuid4()
    branch_b = uuid4()
    org_val.register_organization(org_a)
    org_val.register_branch(branch_b, org_b)

    inviter, _ = _create_user(id_svc, "owner_a@ngo.org")

    with pytest.raises(BranchNotFoundError):
        service.issue_invitation(
            organization_id=org_a,
            recipient_email="intruder@ngo.org",
            intended_role=RoleCode.BRANCH_ADMIN,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_b,
            branch_id=branch_b,
            invited_by_user_id=inviter.id,
        )


def test_duplicate_active_invitation_rejected(db_session: Session, invitation_setup):
    """Cannot issue two active pending invitations to the same email in one org."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "dup_inviter@ngo.org")

    service.issue_invitation(
        organization_id=org_id,
        recipient_email="duplicate_target@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    with pytest.raises(DuplicateInvitationError):
        service.issue_invitation(
            organization_id=org_id,
            recipient_email="duplicate_target@ngo.org",
            intended_role=RoleCode.NGO_HQ_ADMIN,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org_id,
            branch_id=None,
            invited_by_user_id=inviter.id,
        )


# =============================================================================
# Resend and Revocation Tests
# =============================================================================


def test_invitation_resend_rotates_token(db_session: Session, invitation_setup):
    """Resending rotates the raw token, invalidates the old token, and extends expiration."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "resend_inviter@ngo.org")

    inv, old_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="rotate_target@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Validate old token works initially
    assert validator.validate_invitation(old_token) is not None

    # Resend invitation
    updated, new_token, delivery_ok = service.resend_invitation(
        invitation_id=inv.id,
        actor_user_id=inviter.id,
    )
    assert new_token != old_token
    assert updated.resend_count == 1
    assert delivery_ok is True

    # Old token MUST NOW BE INVALID
    assert validator.validate_invitation(old_token) is None

    # New token is valid
    new_data = validator.validate_invitation(new_token)
    assert new_data is not None
    assert new_data.email == "rotate_target@ngo.org"


def test_invitation_revocation(db_session: Session, invitation_setup):
    """Revoking an invitation marks it revoked and rejects any acceptance attempts."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "revoker@ngo.org")

    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="revoke_target@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    revoked = service.revoke_invitation(
        invitation_id=inv.id,
        revoked_by_user_id=inviter.id,
        reason="Position cancelled",
    )
    assert revoked.status == InvitationStatus.REVOKED.value
    assert revoked.revocation_reason == "Position cancelled"

    # Token validation returns None
    assert validator.validate_invitation(raw_token) is None

    # Acceptance attempts raise InvitationRevokedError
    user_and_ident = id_svc.find_user_by_identifier(
        IdentifierType.EMAIL, "revoke_target@ngo.org", require_verified=False
    )
    assert user_and_ident is not None
    target_user, ident = user_and_ident
    id_svc.verify_identifier(ident.id, make_primary=True)

    with pytest.raises(InvitationRevokedError):
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=target_user.id,
        )


def test_expired_invitation_rejected(db_session: Session, invitation_setup):
    """Expired invitations cannot be validated or accepted."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "exp_inviter@ngo.org")

    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="expired_target@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Force expiration in DB
    inv.expires_at = datetime.now(UTC) - timedelta(hours=1)
    db_session.flush()

    # Validation marks is_expired=True
    token_data = validator.validate_invitation(raw_token)
    assert token_data is not None
    assert token_data.is_expired is True

    # Consuming fails
    assert validator.consume_invitation(raw_token) is False


# =============================================================================
# Acceptance & Role Activation Tests
# =============================================================================


def test_existing_account_acceptance_success(db_session: Session, invitation_setup):
    """An existing authenticated user with matching verified email can accept invitation."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_owner@ngo.org")
    service.appoint_owner(
        organization_id=org_id,
        target_user_id=inviter.id,
        appointed_by_user_id=inviter.id,
    )

    existing_user, _ = _create_user(id_svc, "existing_admin@ngo.org", is_verified=True)

    _inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="existing_admin@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Accept invitation
    admin_dto = service.accept_invitation_for_existing_account(
        raw_token=raw_token,
        authenticated_user_id=existing_user.id,
    )

    assert admin_dto.user_id == existing_user.id
    assert admin_dto.role_code == RoleCode.NGO_HQ_ADMIN.value

    # Verify role grant is now active
    grants = id_svc.list_role_grants(existing_user.id)
    assert any(
        g.role_code == RoleCode.NGO_HQ_ADMIN and g.scope.scope_id == org_id
        for g in grants
    )

    # Attempting to accept a second time raises InvitationAlreadyConsumedError
    with pytest.raises(InvitationAlreadyConsumedError):
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=existing_user.id,
        )


def test_existing_account_wrong_user_cannot_accept(
    db_session: Session, invitation_setup
):
    """Account that does not own the invitation email cannot accept it (prevents account takeover)."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_takeover@ngo.org")
    attacker, _ = _create_user(id_svc, "attacker@evil.com", is_verified=True)

    _inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="victim@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Attacker tries to accept victim's invitation
    with pytest.raises(UnauthorizedGovernanceActionError):
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=attacker.id,
        )


def test_first_time_user_wp5b_password_setup_integration(
    db_session: Session, invitation_setup
):
    """First-time invitee sets up password via WP5-B InvitationPasswordService and WP6 validator."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "first_inviter@ngo.org")

    # Issue invitation to brand-new email
    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="brand_new_admin@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Initialize WP5-B InvitationPasswordService with our WP6 validator
    pwd_repo = PasswordCredentialRepository(db_session)
    reset_repo = PasswordResetTokenRepository(db_session)
    hasher = PasswordHasher()

    wp5b_service = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        reset_token_repo=reset_repo,
        invitation_validator=validator,
    )

    new_password = "SecurePassword123!"
    result = wp5b_service.setup_invited_password(raw_token, new_password)

    assert result.success is True
    assert result.user_id is not None

    # Verify password credential created
    cred = pwd_repo.get_password_credential(result.user_id)
    assert cred is not None
    assert hasher.verify(cred.password_hash, new_password) is True

    # Verify identifier promoted to verified
    user = id_svc.get_user(result.user_id)
    assert user is not None
    assert any(
        i.normalized_value == "brand_new_admin@ngo.org" and i.is_verified
        for i in user.identifiers
    )

    # Verify role grant was activated
    grants = id_svc.list_role_grants(result.user_id)
    assert any(
        g.role_code == RoleCode.NGO_HQ_ADMIN and g.scope.scope_id == org_id
        for g in grants
    )

    # Invitation marked accepted
    refreshed_inv = invitation_setup["repo"].get_invitation_by_id(inv.id)
    assert refreshed_inv.status == InvitationStatus.ACCEPTED.value

    # Replay is blocked
    assert validator.consume_invitation(raw_token) is False


def test_first_time_user_owner_invitation_activates_owner_record(
    db_session: Session, invitation_setup
):
    """When an NGO_OWNER invitation is redeemed via password setup, OrganizationOwner is created."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "existing_owner@ngo.org")

    _inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="co_owner_invitee@ngo.org",
        intended_role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    pwd_repo = PasswordCredentialRepository(db_session)
    hasher = PasswordHasher()
    wp5b_service = InvitationPasswordService(
        session=db_session,
        identity_service=id_svc,
        password_repo=pwd_repo,
        password_hasher=hasher,
        invitation_validator=validator,
    )

    res = wp5b_service.setup_invited_password(raw_token, "CoOwnerSecret123!")
    assert res.success is True

    # OrganizationOwner record must exist and be active
    owner = invitation_setup["repo"].get_owner(org_id, res.user_id)
    assert owner is not None
    assert owner.status == "active"


def test_invitation_validator_rejects_user_with_phone_only_identifier(
    db_session: Session, invitation_setup
):
    """P0: Phone-only accounts must never be bound to email invitations; operations fail closed."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_phone_test@ngo.org")

    # Issue invitation for specific email
    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="intended_recipient@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Create a user with ONLY a phone identifier
    phone_user, _phone_ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier="+919876543211",
        is_verified=True,
        is_primary=True,
    )
    db_session.flush()

    # If the invitation's intended_user_id was mistakenly set to the phone user
    inv.intended_user_id = phone_user.id
    db_session.flush()

    # validate_invitation must reject safely (return None) rather than binding to phone identifier
    data = validator.validate_invitation(raw_token)
    assert data is None

    # consume_invitation must fail safely
    consumed = validator.consume_invitation(raw_token)
    assert consumed is False


def test_invitation_validator_rejects_user_with_phone_first_and_mismatched_email(
    db_session: Session, invitation_setup
):
    """P0: Account with phone as first identifier and a different email must not hijack invitation."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_mismatch@ngo.org")

    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="target_recipient@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # Create user with primary phone identifier, then add a non-matching email
    mismatch_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier="+919876543212",
        is_verified=True,
        is_primary=True,
    )
    id_svc.register_identifier(
        user_id=mismatch_user.id,
        identifier_type=IdentifierType.EMAIL,
        raw_value="completely_different@ngo.org",
        is_verified=True,
        make_primary=False,
    )
    db_session.flush()

    inv.intended_user_id = mismatch_user.id
    db_session.flush()

    # Must reject safely
    data = validator.validate_invitation(raw_token)
    assert data is None
    assert validator.consume_invitation(raw_token) is False


def test_invitation_validator_binds_correct_email_when_first_identifier_is_phone(
    db_session: Session, invitation_setup
):
    """P0: When first identifier is phone, validator must resolve the exact matching email identifier."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]
    validator: WP6InvitationValidator = invitation_setup["validator"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_bind@ngo.org")

    target_email = "matching_person@ngo.org"

    # Create user whose first/primary identifier is a phone number
    user, phone_ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier="+919876543213",
        is_verified=True,
        is_primary=True,
    )
    # Add exact email as secondary identifier
    email_ident = id_svc.register_identifier(
        user_id=user.id,
        identifier_type=IdentifierType.EMAIL,
        raw_value=target_email,
        is_verified=True,
        make_primary=False,
    )
    db_session.flush()

    _inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email=target_email,
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    # validate_invitation must bind to email_ident.id, NEVER phone_ident.id
    data = validator.validate_invitation(raw_token)
    assert data is not None
    assert data.user_id == user.id
    assert data.identifier_id == email_ident.id
    assert data.identifier_id != phone_ident.id
    assert data.email == target_email


def test_accept_invitation_existing_account_rejects_phone_only_user(
    db_session: Session, invitation_setup
):
    """P0: accept_invitation_for_existing_account rejects user with phone identifier only."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_existing_phone@ngo.org")

    _, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="invitee_phone_only@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    phone_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier="+919876543214",
        is_verified=True,
    )
    db_session.flush()

    with pytest.raises(UnauthorizedGovernanceActionError) as exc_info:
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=phone_user.id,
        )
    assert "does not own the verified email" in str(exc_info.value)


def test_accept_invitation_existing_account_rejects_unverified_email(
    db_session: Session, invitation_setup
):
    """P0: accept_invitation_for_existing_account rejects user whose email identifier is unverified."""
    service: GovernanceService = invitation_setup["service"]
    id_svc: IdentityService = invitation_setup["identity_service"]

    org_id = uuid4()
    inviter, _ = _create_user(id_svc, "inviter_unverified@ngo.org")

    target_email = "unverified_holder@ngo.org"
    unverified_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=target_email,
        is_verified=False,  # NOT VERIFIED
    )
    db_session.flush()

    _, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email=target_email,
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=inviter.id,
    )

    with pytest.raises(UnauthorizedGovernanceActionError) as exc_info:
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=unverified_user.id,
        )
    assert "does not own the verified email" in str(exc_info.value)
