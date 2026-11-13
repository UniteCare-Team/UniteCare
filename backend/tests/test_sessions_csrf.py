"""Integration and security tests for CSRF defense on session endpoints."""

from collections.abc import Generator
from typing import Annotated
from uuid import uuid4

import pytest
from fastapi import APIRouter, Depends, FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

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
from app.sessions.contracts import CurrentSessionContext
from app.sessions.dependencies import get_current_session
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.tokens import generate_csrf_token
from app.sessions.transport import TestingTokenSink


@pytest.fixture
def csrf_engine() -> Generator[Engine]:
    """Provide an isolated in-memory SQLite engine for CSRF testing."""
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
def csrf_session_factory(csrf_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=csrf_engine, autoflush=False, autocommit=False)


@pytest.fixture
def csrf_db(csrf_session_factory: sessionmaker[Session]) -> Generator[Session]:
    session = csrf_session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def csrf_test_app(csrf_db: Session) -> FastAPI:
    """Create a test application mounting protected test routes."""
    app = FastAPI()
    test_router = APIRouter()

    @test_router.get("/protected-read")
    def protected_read(
        context: Annotated[CurrentSessionContext, Depends(get_current_session)],
    ) -> dict[str, str]:
        return {"status": "ok", "user_id": str(context.principal.user_id)}

    @test_router.post("/protected-mutation")
    def protected_mutation(
        context: Annotated[CurrentSessionContext, Depends(get_current_session)],
    ) -> dict[str, str]:
        return {"status": "mutated", "user_id": str(context.principal.user_id)}

    app.include_router(test_router)

    app.dependency_overrides[get_db] = lambda: csrf_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        csrf_secret_key="csrf-test-secret-key-at-least-32-chars-long",
        csrf_trusted_origins=["http://localhost:3000"],
    )
    return app


@pytest.fixture
def test_user_session(csrf_db: Session) -> tuple[str, str, SessionService]:
    """Helper fixture to create a valid user, active session, and return raw token + session ID."""
    id_svc = IdentityService(csrf_db)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "csrf.user@example.com",
        is_verified=True,
    )
    id_svc.grant_role(user.id, RoleCode.DONOR, ScopeType.PLATFORM)
    csrf_db.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(csrf_db)
    service.issue_session(principal, client_type=ClientType.WEB, transport_sink=sink)
    csrf_db.flush()
    sink.publish_after_commit()

    raw_token = sink.published_token
    assert raw_token is not None

    _, session_rec = service.validate_session(raw_token)
    return raw_token, str(session_rec.id), service


