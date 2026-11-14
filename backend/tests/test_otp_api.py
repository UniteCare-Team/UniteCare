"""Contract and integration tests for WP5-C Mobile OTP API endpoints."""

from collections.abc import Generator
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth_otp import get_otp_service
from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.eligibility import MockVolunteerEligibilityProvider
from app.auth.otp.recovery import MockRecoveryAuthorizer
from app.auth.otp.service import OTPService
from app.auth.otp.session_handoff import MockSessionIssuer
from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.identity.enums import AccountStatus, IdentifierType, RoleCode, ScopeType
from app.identity.service import IdentityService
from app.main import create_app


@pytest.fixture
def api_engine() -> Generator[Engine]:
    """Provide an isolated in-memory SQLite engine supporting concurrent threads."""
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
def api_session_factory(api_engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=api_engine, autoflush=False, autocommit=False)


@pytest.fixture
def api_db_session(api_session_factory: sessionmaker[Session]) -> Generator[Session]:
    session = api_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def mock_delivery() -> MockSMSDeliveryProvider:
    return MockSMSDeliveryProvider()


@pytest.fixture
def mock_membership() -> MockVolunteerEligibilityProvider:
    return MockVolunteerEligibilityProvider()


@pytest.fixture
def mock_session_issuer() -> MockSessionIssuer:
    return MockSessionIssuer()


@pytest.fixture
def mock_recovery_authorizer() -> MockRecoveryAuthorizer:
    return MockRecoveryAuthorizer()


@pytest.fixture
def otp_app(
    api_session_factory: sessionmaker[Session],
    mock_delivery: MockSMSDeliveryProvider,
    mock_membership: MockVolunteerEligibilityProvider,
    mock_session_issuer: MockSessionIssuer,
    mock_recovery_authorizer: MockRecoveryAuthorizer,
) -> FastAPI:
    """Create a FastAPI app with overridden dependencies."""
    app = create_app()

    settings = Settings(
        otp_length=6,
        otp_expiry_seconds=300,
        otp_max_attempts=5,
        otp_resend_cooldown_seconds=30,
    )

    def override_get_db() -> Generator[Session]:
        session = api_session_factory()
        try:
            yield session
        finally:
            session.close()

    def override_get_otp_service(
        db: Annotated[Session, Depends(get_db)],
    ) -> OTPService:
        return OTPService(
            session=db,
            settings=settings,
            delivery_provider=mock_delivery,
            membership_provider=mock_membership,
            session_issuer=mock_session_issuer,
            recovery_authorizer=mock_recovery_authorizer,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_otp_service] = override_get_otp_service
    return app


@pytest.fixture
def client(otp_app: FastAPI) -> Generator[TestClient]:
    with TestClient(otp_app) as c:
        yield c


def test_request_otp_endpoint_success(
    client: TestClient,
    mock_delivery: MockSMSDeliveryProvider,
) -> None:
    """POST /api/v1/auth/otp/request returns HTTP 200 and challenge details."""
    response = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876543210", "purpose": "registration"},
    )
    assert response.status_code == status.HTTP_200_OK
    data = response.json()
    assert data["status"] == "ok"
    assert "challenge_id" in data
    assert data["resend_cooldown_seconds"] == 30
    assert data["expires_in_seconds"] == 300
    assert mock_delivery.last_otp is not None


def test_request_otp_invalid_phone_format(client: TestClient) -> None:
    """POST /api/v1/auth/otp/request rejects numbers without '+' prefix."""
    response = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "9876543210", "purpose": "registration"},
    )
    assert response.status_code in (422, status.HTTP_400_BAD_REQUEST)


