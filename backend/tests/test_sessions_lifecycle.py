"""Integration tests for session lifecycle, durations, and principal reconstruction."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

import app.identity.models  # noqa: F401
from app.database.base import Base
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.identity.contracts import ScopeContext
from app.sessions.enums import ClientType, SessionRevocationReason
from app.sessions.exceptions import (
    InvalidActiveScopeError,
    MissingTransportSinkError,
    SessionExpiredError,
    SessionRevokedError,
)
from app.sessions.service import SessionService
from app.sessions.transport import TestingTokenSink


@pytest.fixture
def db_session() -> Session:
    """Isolated SQLite test session."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_session_issuance_and_principal_reconstruction(db_session: Session) -> None:
    """Verify session issuance preserves all assurance metadata upon reconstruction."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
    )
    id_svc.grant_role(user.id, RoleCode.VOLUNTEER, ScopeType.PLATFORM)
    db_session.flush()

    principal_in = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.OTP,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(db_session)

    # Issue session
    handoff_result = service.issue_session(
        principal_in,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )

    assert handoff_result.user_id == user.id
    assert handoff_result.auth_method == "session"
    assert handoff_result.original_auth_method == "otp"
    assert handoff_result.assurance_level == "aal1"
    assert handoff_result.mfa_verified is False

    # Publish token strictly post-commit
    sink.publish_after_commit()
    raw_token = sink.published_token
    assert raw_token is not None

    # Validate session and reconstruct principal
    principal_out, _ = service.validate_session(raw_token)

    assert principal_out.user_id == user.id
    assert principal_out.auth_method == AuthMethod.SESSION
    assert principal_out.original_auth_method == AuthMethod.OTP
    assert principal_out.assurance_level == AuthAssuranceLevel.AAL1
    assert principal_out.mfa_verified is False
    assert principal_out.verified_identifier_id == identifier.id
    assert principal_out.authenticated_at == principal_in.authenticated_at
    assert RoleCode.VOLUNTEER in principal_out.role_codes


def test_strictest_role_duration_precedence(db_session: Session) -> None:
    """Verify high-privilege roles enforce 2h/12h limits even on Android client."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "admin.volunteer@example.com",
        is_verified=True,
    )
    # User holds BOTH volunteer and platform_admin
    id_svc.grant_role(user.id, RoleCode.VOLUNTEER, ScopeType.PLATFORM)
    id_svc.grant_role(user.id, RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(db_session)

    # Issue session on Android
    result = service.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    sink.publish_after_commit()

    meta = service.get_session_metadata(result.session_id)
    assert meta is not None

    # Idle duration must be capped at 2 hours (not 30 days!)
    expected_idle_cap = meta.created_at + timedelta(hours=2)
    assert abs((meta.expires_at - expected_idle_cap).total_seconds()) < 5

    # Absolute duration must be capped at 12 hours (not 90 days!)
    expected_abs_cap = meta.created_at + timedelta(hours=12)
    assert abs((meta.absolute_expires_at - expected_abs_cap).total_seconds()) < 5


def test_session_expired_fails_closed(db_session: Session) -> None:
    """Verify expired sessions raise SessionExpiredError."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "expired@example.com",
        is_verified=True,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(db_session)
    service.issue_session(principal, client_type=ClientType.WEB, transport_sink=sink)
    sink.publish_after_commit()
    raw_token = sink.published_token

    # Expire session in DB
    record = service._repo.get_by_token_hash(
        service._repo.list_active_for_user(user.id)[0].token_hash
    )
    record.expires_at = datetime.now(UTC) - timedelta(seconds=10)
    db_session.flush()

    with pytest.raises(SessionExpiredError):
        service.validate_session(raw_token)


def test_session_revocation_lifecycle(db_session: Session) -> None:
    """Verify single logout and logout-all reject revoked tokens immediately."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "logout@example.com",
        is_verified=True,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    sink1 = TestingTokenSink()
    sink2 = TestingTokenSink()
    service = SessionService(db_session)

    res1 = service.issue_session(
        principal, client_type=ClientType.WEB, transport_sink=sink1
    )
    service.issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink2
    )
    sink1.publish_after_commit()
    sink2.publish_after_commit()

    # Revoke session 1
    service.revoke_session(res1.session_id, reason=SessionRevocationReason.USER_LOGOUT)

    with pytest.raises(SessionRevokedError, match="user_logout"):
        service.validate_session(sink1.published_token)

    # Session 2 is still valid
    p2, _ = service.validate_session(sink2.published_token)
    assert p2.user_id == user.id

    # Revoke all sessions
    service.revoke_user_sessions(
        user.id, reason=SessionRevocationReason.USER_LOGOUT_ALL
    )
    with pytest.raises(SessionRevokedError, match="user_logout_all"):
        service.validate_session(sink2.published_token)