def test_csrf_get_safe_method_allowed_without_csrf_headers(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """Safe HTTP methods (GET, HEAD, OPTIONS) do not require CSRF token validation."""
    raw_token, _, _ = test_user_session
    client = TestClient(csrf_test_app)

    response = client.get("/protected-read", cookies={"uc_session": raw_token})
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "ok"


def test_csrf_post_missing_origin_and_referer_fails_closed(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """State-changing POST with cookie but without Origin/Referer fails with 403."""
    raw_token, _, _ = test_user_session
    client = TestClient(csrf_test_app)

    response = client.post("/protected-mutation", cookies={"uc_session": raw_token})
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "CSRF origin validation failed" in response.json()["detail"]


def test_csrf_post_untrusted_origin_fails(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """State-changing POST with untrusted Origin header is rejected with 403."""
    raw_token, _, _ = test_user_session
    client = TestClient(csrf_test_app)

    response = client.post(
        "/protected-mutation",
        headers={"Origin": "https://malicious-site.com"},
        cookies={"uc_session": raw_token},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "untrusted or missing Origin/Referer" in response.json()["detail"]


@pytest.mark.parametrize(
    "malicious_origin",
    [
        "http://localhost:3000.evil.com",
        "http://localhost:3000@evil.com",
        "http://localhost:3000:444",
        "http://localhost:",
        "http://localhost:3000/path",
        "https://localhost:3000",
    ],
)
def test_csrf_rejects_deceptive_origins(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
    malicious_origin: str,
) -> None:
    """Origin validation must reject deceptive hosts, ports, schemes and paths."""
    raw_token, _, _ = test_user_session

    response = TestClient(csrf_test_app).post(
        "/protected-mutation",
        headers={"Origin": malicious_origin},
        cookies={"uc_session": raw_token},
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "CSRF origin validation failed" in response.json()["detail"]


def test_csrf_rejects_malformed_configured_origin(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """Malformed trusted-origin configuration must fail closed."""
    raw_token, _, _ = test_user_session

    csrf_test_app.dependency_overrides[get_settings] = lambda: Settings(
        csrf_secret_key="csrf-test-secret-key-at-least-32-chars-long",
        csrf_trusted_origins=["http://localhost:3000/unexpected-path"],
    )

    response = TestClient(csrf_test_app).post(
        "/protected-mutation",
        headers={"Origin": "http://localhost:3000"},
        cookies={"uc_session": raw_token},
    )

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json()["detail"] == "CSRF protection is not configured."


def test_csrf_post_missing_csrf_token_header_fails(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """Trusted origin but missing X-CSRF-Token header is rejected with 403."""
    raw_token, _, _ = test_user_session
    client = TestClient(csrf_test_app)

    response = client.post(
        "/protected-mutation",
        headers={"Origin": "http://localhost:3000"},
        cookies={"uc_session": raw_token},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "CSRF token validation failed" in response.json()["detail"]


def test_csrf_post_mismatched_double_submit_fails(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """Header and cookie CSRF tokens that do not match are rejected with 403."""
    raw_token, _, _ = test_user_session
    client = TestClient(csrf_test_app)

    response = client.post(
        "/protected-mutation",
        headers={
            "Origin": "http://localhost:3000",
            "X-CSRF-Token": "token-in-header",
        },
        cookies={"uc_session": raw_token, "uc_csrf_token": "different-cookie-token"},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "mismatched or missing token" in response.json()["detail"]


def test_csrf_post_invalid_signature_or_session_mismatch_fails(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """CSRF token signed for another session ID fails binding check with 403."""
    raw_token, _, _ = test_user_session
    client = TestClient(csrf_test_app)
    secret_key = "csrf-test-secret-key-at-least-32-chars-long"

    # Generate token bound to an unrelated session UUID
    foreign_csrf_token = generate_csrf_token(uuid4(), secret_key)

    response = client.post(
        "/protected-mutation",
        headers={
            "Origin": "http://localhost:3000",
            "X-CSRF-Token": foreign_csrf_token,
        },
        cookies={"uc_session": raw_token, "uc_csrf_token": foreign_csrf_token},
    )
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert "does not bind to current session" in response.json()["detail"]


def test_csrf_post_valid_bound_token_succeeds(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """Valid Origin, matching double-submit, and valid HMAC bound to current session succeeds."""
    raw_token, session_id, _ = test_user_session
    client = TestClient(csrf_test_app)
    secret_key = "csrf-test-secret-key-at-least-32-chars-long"

    valid_csrf = generate_csrf_token(session_id, secret_key)

    response = client.post(
        "/protected-mutation",
        headers={
            "Origin": "http://localhost:3000",
            "X-CSRF-Token": valid_csrf,
        },
        cookies={"uc_session": raw_token, "uc_csrf_token": valid_csrf},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "mutated"


def test_csrf_missing_secret_fails_closed(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """Missing dedicated CSRF secret must not fall back to the OTP secret."""
    raw_token, _, _ = test_user_session

    csrf_test_app.dependency_overrides[get_settings] = lambda: Settings(
        csrf_secret_key=None,
        csrf_trusted_origins=["http://localhost:3000"],
    )

    response = TestClient(csrf_test_app).post(
        "/protected-mutation",
        headers={"Origin": "http://localhost:3000"},
        cookies={"uc_session": raw_token},
    )

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json()["detail"] == "CSRF protection is not configured."


def test_csrf_empty_trusted_origins_fails_closed(
    csrf_test_app: FastAPI,
    test_user_session: tuple[str, str, SessionService],
) -> None:
    """An empty trusted-origin list must not enable implicit localhost trust."""
    raw_token, _, _ = test_user_session

    csrf_test_app.dependency_overrides[get_settings] = lambda: Settings(
        csrf_secret_key="csrf-test-secret-key-at-least-32-chars-long",
        csrf_trusted_origins=[],
    )

    response = TestClient(csrf_test_app).post(
        "/protected-mutation",
        headers={"Origin": "http://localhost:3000"},
        cookies={"uc_session": raw_token},
    )

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json()["detail"] == "CSRF protection is not configured."


def test_production_settings_reject_missing_csrf_secret() -> None:
    """Production settings require a dedicated CSRF signing secret."""
    with pytest.raises(ValueError, match="CSRF_SECRET_KEY"):
        Settings(
            environment="production",
            otp_hmac_secret="valid-production-otp-secret-" + "x" * 20,
            csrf_secret_key=None,
            csrf_trusted_origins=["https://app.example.com"],
        )


def test_production_settings_reject_empty_csrf_origins() -> None:
    """Production settings require explicitly configured trusted origins."""
    with pytest.raises(ValueError, match="CSRF_TRUSTED_ORIGINS"):
        Settings(
            environment="production",
            otp_hmac_secret="valid-production-otp-secret-" + "x" * 20,
            csrf_secret_key="valid-production-csrf-secret-" + "x" * 20,
            csrf_trusted_origins=[],
        )


def test_csrf_bearer_token_exempt_from_csrf_checks(
    csrf_test_app: FastAPI,
    csrf_db: Session,
) -> None:
    """Android Bearer authorization is exempt from cookie-based CSRF checks."""
    id_svc = IdentityService(csrf_db)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "csrf.bearer.user@example.com",
        is_verified=True,
    )
    id_svc.grant_role(user.id, RoleCode.DONOR, ScopeType.PLATFORM)
    csrf_db.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    service = SessionService(csrf_db)
    service.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    csrf_db.flush()
    sink.publish_after_commit()

    raw_token = sink.published_token
    assert raw_token is not None

    client = TestClient(csrf_test_app)

    # State-changing POST with Android Bearer token, NO Origin, NO CSRF cookies.
    response = client.post(
        "/protected-mutation",
        headers={"Authorization": f"Bearer {raw_token}"},
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.json()["status"] == "mutated"