def test_login_flow_endpoint(
    client: TestClient,
    api_db_session: Session,
    mock_delivery: MockSMSDeliveryProvider,
) -> None:
    """POST /api/v1/auth/otp/login authenticates user and returns session."""
    id_svc = IdentityService(api_db_session)
    phone = "+919876543210"

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.FIELD_REPORTER,
        scope_type=ScopeType.PLATFORM,
    )
    api_db_session.commit()

    # 1. Request OTP
    req_resp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "login"},
    )
    assert req_resp.status_code == status.HTTP_200_OK
    cid = req_resp.json()["challenge_id"]
    otp_code = mock_delivery.last_otp
    assert otp_code is not None

    # 2. Login with OTP
    login_resp = client.post(
        "/api/v1/auth/otp/login",
        json={"challenge_id": cid, "otp_code": otp_code},
    )
    assert login_resp.status_code == status.HTTP_200_OK
    body = login_resp.json()
    assert body["status"] == "ok"
    assert body["user_id"] == str(user.id)
    assert body["auth_method"] == "otp"
    assert body["assurance_level"] == "aal1"
    assert body["mfa_verified"] is False
    assert "field_reporter" in body["roles"]
    assert body["session"] is not None
    assert body["session"]["auth_method"] == "otp"
    assert body["session"]["auth_method"] == "session"
    assert body["session"]["original_auth_method"] == "otp"
    assert isinstance(body["access_token"], str)
    assert len(body["access_token"]) >= 32


def test_login_wrong_otp_returns_400(
    client: TestClient,
    api_db_session: Session,
) -> None:
    """POST /api/v1/auth/otp/login with wrong code returns 400 Bad Request."""
    id_svc = IdentityService(api_db_session)
    phone = "+919876543210"
    id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        is_verified=True,
        is_primary=True,
    )
    api_db_session.commit()

    req_resp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "login"},
    )
    cid = req_resp.json()["challenge_id"]

    login_resp = client.post(
        "/api/v1/auth/otp/login",
        json={"challenge_id": cid, "otp_code": "000000"},
    )
    assert login_resp.status_code == status.HTTP_400_BAD_REQUEST
    assert "Invalid OTP code" in login_resp.json()["detail"]


def test_login_blocked_account_returns_403(
    client: TestClient,
    api_db_session: Session,
) -> None:
    """POST /api/v1/auth/otp/request for suspended account returns 403 Forbidden."""
    id_svc = IdentityService(api_db_session)
    phone = "+919876543210"
    id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        phone,
        status=AccountStatus.SUSPENDED,
        is_verified=True,
        is_primary=True,
    )
    api_db_session.commit()

    resp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "login"},
    )
    assert resp.status_code == status.HTTP_403_FORBIDDEN


def test_register_endpoint(
    client: TestClient,
    mock_delivery: MockSMSDeliveryProvider,
) -> None:
    """POST /api/v1/auth/otp/register creates user, assigns role, and returns 201."""
    phone = "+919876543210"
    req_resp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "registration"},
    )
    cid = req_resp.json()["challenge_id"]
    otp_code = mock_delivery.last_otp

    reg_resp = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": cid,
            "otp_code": otp_code,
            "role_code": "independent_social_worker",
            "scope_type": "platform",
        },
    )
    assert reg_resp.status_code == status.HTTP_201_CREATED
    data = reg_resp.json()
    assert data["status"] == "ok"
    assert data["role_code"] == "independent_social_worker"
    assert data["scope_type"] == "platform"
    assert data["phone"] == phone
    assert data["session"] is not None
    assert isinstance(data["access_token"], str)
    assert len(data["access_token"]) >= 32


def test_register_privileged_role_forbidden(
    client: TestClient,
    mock_delivery: MockSMSDeliveryProvider,
) -> None:
    """POST /api/v1/auth/otp/register rejects self-assignment of privileged role with 403."""
    phone = "+919876543210"
    req_resp = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "registration"},
    )
    cid = req_resp.json()["challenge_id"]
    otp_code = mock_delivery.last_otp

    reg_resp = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": cid,
            "otp_code": otp_code,
            "role_code": "platform_admin",
            "scope_type": "platform",
        },
    )
    assert reg_resp.status_code == status.HTTP_403_FORBIDDEN


