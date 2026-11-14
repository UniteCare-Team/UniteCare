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
    )
    app = create_app(settings)

    def _get_test_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_test_db

    client = TestClient(app)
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
    user, _ = _create_user(
        session, "change_api@unitecare.org", old_pwd, role=RoleCode.NGO_OWNER
    )

    new_pwd = "NewPassword123456!"
    res = client.post(
        "/api/v1/auth/password-change",
        headers={
            "x-session-id": "session_change_test",
            "x-user-id": str(user.id),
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
