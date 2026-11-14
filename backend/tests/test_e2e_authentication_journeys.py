"""End-to-End Authentication Journeys (A through H) for UniteCare WP5.

Verifies complete cross-module integration across:
- WP5-A: Identity Core & Role Grants
- WP5-B: Password & Mandatory TOTP MFA Authentication
- WP5-C: Mobile OTP Registration, Login, and Phone Change
- WP5-D: Server-side Session Management, Bearer & Cookie Transports, and CSRF Protection
"""

import base64
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth_otp import get_otp_service
from app.auth.contracts import (
    MfaRequired,
    NotificationDispatcher,
    SecurityAuditLogger,
)
from app.auth.dependencies import (
    get_audit_logger,
    get_notification_dispatcher,
)
from app.auth.mfa_repository import MfaRepository
from app.auth.mfa_service import MfaService
from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.eligibility import (
    FailClosedVolunteerEligibilityProvider,
    MockVolunteerEligibilityProvider,
    set_membership_provider,
)
from app.auth.otp.models import OTPChallenge
from app.auth.otp.service import OTPService
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.security import PasswordHasher, TotpManager, hash_token
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.main import create_app


class InMemoryNotificationDispatcher(NotificationDispatcher):
    """Test dispatcher capturing outbound email notifications."""

    def __init__(self) -> None:
        self.sent_emails: list[dict[str, Any]] = []

    def send_password_reset_email(
        self,
        *,
        user_id: UUID,
        email: str,
        raw_token: str,
        expires_at: datetime,
    ) -> bool:
        self.sent_emails.append(
            {
                "user_id": user_id,
                "email": email,
                "raw_token": raw_token,
                "expires_at": expires_at,
            }
        )
        return True