def test_phone_change_endpoints(
    client: TestClient,
    api_db_session: Session,
    mock_delivery: MockSMSDeliveryProvider,
) -> None:
    """Phone change endpoints require authenticated user, send OTP, and commit update."""
    id_svc = IdentityService(api_db_session)
    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
        is_primary=True,
    )
    api_db_session.commit()

    # Request without auth fails with 401
    id_svc.grant_role(user.id, RoleCode.FIELD_REPORTER, ScopeType.PLATFORM)
    api_db_session.commit()

    # Requests without a session or with only a forged user ID fail with 401.
    unauth_resp = client.post(
        "/api/v1/auth/otp/phone-change/request",
        json={"new_phone": "+919876543211"},
    )
    assert unauth_resp.status_code == status.HTTP_401_UNAUTHORIZED

    # Request with auth succeeds
    auth_headers = {"X-User-ID": str(user.id)}
    forged_header_resp = client.post(
        "/api/v1/auth/otp/phone-change/request",
        json={"new_phone": "+919876543211"},
        headers={"X-User-ID": str(user.id)},
    )
    assert forged_header_resp.status_code == status.HTTP_401_UNAUTHORIZED

    # Authenticate through OTP and use the issued opaque Android bearer token.
    login_request = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876543210", "purpose": "login"},
    )
    assert login_request.status_code == status.HTTP_200_OK
    login_otp = mock_delivery.last_otp
    assert login_otp is not None

    login_resp = client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": login_request.json()["challenge_id"],
            "otp_code": login_otp,
        },
    )
    assert login_resp.status_code == status.HTTP_200_OK
    access_token = login_resp.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    req_resp = client.post(
        "/api/v1/auth/otp/phone-change/request",
        json={"new_phone": "+919876543211"},
        headers=auth_headers,
    )
    assert req_resp.status_code == status.HTTP_200_OK
    cid = req_resp.json()["challenge_id"]
    otp_code = mock_delivery.last_otp

    # Verify phone change
    verify_resp = client.post(
        "/api/v1/auth/otp/phone-change/verify",
        json={"challenge_id": cid, "otp_code": otp_code},
        headers=auth_headers,
    )
    assert verify_resp.status_code == status.HTTP_200_OK
    assert verify_resp.json()["is_primary"] is True
    assert verify_resp.json()["phone"] == "+919876543211"


def test_recovery_endpoints(
    client: TestClient,
    api_db_session: Session,
    mock_delivery: MockSMSDeliveryProvider,
    mock_recovery_authorizer: MockRecoveryAuthorizer,
) -> None:
    """Account recovery endpoints verify authorizer credentials and promote new phone."""
    id_svc = IdentityService(api_db_session)
    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876543210",
        is_verified=True,
        is_primary=True,
    )
    api_db_session.commit()

    recovery_token = "valid-rec-token-123"
    new_phone = "+919876543215"
    mock_recovery_authorizer.register_authorization(user.id, recovery_token, new_phone)

    # 1. Recovery request
    req_resp = client.post(
        "/api/v1/auth/otp/recovery/request",
        json={
            "user_id": str(user.id),
            "new_phone": new_phone,
            "recovery_token": recovery_token,
        },
    )
    assert req_resp.status_code == status.HTTP_200_OK
    cid = req_resp.json()["challenge_id"]
    otp_code = mock_delivery.last_otp

    # 2. Recovery verify
    verify_resp = client.post(
        "/api/v1/auth/otp/recovery/verify",
        json={
            "user_id": str(user.id),
            "challenge_id": cid,
            "otp_code": otp_code,
            "recovery_token": recovery_token,
        },
    )
    assert verify_resp.status_code == status.HTTP_200_OK
    assert verify_resp.json()["phone"] == new_phone
    assert verify_resp.json()["is_primary"] is True


def test_sms_delivery_failure_maps_to_502(
    client: TestClient,
    mock_delivery: MockSMSDeliveryProvider,
) -> None:
    """SMS delivery provider failure maps to HTTP 502 Bad Gateway."""
    mock_delivery.simulate_failure = True
    response = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876543210", "purpose": "registration"},
    )
    assert response.status_code == status.HTTP_502_BAD_GATEWAY