def test_blocked_account_standing_revokes_active_session(db_session: Session) -> None:
    """Verify an active session is immediately revoked if account standing becomes SUSPENDED."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "suspend.test@example.com",
        is_verified=True,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(db_session)
    service.issue_session(principal, client_type=ClientType.WEB, transport_sink=sink)
    sink.publish_after_commit()
    raw_token = sink.published_token

    # Admin suspends account
    id_svc.update_account_status(
        user.id, AccountStatus.SUSPENDED, reason="Policy violation"
    )
    db_session.flush()

    with pytest.raises(SessionRevokedError, match="Account standing blocks access"):
        service.validate_session(raw_token)


def test_missing_transport_sink_fails_closed(db_session: Session) -> None:
    """Verify session issuance without transport sink fails closed immediately."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "sink.test@example.com",
        is_verified=True,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    service = SessionService(db_session)
    with pytest.raises(MissingTransportSinkError):
        service.issue_session(
            principal, client_type=ClientType.WEB, transport_sink=None
        )


def test_issue_session_accepts_exact_active_scope(db_session: Session) -> None:
    """A current role grant permits its exact scope to become the active session scope."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "scope.valid@example.com",
        is_verified=True,
    )
    organization_id = __import__("uuid").uuid4()
    scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION,
        scope_id=organization_id,
    )
    id_svc.grant_role(
        user.id,
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        scope_id=organization_id,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    service = SessionService(db_session)
    sink = TestingTokenSink()
    result = service.issue_session(
        principal,
        client_type=ClientType.WEB,
        transport_sink=sink,
        active_scope=scope,
    )

    metadata = service.get_session_metadata(result.session_id)
    assert metadata is not None
    assert metadata.active_scope == scope


def test_issue_session_rejects_ungranted_active_scope(
    db_session: Session,
) -> None:
    """A role grant for one organization cannot authorize another organization."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "scope.unauthorized@example.com",
        is_verified=True,
    )
    granted_organization_id = __import__("uuid").uuid4()
    requested_organization_id = __import__("uuid").uuid4()

    id_svc.grant_role(
        user.id,
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        scope_id=granted_organization_id,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    requested_scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION,
        scope_id=requested_organization_id,
    )

    with pytest.raises(InvalidActiveScopeError):
        SessionService(db_session).issue_session(
            principal,
            client_type=ClientType.WEB,
            transport_sink=TestingTokenSink(),
            active_scope=requested_scope,
        )


def test_issue_session_rejects_scope_after_grant_revocation(
    db_session: Session,
) -> None:
    """A stale principal cannot use a role grant that has since been revoked."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "scope.revoked@example.com",
        is_verified=True,
    )
    organization_id = __import__("uuid").uuid4()
    scope = ScopeContext(
        scope_type=ScopeType.ORGANIZATION,
        scope_id=organization_id,
    )

    id_svc.grant_role(
        user.id,
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        scope_id=organization_id,
    )
    db_session.flush()

    # Build the principal while the grant is still active.
    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    id_svc.revoke_role(
        user.id,
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        scope_id=organization_id,
    )
    db_session.flush()

    with pytest.raises(InvalidActiveScopeError):
        SessionService(db_session).issue_session(
            principal,
            client_type=ClientType.WEB,
            transport_sink=TestingTokenSink(),
            active_scope=scope,
        )


def test_issue_session_accepts_scope_from_any_current_role(
    db_session: Session,
) -> None:
    """Any one of multiple current grants may authorize the exact requested scope."""
    id_svc = IdentityService(db_session)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "scope.multiple.roles@example.com",
        is_verified=True,
    )
    organization_id = __import__("uuid").uuid4()
    branch_id = __import__("uuid").uuid4()

    id_svc.grant_role(
        user.id,
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        scope_id=organization_id,
    )
    id_svc.grant_role(
        user.id,
        RoleCode.FINANCE_MANAGER,
        ScopeType.BRANCH,
        scope_id=branch_id,
    )
    db_session.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )

    branch_scope = ScopeContext(
        scope_type=ScopeType.BRANCH,
        scope_id=branch_id,
    )

    service = SessionService(db_session)
    result = service.issue_session(
        principal,
        client_type=ClientType.WEB,
        transport_sink=TestingTokenSink(),
        active_scope=branch_scope,
    )

    metadata = service.get_session_metadata(result.session_id)
    assert metadata is not None
    assert metadata.active_scope == branch_scope