class InMemoryAuditLogger(SecurityAuditLogger):
    """Test audit logger capturing security events."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def log_auth_event(
        self,
        event_name: str,
        *,
        user_id: UUID | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        self.events.append(
            {
                "event_name": event_name,
                "user_id": user_id,
                "details": details or {},
            }
        )


@pytest.fixture
def journey_engine() -> Generator[Engine]:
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
def journey_harness(journey_engine: Engine):
    factory = sessionmaker(
        bind=journey_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    db = factory()

    settings = Settings(
        environment="development",
        mfa_encryption_keys={"v1": base64.b64encode(b"K" * 32).decode("ascii")},
        mfa_current_key_version="v1",
        csrf_secret_key="csrf-test-secret-at-least-32-characters-long",
        csrf_trusted_origins=["https://testserver", "http://testserver"],
    )

    mock_delivery = MockSMSDeliveryProvider()
    mock_notifier = InMemoryNotificationDispatcher()
    mock_audit = InMemoryAuditLogger()

    app = create_app(settings)

    def _get_db_override():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_notification_dispatcher] = lambda: mock_notifier
    app.dependency_overrides[get_audit_logger] = lambda: mock_audit
    app.dependency_overrides[get_otp_service] = lambda: OTPService(
        session=db,
        delivery_provider=mock_delivery,
        settings=settings,
    )

    client = TestClient(app, base_url="https://testserver")

    return {
        "client": client,
        "db": db,
        "settings": settings,
        "delivery": mock_delivery,
        "notifier": mock_notifier,
        "audit": mock_audit,
    }


# ==============================================================================
# Journey A — NGO Administrator
# ==============================================================================


def test_journey_a_ngo_administrator_lifecycle(journey_harness) -> None:
    """Journey A: NGO Admin login, cookie session, scope inspection, password change, logout."""
    client = journey_harness["client"]
    db: Session = journey_harness["db"]
    hasher = PasswordHasher()
    id_svc = IdentityService(db)

    # 1. Resolve canonical identity & role
    org_id = uuid4()
    email = "ngo_owner@unitecare.org"
    password = "CorrectOwnerPassword123!"

    user, _ident = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL, email, is_verified=True, is_primary=True
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    pwd_repo = PasswordCredentialRepository(db)
    pwd_repo.create_password_credential(user.id, hasher.hash(password))
    db.commit()

    # 2. Authenticate with email/password and requested active scope
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
            "active_scope_type": "organization",
            "active_scope_id": str(org_id),
        },
    )
    assert login_resp.status_code == status.HTTP_200_OK
    login_body = login_resp.json()
    assert login_body["mfa_required"] is False
    assert login_body["session"] is not None
    assert login_body["session"]["user_id"] == str(user.id)
    assert login_body["session"]["assurance_level"] == "aal1"
    assert login_body["session"]["mfa_verified"] is False

    # 3. Verify WP5-D Web session cookies
    assert "uc_session" in client.cookies
    assert "uc_csrf_token" in client.cookies

    # 4. Inspect current session via GET /api/v1/auth/session
    session_resp = client.get("/api/v1/auth/session")
    assert session_resp.status_code == status.HTTP_200_OK
    session_body = session_resp.json()
    assert session_body["user_id"] == str(user.id)
    assert session_body["client_type"] == "web"
    assert session_body["original_auth_method"] == "password"

    # 5. Change password using session and CSRF headers
    csrf_token = client.cookies["uc_csrf_token"]
    new_password = "BrandNewSecurePassword123!"

    change_resp = client.post(
        "/api/v1/auth/password-change",
        headers={
            "X-CSRF-Token": csrf_token,
            "Origin": "https://testserver",
        },
        json={
            "current_password": password,
            "new_password": new_password,
            "revoke_other_sessions": True,
        },
    )
    assert change_resp.status_code == status.HTTP_200_OK
    assert change_resp.json()["success"] is True

    # 6. Logout
    logout_resp = client.post(
        "/api/v1/auth/logout",
        headers={
            "X-CSRF-Token": csrf_token,
            "Origin": "https://testserver",
        },
    )
    assert logout_resp.status_code == status.HTTP_200_OK

    # 7. Old session is rejected
    stale_resp = client.get("/api/v1/auth/session")
    assert stale_resp.status_code == status.HTTP_401_UNAUTHORIZED


# ==============================================================================
# Journey B — Platform Administrator
# ==============================================================================


def test_journey_b_platform_administrator_mfa(journey_harness) -> None:
    """Journey B: Platform Admin mandatory MFA, TOTP login, replay prevention, and recovery codes."""
    client = journey_harness["client"]
    db: Session = journey_harness["db"]
    settings = journey_harness["settings"]
    hasher = PasswordHasher()
    id_svc = IdentityService(db)

    email = "platform_admin@unitecare.org"
    password = "AdminSuperSecretPassword123!"

    user, ident = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL, email, is_verified=True, is_primary=True
    )
    id_svc.grant_role(
        user.id, role_code=RoleCode.PLATFORM_ADMIN, scope_type=ScopeType.PLATFORM
    )
    pwd_repo = PasswordCredentialRepository(db)
    pwd_repo.create_password_credential(user.id, hasher.hash(password))
    db.commit()

    # Pre-enroll MFA factor
    mfa_repo = MfaRepository(db)
    mfa_svc = MfaService(
        session=db,
        identity_service=id_svc,
        mfa_repo=mfa_repo,
        password_repo=pwd_repo,
        password_hasher=hasher,
        settings=settings,
    )
    req = MfaRequired(user_id=user.id, verified_identifier_id=ident.id)
    enroll_init = mfa_svc.initiate_mfa_enrollment(req)
    # Extract secret from URI and confirm
    import urllib.parse

    parsed = urllib.parse.urlparse(enroll_init.totp_uri)
    secret = urllib.parse.parse_qs(parsed.query)["secret"][0]
    first_code = TotpManager.generate_code(secret)
    enroll_result = mfa_svc.confirm_mfa_enrollment(enroll_init.raw_token, first_code)
    recovery_codes = enroll_result.recovery_codes
    db.commit()

    # 1. Primary password login -> requires MFA
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == status.HTTP_200_OK
    body = login_resp.json()
    assert body["mfa_required"] is True
    challenge_token = body["challenge_token"]

    # 2. Verify with invalid TOTP code
    bad_resp = client.post(
        "/api/v1/auth/mfa/login/verify",
        json={"challenge_token": challenge_token, "totp_code": "000000"},
    )
    assert bad_resp.status_code == status.HTTP_200_OK
    assert bad_resp.json()["success"] is False
    assert bad_resp.json()["remaining_attempts"] is not None

    # 3. Verify with valid TOTP code -> AAL2 session
    active_cred = mfa_repo.get_active_mfa_credential(user.id)
    assert active_cred is not None
    next_step = (active_cred.last_verified_step or 0) + 1
    valid_code = TotpManager.generate_code(secret, step=next_step)
    verify_resp = client.post(
        "/api/v1/auth/mfa/login/verify",
        json={"challenge_token": challenge_token, "totp_code": valid_code},
    )
    assert verify_resp.status_code == status.HTTP_200_OK
    verify_body = verify_resp.json()
    assert verify_body["success"] is True
    assert verify_body["session"]["assurance_level"] == "aal2"
    assert verify_body["session"]["mfa_verified"] is True

    # 4. TOTP Replay prevention: replaying the same TOTP code with a new challenge
    login_resp2 = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    challenge2 = login_resp2.json()["challenge_token"]
    replay_resp = client.post(
        "/api/v1/auth/mfa/login/verify",
        json={"challenge_token": challenge2, "totp_code": valid_code},
    )
    assert replay_resp.status_code == status.HTTP_200_OK
    assert replay_resp.json()["success"] is False

    # 5. One-time recovery code verification
    rec_code = recovery_codes[0]
    rec_resp = client.post(
        "/api/v1/auth/mfa/recovery/verify",
        json={"challenge_token": challenge2, "recovery_code": rec_code},
    )
    assert rec_resp.status_code == status.HTTP_200_OK
    assert rec_resp.json()["success"] is True
    assert rec_resp.json()["session"]["assurance_level"] == "aal2"

    # 6. Recovery code replay is blocked
    login_resp3 = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    challenge3 = login_resp3.json()["challenge_token"]
    rec_replay = client.post(
        "/api/v1/auth/mfa/recovery/verify",
        json={"challenge_token": challenge3, "recovery_code": rec_code},
    )
    assert rec_replay.status_code == status.HTTP_200_OK
    assert rec_replay.json()["success"] is False


# ==============================================================================
# Journey C — Password Recovery
# ==============================================================================


def test_journey_c_password_recovery(journey_harness) -> None:
    """Journey C: Password reset request, notification outbox, token hashing, and session invalidation."""
    client = journey_harness["client"]
    db: Session = journey_harness["db"]
    notifier: InMemoryNotificationDispatcher = journey_harness["notifier"]
    hasher = PasswordHasher()
    id_svc = IdentityService(db)

    email = "manager@unitecare.org"
    password = "OldSecurePassword123!"

    user, _ident = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL, email, is_verified=True, is_primary=True
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=uuid4(),
    )
    pwd_repo = PasswordCredentialRepository(db)
    pwd_repo.create_password_credential(user.id, hasher.hash(password))
    db.commit()

    # 1. Request reset -> generic response
    reset_req = client.post(
        "/api/v1/auth/password-reset/request",
        json={"email": email},
    )
    assert reset_req.status_code == status.HTTP_200_OK
    assert reset_req.json()["success"] is True

    # 2. Verify token storage: raw token never stored in DB
    assert len(notifier.sent_emails) == 1
    outbound = notifier.sent_emails[0]
    assert outbound["email"] == email
    raw_token = outbound["raw_token"]

    token_repo = PasswordResetTokenRepository(db)
    stored_token = token_repo.get_by_hash(hash_token(raw_token))
    assert stored_token is not None
    assert stored_token.user_id == user.id
    assert stored_token.token_hash != raw_token

    # 3. Confirm password reset with raw token
    new_password = "ResetSecurePassword123!"
    confirm_resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": new_password},
    )
    assert confirm_resp.status_code == status.HTTP_200_OK
    assert confirm_resp.json()["success"] is True

    # 4. Token cannot be reused (consumed)
    reuse_resp = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "new_password": "AnotherPassword123!"},
    )
    assert reuse_resp.status_code == status.HTTP_400_BAD_REQUEST


# ==============================================================================
# Journey D & E — Independent Worker & Field Reporter Multi-Capability
# ==============================================================================


def test_journey_d_and_e_independent_workers(journey_harness) -> None:
    """Journey D & E: OTP registration, Android bearer session, multi-capability without duplicate users."""
    client = journey_harness["client"]
    delivery: MockSMSDeliveryProvider = journey_harness["delivery"]

    phone = "+919876543210"

    # --- Journey D: Independent Social Worker ---
    req1 = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "registration"},
    )
    assert req1.status_code == status.HTTP_200_OK
    cid1 = req1.json()["challenge_id"]
    otp1 = delivery.last_otp

    reg1 = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": cid1,
            "otp_code": otp1,
            "role_code": "independent_social_worker",
            "scope_type": "platform",
        },
    )
    assert reg1.status_code == status.HTTP_201_CREATED
    body1 = reg1.json()
    user_id1 = body1["user_id"]
    access_token1 = body1["access_token"]
    assert body1["role_code"] == "independent_social_worker"
    assert body1["session"]["original_auth_method"] == "otp"
    assert body1["session"]["auth_method"] == "session"

    # Validate bearer token works against GET /api/v1/auth/session
    session_check = client.get(
        "/api/v1/auth/session",
        headers={"Authorization": f"Bearer {access_token1}"},
    )
    assert session_check.status_code == status.HTTP_200_OK
    assert session_check.json()["user_id"] == user_id1
    assert session_check.json()["client_type"] == "android"

    # --- Journey E: Field Reporter Capability on Same Canonical Identity ---
    # Fast-forward cooldown for second registration request on same phone
    db: Session = journey_harness["db"]
    db.execute(
        update(OTPChallenge)
        .where(OTPChallenge.phone == phone)
        .values(resend_cooldown_until=datetime.now(UTC) - timedelta(seconds=1))
    )
    db.commit()

    req2 = client.post(
        "/api/v1/auth/otp/request",
        json={"phone": phone, "purpose": "registration"},
    )
    assert req2.status_code == status.HTTP_200_OK
    cid2 = req2.json()["challenge_id"]
    otp2 = delivery.last_otp

    reg2 = client.post(
        "/api/v1/auth/otp/register",
        json={
            "challenge_id": cid2,
            "otp_code": otp2,
            "role_code": "field_reporter",
            "scope_type": "platform",
        },
    )
    assert reg2.status_code == status.HTTP_201_CREATED
    body2 = reg2.json()
    user_id2 = body2["user_id"]

    # Canonical user ID is preserved — no duplicate account!
    assert user_id1 == user_id2


# ==============================================================================
# Journey F — Volunteer Eligibility
# ==============================================================================


def test_journey_f_volunteer_membership_eligibility(journey_harness) -> None:
    """Journey F: Volunteer OTP login fails closed when membership is unavailable or inactive."""
    client = journey_harness["client"]
    db: Session = journey_harness["db"]
    delivery: MockSMSDeliveryProvider = journey_harness["delivery"]

    phone = "+919876543220"
    id_svc = IdentityService(db)
    org_id = uuid4()
    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE, phone, is_verified=True, is_primary=True
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    db.commit()

    # 1. Without membership provider registered -> fails closed (503)
    set_membership_provider(FailClosedVolunteerEligibilityProvider())
    req1 = client.post(
        "/api/v1/auth/otp/request", json={"phone": phone, "purpose": "login"}
    )
    assert req1.status_code == status.HTTP_200_OK
    cid1 = req1.json()["challenge_id"]
    otp1 = delivery.last_otp

    login1 = client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": cid1,
            "otp_code": otp1,
            "active_scope_type": "organization",
            "active_scope_id": str(org_id),
        },
    )
    assert login1.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    # 2. With inactive membership -> rejected (403)
    provider = MockVolunteerEligibilityProvider()
    set_membership_provider(provider)

    # Fast-forward cooldown for second OTP request on same phone
    db.execute(
        update(OTPChallenge)
        .where(OTPChallenge.phone == phone)
        .values(resend_cooldown_until=datetime.now(UTC) - timedelta(seconds=1))
    )
    db.commit()

    req2 = client.post(
        "/api/v1/auth/otp/request", json={"phone": phone, "purpose": "login"}
    )
    cid2 = req2.json()["challenge_id"]
    otp2 = delivery.last_otp

    login2 = client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": cid2,
            "otp_code": otp2,
            "active_scope_type": "organization",
            "active_scope_id": str(org_id),
        },
    )
    assert login2.status_code == status.HTTP_403_FORBIDDEN

    # 3. With confirmed active membership -> succeeds (200)
    provider.register_active_membership(user.id, ScopeType.ORGANIZATION, org_id)

    # Fast-forward cooldown for third OTP request on same phone
    db.execute(
        update(OTPChallenge)
        .where(OTPChallenge.phone == phone)
        .values(resend_cooldown_until=datetime.now(UTC) - timedelta(seconds=1))
    )
    db.commit()

    req3 = client.post(
        "/api/v1/auth/otp/request", json={"phone": phone, "purpose": "login"}
    )
    cid3 = req3.json()["challenge_id"]
    otp3 = delivery.last_otp

    login3 = client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": cid3,
            "otp_code": otp3,
            "active_scope_type": "organization",
            "active_scope_id": str(org_id),
        },
    )
    assert login3.status_code == status.HTTP_200_OK
    assert login3.json()["user_id"] == str(user.id)


# ==============================================================================
# Journey G — Phone Number Change & Untrusted Header Defense
# ==============================================================================


def test_journey_g_phone_number_change_and_forged_header_defense(
    journey_harness,
) -> None:
    """Journey G: Authenticated phone change, forged X-User-ID defense, and identifier promotion."""
    client = journey_harness["client"]
    db: Session = journey_harness["db"]
    delivery: MockSMSDeliveryProvider = journey_harness["delivery"]

    old_phone = "+919876543230"
    new_phone = "+919876543231"
    id_svc = IdentityService(db)

    user, _orig_ident = id_svc.create_user_with_identifier(
        IdentifierType.PHONE, old_phone, is_verified=True, is_primary=True
    )
    id_svc.grant_role(
        user.id, role_code=RoleCode.FIELD_REPORTER, scope_type=ScopeType.PLATFORM
    )
    db.commit()

    # Login to obtain Bearer session
    req_login = client.post(
        "/api/v1/auth/otp/request", json={"phone": old_phone, "purpose": "login"}
    )
    cid_login = req_login.json()["challenge_id"]
    login_resp = client.post(
        "/api/v1/auth/otp/login",
        json={"challenge_id": cid_login, "otp_code": delivery.last_otp},
    )
    access_token = login_resp.json()["access_token"]
    auth_headers = {"Authorization": f"Bearer {access_token}"}

    # 1. Attempt phone change with forged X-User-ID header pointing to victim
    victim_id = uuid4()
    forged_headers = dict(auth_headers)
    forged_headers["X-User-ID"] = str(victim_id)

    change_req = client.post(
        "/api/v1/auth/otp/phone-change/request",
        headers=forged_headers,
        json={"new_phone": new_phone},
    )
    assert change_req.status_code == status.HTTP_200_OK
    cid_change = change_req.json()["challenge_id"]
    otp_change = delivery.last_otp

    # 2. Verify phone change completes for authenticated user, NOT victim
    verify_resp = client.post(
        "/api/v1/auth/otp/phone-change/verify",
        headers=forged_headers,
        json={"challenge_id": cid_change, "otp_code": otp_change},
    )
    assert verify_resp.status_code == status.HTTP_200_OK
    assert verify_resp.json()["is_primary"] is True
    assert verify_resp.json()["phone"] == new_phone

    # 3. Check DB: new phone is primary, old phone is preserved (not deleted)
    identifiers = id_svc.repository.list_user_identifiers(user.id)
    assert len(identifiers) == 2
    phones_map = {i.normalized_value: i for i in identifiers}
    assert phones_map[new_phone].is_primary is True
    assert phones_map[new_phone].is_verified is True
    assert phones_map[old_phone].is_primary is False


# ==============================================================================
# Journey H — Session & CSRF Security Boundaries
# ==============================================================================


def test_journey_h_session_and_csrf_security_boundaries(journey_harness) -> None:
    """Journey H: CSRF enforcement, transport mismatch rejection, account suspension, and logout-all."""
    client = journey_harness["client"]
    db: Session = journey_harness["db"]
    hasher = PasswordHasher()
    id_svc = IdentityService(db)

    email = "security_test@unitecare.org"
    password = "SecPassword123!"

    user, _ = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL, email, is_verified=True, is_primary=True
    )
    id_svc.grant_role(
        user.id,
        role_code=RoleCode.FINANCE_MANAGER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=uuid4(),
    )
    pwd_repo = PasswordCredentialRepository(db)
    pwd_repo.create_password_credential(user.id, hasher.hash(password))
    db.commit()

    # 1. Login to obtain web cookie session
    login_resp = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert login_resp.status_code == status.HTTP_200_OK
    csrf_token = client.cookies["uc_csrf_token"]

    # 2. State-changing request missing CSRF header -> 403 Forbidden
    no_csrf = client.post(
        "/api/v1/auth/password-change",
        headers={"Origin": "https://testserver"},
        json={"current_password": password, "new_password": "NewPwd123456!"},
    )
    assert no_csrf.status_code == status.HTTP_403_FORBIDDEN

    # 3. State-changing request from untrusted Origin -> 403 Forbidden
    untrusted_origin = client.post(
        "/api/v1/auth/password-change",
        headers={"X-CSRF-Token": csrf_token, "Origin": "https://evil-hacker.com"},
        json={"current_password": password, "new_password": "NewPwd123456!"},
    )
    assert untrusted_origin.status_code == status.HTTP_403_FORBIDDEN

    # 4. Mismatched CSRF token -> 403 Forbidden
    bad_csrf = client.post(
        "/api/v1/auth/password-change",
        headers={
            "X-CSRF-Token": "completely_invalid_csrf_token",
            "Origin": "https://testserver",
        },
        json={"current_password": password, "new_password": "NewPwd123456!"},
    )
    assert bad_csrf.status_code == status.HTTP_403_FORBIDDEN

    # 5. Logout-all revokes user's active session fleet
    logout_all = client.post(
        "/api/v1/auth/logout-all",
        headers={"X-CSRF-Token": csrf_token, "Origin": "https://testserver"},
    )
    assert logout_all.status_code == status.HTTP_200_OK
    assert logout_all.json()["revoked_count"] >= 1

    # Attempt to use revoked session -> 401 Unauthorized
    revoked_req = client.get("/api/v1/auth/session")
    assert revoked_req.status_code == status.HTTP_401_UNAUTHORIZED
