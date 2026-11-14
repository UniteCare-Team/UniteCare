"""Integration tests for session lifecycle API endpoints (/session, /logout, /logout-all)."""

from collections.abc import Generator

import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth_session import router as auth_session_router
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity.enums import (
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.service import IdentityService
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.tokens import generate_csrf_token
from app.sessions.transport import TestingTokenSink


@pytest.fixture
def session_api_engine() -> Generator[Engine]:
    """Isolated in-memory SQLite database for API testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def session_api_factory(session_api_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=session_api_engine, autoflush=False, autocommit=False)


@pytest.fixture
def session_api_db(
    session_api_factory: sessionmaker[Session],
) -> Generator[Session]:
    session = session_api_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def session_api_app(session_api_db: Session) -> FastAPI:
    """FastAPI test app mounting the auth_session router."""
    app = FastAPI()
    app.include_router(auth_session_router, prefix="/auth")

    app.dependency_overrides[get_db] = lambda: session_api_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        csrf_secret_key="api-test-secret-key-at-least-32-chars-long",
        csrf_trusted_origins=["http://localhost:3000"],
    )
    return app


def _create_user_and_session(
    db: Session,
    email: str = "api.user@example.com",
    client_type: ClientType = ClientType.ANDROID,
) -> tuple[str, str, SessionService]:
    """Helper creating user and active session, returning (raw_token, session_id, service)."""
    id_svc = IdentityService(db)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        email,
        is_verified=True,
    )
    id_svc.grant_role(user.id, RoleCode.VOLUNTEER, ScopeType.PLATFORM)
    db.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.OTP,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(db)
    service.issue_session(principal, client_type=client_type, transport_sink=sink)
    db.flush()
    sink.publish_after_commit()

    raw_token = sink.published_token
    assert raw_token is not None

    _, session_rec = service.validate_session(raw_token)
    return raw_token, str(session_rec.id), service


def test_get_session_metadata_unauthenticated_returns_401(
    session_api_app: FastAPI,
) -> None:
    """Unauthenticated request to /auth/session fails with 401."""
    client = TestClient(session_api_app)
    response = client.get("/auth/session")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "Authentication required" in response.json()["detail"]


def test_get_session_metadata_invalid_token_returns_401(
    session_api_app: FastAPI,
) -> None:
    """Request with malformed or unknown token returns 401."""
    client = TestClient(session_api_app)
    response = client.get(
        "/auth/session", headers={"Authorization": "Bearer not-a-valid-token"}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_get_session_metadata_bearer_token_succeeds(
    session_api_app: FastAPI,
    session_api_db: Session,
) -> None:
    """Valid Bearer token returns safe session metadata."""
    raw_token, session_id, _ = _create_user_and_session(
        session_api_db, client_type=ClientType.ANDROID
    )
    client = TestClient(session_api_app)

    response = client.get(
        "/auth/session", headers={"Authorization": f"Bearer {raw_token}"}
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["session_id"] == session_id
    assert data["client_type"] == "android"
    assert data["original_auth_method"] == "otp"
    assert data["assurance_level"] == "aal1"
    assert data["mfa_verified"] is False
    assert "token" not in data  # Never expose raw or hashed tokens


def test_get_session_metadata_cookie_succeeds(
    session_api_app: FastAPI,
    session_api_db: Session,
) -> None:
    """Valid session cookie returns safe metadata without needing CSRF headers on GET."""
    raw_token, session_id, _ = _create_user_and_session(
        session_api_db, client_type=ClientType.WEB
    )
    client = TestClient(session_api_app)

    response = client.get("/auth/session", cookies={"uc_session": raw_token})
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["session_id"] == session_id
    assert response.json()["client_type"] == "web"


@pytest.mark.parametrize(
    ("stored_client_type", "transport"),
    [
        (ClientType.WEB, "bearer"),
        (ClientType.ANDROID, "cookie"),
        (ClientType.API, "bearer"),
        (ClientType.API, "cookie"),
    ],
)
def test_session_rejects_transport_mismatch(
    session_api_app: FastAPI,
    session_api_db: Session,
    stored_client_type: ClientType,
    transport: str,
) -> None:
    """A session must only be used through its persisted client transport."""
    raw_token, _, _ = _create_user_and_session(
        session_api_db, client_type=stored_client_type
    )

    headers = {}
    cookies = {}

    if transport == "bearer":
        headers["Authorization"] = f"Bearer {raw_token}"
    else:
        cookies["uc_session"] = raw_token

    response = TestClient(session_api_app).get(
        "/auth/session",
        headers=headers,
        cookies=cookies,
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert "client type" in response.json()["detail"].lower()


def test_mismatched_bearer_does_not_fall_back_to_valid_cookie(
    session_api_app: FastAPI,
    session_api_db: Session,
) -> None:
    """A mismatched Bearer token must not fall back to a valid Web cookie."""
    web_token, _, _ = _create_user_and_session(
        session_api_db, client_type=ClientType.WEB
    )
    android_token, _, _ = _create_user_and_session(
        session_api_db,
        email="android.fallback@example.com",
        client_type=ClientType.ANDROID,
    )

    response = TestClient(session_api_app).get(
        "/auth/session",
        headers={"Authorization": f"Bearer {web_token}"},
        cookies={"uc_session": android_token},
    )

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_logout_current_session_bearer_auth(
    session_api_app: FastAPI,
    session_api_db: Session,
) -> None:
    """Bearer authenticated /logout revokes session in DB and invalidates token."""
    raw_token, _, _ = _create_user_and_session(session_api_db)
    client = TestClient(session_api_app)

    logout_resp = client.post(
        "/auth/logout", headers={"Authorization": f"Bearer {raw_token}"}
    )
    assert logout_resp.status_code == status.HTTP_200_OK
    assert logout_resp.json()["status"] == "ok"

    # Subsequent call to /session fails with 401
    followup_resp = client.get(
        "/auth/session", headers={"Authorization": f"Bearer {raw_token}"}
    )
    assert followup_resp.status_code == status.HTTP_401_UNAUTHORIZED
    assert "revoked" in followup_resp.json()["detail"].lower()


def test_logout_current_session_cookie_auth_clears_cookies(
    session_api_app: FastAPI,
    session_api_db: Session,
) -> None:
    """Cookie authenticated /logout with valid CSRF token clears cookies and revokes session."""
    raw_token, session_id, _ = _create_user_and_session(
        session_api_db, client_type=ClientType.WEB
    )
    client = TestClient(session_api_app)
    secret_key = "api-test-secret-key-at-least-32-chars-long"
    csrf_token = generate_csrf_token(session_id, secret_key)

    logout_resp = client.post(
        "/auth/logout",
        headers={
            "Origin": "http://localhost:3000",
            "X-CSRF-Token": csrf_token,
        },
        cookies={"uc_session": raw_token, "uc_csrf_token": csrf_token},
    )
    assert logout_resp.status_code == status.HTTP_200_OK

    # Verify response sets deletion on cookies
    set_cookie = logout_resp.headers.get("set-cookie", "")
    assert "uc_session" in set_cookie
    assert "uc_csrf_token" in set_cookie


def test_logout_all_sessions_revokes_entire_user_session_fleet(
    session_api_app: FastAPI,
    session_api_db: Session,
) -> None:
    """Calling /logout-all terminates all sessions across devices for that user."""
    id_svc = IdentityService(session_api_db)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "fleet.user@example.com",
        is_verified=True,
    )
    id_svc.grant_role(user.id, RoleCode.DONOR, ScopeType.PLATFORM)
    session_api_db.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier=identifier,
    )

    service = SessionService(session_api_db)

    # Issue 3 sessions across different clients
    tokens: list[str] = []
    for client_type in (ClientType.ANDROID, ClientType.WEB, ClientType.API):
        sink = TestingTokenSink()
        service.issue_session(principal, client_type=client_type, transport_sink=sink)
        session_api_db.flush()
        sink.publish_after_commit()
        assert sink.published_token is not None
        tokens.append(sink.published_token)

    assert len(tokens) == 3

    # Use first token to call /logout-all
    client = TestClient(session_api_app)
    resp = client.post(
        "/auth/logout-all", headers={"Authorization": f"Bearer {tokens[0]}"}
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["status"] == "ok"
    assert data["revoked_count"] == 3

    # Verify every token is now revoked
    for tok in tokens:
        check_resp = client.get(
            "/auth/session", headers={"Authorization": f"Bearer {tok}"}
        )
        assert check_resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert "revoked" in check_resp.json()["detail"].lower()
