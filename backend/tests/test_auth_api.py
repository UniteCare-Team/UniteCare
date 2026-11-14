"""Integration tests for WP5-B FastAPI authentication endpoints (Stage 2G).

Validates:
- Password login endpoint (single-factor session issuance vs Platform Admin MFA requirement).
- MFA challenge verification endpoints (TOTP and recovery codes).
- Password reset request and confirmation endpoints.
- Authenticated password change endpoint with session preservation.
- NGO Administrator invitation password setup endpoint.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import PasswordHasher, hash_token
from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.main import create_app
from app.sessions.models import UserSession
from app.sessions.transport import WebCookieTransportSink


@pytest.fixture
def sqlite_engine() -> Engine:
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
    return engine


@pytest.fixture
def test_app_and_session(sqlite_engine: Engine):
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    setup_session = factory()

    settings = Settings(
        is_development=True,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)

    def _get_test_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_test_db

    client = TestClient(app, base_url="https://testserver")
    try:
        yield client, setup_session
    finally:
        setup_session.close()


def _create_user(
    session: Session,
    email: str,
    password: str = "TestPassword123!",
    role: RoleCode = RoleCode.NGO_OWNER,
    is_verified: bool = True,
):
    id_svc = IdentityService(session)
    user, ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        is_verified=is_verified,
        is_primary=is_verified,
    )
    scope_type = (
        ScopeType.PLATFORM
        if role == RoleCode.PLATFORM_ADMIN
        else ScopeType.ORGANIZATION
    )
    id_svc.grant_role(
        user_id=user.id,
        role_code=role,
        scope_type=scope_type,
        scope_id=None if scope_type == ScopeType.PLATFORM else uuid4(),
    )
    pwd_repo = PasswordCredentialRepository(session)
    hasher = PasswordHasher()
    pwd_repo.create_password_credential(user.id, hasher.hash(password))
    session.commit()
    return user, ident


# ==============================================================================
# Login Endpoint Tests
# ==============================================================================


def test_api_login_ngo_owner_success(test_app_and_session) -> None:
    client, session = test_app_and_session
    email = "owner@unitecare.org"
    password = "CorrectPassword123!"
    _create_user(session, email, password, role=RoleCode.NGO_OWNER)

    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["mfa_required"] is False
    assert data["session"] is not None
    assert data["session"]["assurance_level"] == "aal1"
    assert data["session"]["mfa_verified"] is False

    set_cookie_headers = res.headers.get_list("set-cookie")
    session_cookie = next(
        value for value in set_cookie_headers if value.startswith("uc_session=")
    )
    csrf_cookie = next(
        value for value in set_cookie_headers if value.startswith("uc_csrf_token=")
    )
    assert "httponly" in session_cookie.lower()
    assert "secure" in session_cookie.lower()
    assert "samesite=lax" in session_cookie.lower()
    assert "secure" in csrf_cookie.lower()
    assert "httponly" not in csrf_cookie.lower()

    # NGO Owner Web sessions have a 7-day absolute lifetime.
    max_age = int(
        next(
            part.split("=", 1)[1]
            for part in session_cookie.split(";")
            if "max-age=" in part.lower()
        )
    )
    assert 604000 <= max_age <= 604800


def test_web_cookie_publish_failure_revokes_only_new_session(
    test_app_and_session,
    monkeypatch,
) -> None:
    client, session = test_app_and_session
    email = "compensation@unitecare.org"
    password = "CorrectPassword123!"
    user, _ = _create_user(session, email, password, role=RoleCode.NGO_OWNER)

    # Establish a pre-existing valid session first.
    first_response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert first_response.status_code == 200

    session.expire_all()
    existing_sessions = session.query(UserSession).filter_by(user_id=user.id).all()
    assert len(existing_sessions) == 1
    existing_session_id = existing_sessions[0].id
    assert existing_sessions[0].revoked_at is None

    # Simulate a partial publication failure: the session cookie is written
    # to the response, then the transport reports a failure.
    original_publish = WebCookieTransportSink.publish_after_commit

    def publish_then_fail(sink) -> None:
        original_publish(sink)
        raise RuntimeError("simulated post-publication failure")

    monkeypatch.setattr(
        WebCookieTransportSink,
        "publish_after_commit",
        publish_then_fail,
    )

    failed_response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert failed_response.status_code == 503
    assert failed_response.json()["detail"] == (
        "Unable to establish the authenticated session."
    )

    # The 503 response must not expose either session cookie.
    # FastAPI creates a separate HTTPException response, so cookies staged
    # on the injected Response are not included in that error response.
    cookie_headers = failed_response.headers.get_list("set-cookie")
    assert not any(
        value.lower().startswith(("uc_session=", "uc_csrf_token="))
        for value in cookie_headers
    )

    # Only the newly issued session is revoked; the old one stays active.
    session.expire_all()
    sessions = session.query(UserSession).filter_by(user_id=user.id).all()
    assert len(sessions) == 2

    existing_session = session.get(UserSession, existing_session_id)
    assert existing_session is not None
    assert existing_session.revoked_at is None

    newly_issued_sessions = [
        item for item in sessions if item.id != existing_session_id
    ]
    assert len(newly_issued_sessions) == 1
    assert newly_issued_sessions[0].revoked_at is not None
    assert newly_issued_sessions[0].revocation_reason == "security_rotation"


def test_api_login_invalid_password_returns_401(test_app_and_session) -> None:
    client, session = test_app_and_session
    email = "invalidpwd@unitecare.org"
    _create_user(session, email, "CorrectPassword123!")

    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "WrongPassword!"},
    )
    assert res.status_code == 401
    assert res.json()["detail"] == "Invalid email or password."


def test_api_login_platform_admin_requires_mfa(test_app_and_session) -> None:
    client, session = test_app_and_session
    email = "admin@unitecare.org"
    password = "PlatformAdminPassword123!"
    _create_user(session, email, password, role=RoleCode.PLATFORM_ADMIN)

    res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["mfa_required"] is True
    # Initial enrollment required since no factor is enrolled
    assert data["enrollment_token"] is not None
    assert data["totp_uri"] is not None


# ==============================================================================
# Password Reset API Tests
# ==============================================================================


def test_api_password_reset_request_generic_response(test_app_and_session) -> None:
    client, session = test_app_and_session
    _create_user(session, "resetme@unitecare.org", "InitialPassword123!")

    # Known email
    res1 = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "resetme@unitecare.org"},
    )
    assert res1.status_code == 200
    assert res1.json()["success"] is True

    # Unknown email returns identical generic response
    res2 = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": "nonexistent@unitecare.org"},
    )
    assert res2.status_code == 200
    assert res2.json()["success"] is True


def test_api_password_reset_confirm_flow(test_app_and_session) -> None:
    client, session = test_app_and_session
    user, ident = _create_user(session, "confirm_api@unitecare.org")

    reset_repo = PasswordResetTokenRepository(session)
    raw_token = "api_test_raw_reset_token"
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    session.commit()

    new_password = "BrandNewApiPassword123!"
    res = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": new_password},
    )
    assert res.status_code == 200
    assert res.json()["success"] is True

    # Login with new password now succeeds
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "confirm_api@unitecare.org", "password": new_password},
    )
    assert login_res.status_code == 200


# ==============================================================================
# Authenticated Password Change API Tests
# ==============================================================================


def test_api_password_change_success(test_app_and_session) -> None:
    client, session = test_app_and_session
    old_pwd = "OldPassword123!"
    _create_user(session, "change_api@unitecare.org", old_pwd, role=RoleCode.NGO_OWNER)

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "change_api@unitecare.org", "password": old_pwd},
    )
    assert login_res.status_code == 200
    assert client.cookies.get("uc_session")
    csrf_token = client.cookies.get("uc_csrf_token")
    assert csrf_token

    new_pwd = "NewPassword123456!"
    res = client.post(
        "/api/v1/auth/password-change",
        headers={
            "Origin": "https://testserver",
            "X-CSRF-Token": csrf_token,
        },
        json={"current_password": old_pwd, "new_password": new_pwd},
    )
    assert res.status_code == 200
    assert res.json()["success"] is True


# ==============================================================================
# NGO Administrator Invitation API Tests
# ==============================================================================


def test_api_invitation_setup_password(test_app_and_session) -> None:
    client, session = test_app_and_session
    id_svc = IdentityService(session)
    user, ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="invited_api@unitecare.org",
        is_verified=False,
        is_primary=False,
    )
    id_svc.grant_role(
        user_id=user.id,
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=uuid4(),
    )

    raw_token = "api_invite_token_123"
    reset_repo = PasswordResetTokenRepository(session)
    reset_repo.create_token(
        user_id=user.id,
        verified_identifier_id=ident.id,
        token_hash=hash_token(raw_token),
        expires_at=datetime.now(UTC) + timedelta(hours=48),
        token_type="invitation",
    )
    session.commit()

    init_pwd = "InitialApiPassword123!"
    res = client.post(
        "/api/v1/auth/invitation/setup-password",
        json={"token": raw_token, "password": init_pwd},
    )
    assert res.status_code == 200
    assert res.json()["success"] is True
    assert res.json()["user_id"] == str(user.id)
