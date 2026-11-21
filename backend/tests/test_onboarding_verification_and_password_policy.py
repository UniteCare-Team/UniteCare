"""Comprehensive tests for password policy (8-char minimum), controlled staging verification,
registration 503 safety, production fail-closed guards, and full onboarding lifecycle isolation.
"""

import base64
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.exceptions import PasswordPolicyViolationError
from app.auth.repository import PasswordCredentialRepository
from app.auth.schemas import (
    InvitationSetupRequest,
    PasswordChangeRequestSchema,
    PasswordResetConfirmSchema,
)
from app.auth.security import PasswordHasher, validate_password_policy
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    RoleGrantDTO,
    ScopeContext,
    ScopeType,
)
from app.identity.models import UserAccount, UserIdentifier
from app.main import create_app
from app.onboarding.applicant_provisioner import (
    AdminVerificationDisabledError,
    OnboardingApplicantProvisioner,
)
from app.onboarding.dependencies import (
    get_file_storage,
    require_authenticated_applicant,
    require_platform_admin,
)
from app.onboarding.models import ApplicantEmailVerificationChallenge
from app.onboarding.schemas import ApplicantRegistrationRequest
from app.onboarding.supabase_storage import StorageProviderError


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
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(sqlite_engine: Engine) -> Session:
    factory = sessionmaker(bind=sqlite_engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()


def _make_principal(
    user_id,
    role: RoleCode | None = None,
    scope_type: ScopeType = ScopeType.PLATFORM,
    aal: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
    mfa_verified: bool = False,
) -> AuthenticatedPrincipal:
    grants = ()
    active_scope = None
    if role is not None:
        scope = ScopeContext(
            scope_type=scope_type,
            scope_id=None if scope_type == ScopeType.PLATFORM else uuid4(),
        )
        grants = (
            RoleGrantDTO(
                grant_id=uuid4(),
                role_code=role,
                scope=scope,
                granted_at=datetime.now(UTC),
            ),
        )
        active_scope = scope
    return AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=aal,
        mfa_verified=mfa_verified,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=grants,
        active_scope=active_scope,
        authenticated_at=datetime.now(UTC),
    )


# ==============================================================================
# 1. Password Policy Consistency (7 rejected, 8 accepted, 9 accepted, no trimming)
# ==============================================================================


def test_password_policy_boundary_7_8_9_and_128_129_and_no_trim() -> None:
    """Validate 8-char min, 128-char max, and zero silent trimming across validator and schemas."""
    settings = Settings(environment="test")
    assert settings.auth_password_min_length == 8
    assert settings.auth_password_max_length == 128

    # 7 characters -> rejected
    with pytest.raises(PasswordPolicyViolationError, match="at least 8 characters"):
        validate_password_policy("1234567")

    # 8 characters -> accepted (including spaces preserved without trimming)
    validate_password_policy("12345678")
    validate_password_policy(" 123456 ")

    # 9 characters -> accepted
    validate_password_policy("123456789")

    # 128 characters -> accepted; 129 characters -> rejected
    validate_password_policy("a" * 128)
    with pytest.raises(PasswordPolicyViolationError, match="exceed 128 characters"):
        validate_password_policy("a" * 129)

    # All Pydantic schemas enforce min_length=8 consistently and do NOT trim passwords
    with pytest.raises(PydanticValidationError):
        ApplicantRegistrationRequest(
            email="u@example.org", password="1234567", full_name="Test User"
        )
    req_8 = ApplicantRegistrationRequest(
        email="  u@example.org  ", password=" 123456 ", full_name="  Test User  "
    )
    assert req_8.email == "u@example.org"
    assert req_8.full_name == "Test User"
    assert req_8.password == " 123456 "  # Not trimmed!

    for schema_cls, kwargs_7, kwargs_8, kwargs_9 in [
        (
            PasswordResetConfirmSchema,
            {"token": "tok", "new_password": "1234567"},
            {"token": "tok", "new_password": "12345678"},
            {"token": "tok", "new_password": "123456789"},
        ),
        (
            PasswordChangeRequestSchema,
            {"current_password": "oldpassword", "new_password": "1234567"},
            {"current_password": "oldpassword", "new_password": "12345678"},
            {"current_password": "oldpassword", "new_password": "123456789"},
        ),
        (
            InvitationSetupRequest,
            {"token": "tok", "password": "1234567"},
            {"token": "tok", "password": "12345678"},
            {"token": "tok", "password": "123456789"},
        ),
    ]:
        with pytest.raises(PydanticValidationError):
            schema_cls(**kwargs_7)
        assert schema_cls(**kwargs_8) is not None
        assert schema_cls(**kwargs_9) is not None


def test_registration_endpoint_password_boundary_7_8_9(db_session: Session) -> None:
    """HTTP /api/v1/onboarding/register rejects 7 chars (422) and accepts 8 & 9 chars (201)."""
    settings = Settings(
        environment="development",
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    app = create_app(settings=settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        r7 = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "p7@example.org",
                "password": "1234567",
                "full_name": "Seven Char",
            },
        )
        assert r7.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

        r8 = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "p8@example.org",
                "password": " 123456 ",
                "full_name": "Eight Char",
            },
        )
        assert r8.status_code == status.HTTP_201_CREATED

        r9 = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "p9@example.org",
                "password": "123456789",
                "full_name": "Nine Char",
            },
        )
        assert r9.status_code == status.HTTP_201_CREATED


# ==============================================================================
# 2. Production Fail-Closed Guards & Registration 503 Zero-Partial-State
# ==============================================================================


def test_admin_verification_strictly_forbidden_in_production_settings() -> None:
    """Enabling ALLOW_ADMIN_APPLICANT_VERIFICATION in production fails closed at startup."""
    valid_key_b64 = base64.b64encode(b"k" * 32).decode("ascii")
    with pytest.raises(
        ValueError,
        match="ALLOW_ADMIN_APPLICANT_VERIFICATION is strictly forbidden in 'production'",
    ):
        Settings(
            environment="production",
            allow_admin_applicant_verification=True,
            email_backend="resend",
            otp_delivery_provider="twilio",
            otp_hmac_secret="s" * 40,
            csrf_secret_key="c" * 40,
            rate_limit_hmac_secret="r" * 40,
            csrf_trusted_origins=["https://portal.unitecare.org"],
            mfa_encryption_keys={"v1": valid_key_b64},
        )


def test_registration_503_leaves_zero_partial_records_and_retries_cleanly(
    db_session: Session,
) -> None:
    """When verification channel is unavailable, HTTP 503 returns structured VERIFICATION_UNAVAILABLE
    and leaves 0 partial DB rows across retries."""
    staging_settings = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=False,
    )
    app = create_app(settings=staging_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: staging_settings

    payload = {
        "email": "retry.probe@example.org",
        "password": "Valid8Ch",
        "full_name": "Probe Applicant",
    }

    with TestClient(app) as client:
        for _ in range(2):
            resp = client.post("/api/v1/onboarding/register", json=payload)
            assert resp.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
            body = resp.json()
            assert body["error_code"] == "VERIFICATION_UNAVAILABLE"
            assert "Email delivery service is currently unavailable" in body["detail"]
            assert (
                resp.headers.get("X-UniteCare-Error-Code") == "VERIFICATION_UNAVAILABLE"
            )

    # Zero partial records created in DB
    challenges = (
        db_session.execute(select(ApplicantEmailVerificationChallenge)).scalars().all()
    )
    users = db_session.execute(select(UserAccount)).scalars().all()
    assert len(challenges) == 0
    assert len(users) == 0


def test_admin_verification_endpoints_blocked_when_disabled_or_non_admin(
    db_session: Session,
) -> None:
    """Admin pending-applicant endpoints return 403 when disabled, and 403 for non-admins."""
    staging_disabled = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=False,
    )
    admin_principal = _make_principal(
        uuid4(),
        role=RoleCode.PLATFORM_ADMIN,
        aal=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
    )

    app = create_app(settings=staging_disabled)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: staging_disabled
    app.dependency_overrides[require_platform_admin] = lambda: admin_principal

    with TestClient(app) as client:
        list_resp = client.get("/api/v1/onboarding/admin/pending-applicants")
        assert list_resp.status_code == status.HTTP_403_FORBIDDEN
        assert list_resp.json()["error_code"] == "ADMIN_VERIFICATION_DISABLED"

        verify_resp = client.post(
            f"/api/v1/onboarding/admin/pending-applicants/{uuid4()}/verify"
        )
        assert verify_resp.status_code == status.HTTP_403_FORBIDDEN
        assert verify_resp.json()["error_code"] == "ADMIN_VERIFICATION_DISABLED"

    # Also verify non-admin cannot call endpoints even when staging mode IS enabled
    staging_enabled = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=True,
    )
    app_enabled = create_app(settings=staging_enabled)
    app_enabled.dependency_overrides[get_db] = lambda: db_session
    app_enabled.dependency_overrides[get_settings] = lambda: staging_enabled
    from app.sessions.dependencies import get_current_principal

    non_admin = _make_principal(uuid4(), role=None)
    app_enabled.dependency_overrides[get_current_principal] = lambda: non_admin

    with TestClient(app_enabled) as client:
        resp = client.get("/api/v1/onboarding/admin/pending-applicants")
        assert resp.status_code == status.HTTP_403_FORBIDDEN


# ==============================================================================
# 3. Controlled Staging Admin Verification + Complete Lifecycle (Stages A-G)
# ==============================================================================


def test_staging_admin_verification_and_full_lifecycle_security(
    db_session: Session, caplog
) -> None:
    """End-to-end test:
    - Stage A: Applicant registers in staging with 8-char password -> admin_approval mode, no token leaked.
    - Retry registration supersedes prior challenge cleanly.
    - Stage A2: Platform Admin lists pending applicants (no hashes/tokens leaked) and verifies applicant
      (audit logged, no NGO role granted).
    - Stage B-D: Applicant creates draft, uploads doc, submits (Rev 1); double-submit -> 409 Conflict;
      cross-applicant access -> 403 Forbidden; storage failure -> 503 DOCUMENT_STORAGE_UNAVAILABLE.
    - Stage E-G: Platform Admin requests correction -> Applicant resubmits (Rev 2) -> Platform Admin
      approves -> Organization activated, HQ branch created, NGO_OWNER granted.
    """
    staging_settings = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=True,
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )

    # Seed Platform Admin user in DB
    admin_u = UserAccount(
        id=uuid4(),
        status=AccountStatus.ACTIVE.value,
        status_changed_at=datetime.now(UTC),
    )
    other_u = UserAccount(
        id=uuid4(),
        status=AccountStatus.ACTIVE.value,
        status_changed_at=datetime.now(UTC),
    )
    db_session.add_all([admin_u, other_u])
    db_session.flush()
    db_session.add_all(
        [
            UserIdentifier(
                user_id=admin_u.id,
                identifier_type=IdentifierType.EMAIL.value,
                normalized_value="admin@unitecare.gov.in",
                is_verified=True,
                verified_at=datetime.now(UTC),
                is_primary=True,
            ),
            UserIdentifier(
                user_id=other_u.id,
                identifier_type=IdentifierType.EMAIL.value,
                normalized_value="other.applicant@example.org",
                is_verified=True,
                verified_at=datetime.now(UTC),
                is_primary=True,
            ),
        ]
    )
    db_session.commit()

    admin_principal = _make_principal(
        admin_u.id,
        role=RoleCode.PLATFORM_ADMIN,
        aal=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
    )
    other_principal = _make_principal(other_u.id, role=None)

    active_applicant_holder: dict[str, AuthenticatedPrincipal] = {}

    app = create_app(settings=staging_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: staging_settings
    app.dependency_overrides[require_platform_admin] = lambda: admin_principal
    app.dependency_overrides[require_authenticated_applicant] = lambda: (
        active_applicant_holder["current"]
    )

    caplog.set_level(logging.INFO, logger="unitecare.security.audit")

    with TestClient(app) as client:
        # 1. Applicant registers with 8-char password (including space - never trimmed)
        reg1 = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "staging.founder@bengal-aid.org",
                "password": "Pass 123",
                "full_name": "Ananya Chatterjee",
                "phone": "+919830111222",
            },
        )
        assert reg1.status_code == status.HTTP_201_CREATED
        reg1_body = reg1.json()
        assert reg1_body["success"] is True
        assert reg1_body["verification_mode"] == "admin_approval"
        assert reg1_body["debug_raw_token"] is None  # Strictly NO token exposed!

        # 2. Retry registration with updated password -> supersedes prior challenge cleanly
        reg2 = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "staging.founder@bengal-aid.org",
                "password": "NewP@ss8",
                "full_name": "Ananya Chatterjee",
                "phone": "+919830111222",
            },
        )
        assert reg2.status_code == status.HTTP_201_CREATED
        assert reg2.json()["debug_raw_token"] is None

        # 3. Platform Admin lists pending applicants -> exactly 1 active pending entry, zero secret fields
        pending_resp = client.get("/api/v1/onboarding/admin/pending-applicants")
        assert pending_resp.status_code == status.HTTP_200_OK
        pending_data = pending_resp.json()
        assert pending_data["enabled"] is True
        assert len(pending_data["items"]) == 1
        item = pending_data["items"][0]
        assert item["email"] == "staging.founder@bengal-aid.org"
        assert item["full_name"] == "Ananya Chatterjee"
        assert "password_hash" not in item
        assert "token_hash" not in item
        challenge_id = item["id"]

        # 4. Platform Admin verifies pending applicant
        verif_resp = client.post(
            f"/api/v1/onboarding/admin/pending-applicants/{challenge_id}/verify"
        )
        assert verif_resp.status_code == status.HTTP_200_OK
        verif_body = verif_resp.json()
        assert verif_body["success"] is True
        applicant_user_id = verif_body["user_id"]

        # Audit log recorded without exposing password or token
        audit_messages = " ".join(r.getMessage() for r in caplog.records)
        assert "admin_verified_applicant_account" in audit_messages
        assert "NewP@ss8" not in audit_messages

        # Applicant password works via Argon2id and NO NGO roles granted yet
        id_svc = IdentityService(db_session)
        pwd_repo = PasswordCredentialRepository(db_session)
        hasher = PasswordHasher(settings=staging_settings)
        cred = pwd_repo.get_password_credential(
            uuid4()
            if not applicant_user_id
            else next(
                u.id
                for u in db_session.execute(select(UserAccount)).scalars().all()
                if str(u.id) == applicant_user_id
            )
        )
        assert cred is not None
        assert cred.password_hash.startswith("$argon2id$")
        assert hasher.verify(cred.password_hash, "NewP@ss8") is True
        assert len(id_svc.list_role_grants(cred.user_id)) == 0

        # Re-verifying the same challenge fails cleanly
        replay_resp = client.post(
            f"/api/v1/onboarding/admin/pending-applicants/{challenge_id}/verify"
        )
        assert replay_resp.status_code == status.HTTP_404_NOT_FOUND

        # Pending queue is now empty
        assert (
            client.get("/api/v1/onboarding/admin/pending-applicants").json()["items"]
            == []
        )

        # 5. Applicant creates draft, uploads document, submits
        applicant_principal = _make_principal(cred.user_id, role=None)
        active_applicant_holder["current"] = applicant_principal

        create_resp = client.post(
            "/api/v1/onboarding/applications",
            json={
                "legal_name": "Bengal Staging Relief Trust",
                "display_name": "Bengal Staging Relief",
                "ngo_category": "trust",
                "registration_number": "WB/STG/2026/001",
                "official_email": "info@bengal-aid.org",
                "official_phone": "+919830111222",
                "address_line1": "21 Park Street",
                "city": "Kolkata",
                "district": "Kolkata",
                "state": "West Bengal",
                "postal_code": "700016",
                "assistance_categories": ["disaster_relief"],
                "areas_of_operation": ["Kolkata"],
                "primary_representative_name": "Ananya Chatterjee",
                "primary_representative_designation": "Managing Trustee",
                "primary_representative_email": "staging.founder@bengal-aid.org",
                "primary_representative_phone": "+919830111222",
            },
        )
        assert create_resp.status_code == status.HTTP_201_CREATED
        app_id = create_resp.json()["id"]

        # Upload failure (StorageProviderError) -> structured 503 without leaking provider details
        class FailingStorage:
            def save_file(self, **kwargs):
                raise StorageProviderError(
                    "Supabase Storage request failed with HTTP 500."
                )

        app.dependency_overrides[get_file_storage] = lambda: FailingStorage()
        pdf_b64 = base64.b64encode(b"%PDF-1.4 staging test cert").decode("ascii")
        fail_up = client.post(
            f"/api/v1/onboarding/applications/{app_id}/documents",
            json={
                "document_type": "registration_certificate",
                "file_name": "cert.pdf",
                "file_content_base64": pdf_b64,
                "mime_type": "application/pdf",
            },
        )
        assert fail_up.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert fail_up.json()["error_code"] == "DOCUMENT_STORAGE_UNAVAILABLE"
        assert "Supabase" not in fail_up.json()["detail"]
        app.dependency_overrides.pop(get_file_storage, None)

        # Successful upload
        up_resp = client.post(
            f"/api/v1/onboarding/applications/{app_id}/documents",
            json={
                "document_type": "registration_certificate",
                "file_name": "cert.pdf",
                "file_content_base64": pdf_b64,
                "mime_type": "application/pdf",
            },
        )
        assert up_resp.status_code == status.HTTP_201_CREATED
        doc_id = up_resp.json()["id"]

        # Cross-applicant isolation: another applicant cannot read or download
        active_applicant_holder["current"] = other_principal
        assert (
            client.get(f"/api/v1/onboarding/applications/{app_id}").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert (
            client.get(
                f"/api/v1/onboarding/applications/{app_id}/documents/{doc_id}/download"
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )

        # Switch back to owner applicant and submit
        active_applicant_holder["current"] = applicant_principal
        sub_resp = client.post(
            f"/api/v1/onboarding/applications/{app_id}/submit",
            json={"submission_notes": "Ready for review"},
        )
        assert sub_resp.status_code == status.HTTP_200_OK
        assert sub_resp.json()["revision_number"] == 1

        # Double-submit returns 409 Conflict cleanly
        dup_sub = client.post(
            f"/api/v1/onboarding/applications/{app_id}/submit",
            json={"submission_notes": "Duplicate submit"},
        )
        assert dup_sub.status_code == status.HTTP_409_CONFLICT
        assert "already been submitted" in dup_sub.json()["detail"]

        # Self-approval prevention: applicant cannot approve own application even if admin override swapped
        app.dependency_overrides[require_platform_admin] = lambda: applicant_principal
        self_approve = client.post(
            f"/api/v1/onboarding/admin/applications/{app_id}/approve",
            json={"decision_reason": "Self approval attempt"},
        )
        assert self_approve.status_code == status.HTTP_403_FORBIDDEN
        app.dependency_overrides[require_platform_admin] = lambda: admin_principal

        # Platform Admin requests correction -> Applicant resubmits (Rev 2) -> Admin approves
        corr_resp = client.post(
            f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
            json={
                "general_comments": "Please attach trust deed bylaws.",
                "requested_changes": [
                    {
                        "field_or_doc": "bylaws_trust_deed",
                        "instructions": "Attach signed trust deed.",
                    }
                ],
            },
        )
        assert corr_resp.status_code == status.HTTP_200_OK
        assert corr_resp.json()["status"] == "correction_requested"

        resub_resp = client.post(
            f"/api/v1/onboarding/applications/{app_id}/resubmit",
            json={"submission_notes": "Clarified details"},
        )
        assert resub_resp.status_code == status.HTTP_200_OK
        assert resub_resp.json()["revision_number"] == 2

        approve_resp = client.post(
            f"/api/v1/onboarding/admin/applications/{app_id}/approve",
            json={"decision_reason": "Verified all statutory credentials."},
        )
        assert approve_resp.status_code == status.HTTP_200_OK
        assert approve_resp.json()["status"] == "approved"
        assert approve_resp.json()["verification_status"] == "verified"

        # Applicant now holds NGO_OWNER role on activated organization
        grants = id_svc.list_role_grants(cred.user_id)
        assert any(g.role_code == RoleCode.NGO_OWNER for g in grants)


def test_provisioner_rejects_admin_verify_when_disabled(db_session: Session) -> None:
    """Direct service call to admin_verify_and_provision_account raises AdminVerificationDisabledError when disabled."""
    settings = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=False,
    )
    prov = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=IdentityService(db_session),
        password_repo=PasswordCredentialRepository(db_session),
        password_hasher=PasswordHasher(settings=settings),
        settings=settings,
    )
    with pytest.raises(AdminVerificationDisabledError):
        prov.list_pending_verifications()
    with pytest.raises(AdminVerificationDisabledError):
        prov.admin_verify_and_provision_account(uuid4(), reviewer_user_id=uuid4())


def test_provisioner_expired_challenge_cannot_be_admin_verified(
    db_session: Session,
) -> None:
    """Expired challenge cannot be verified even by a Platform Admin in staging."""
    settings = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=True,
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    prov = OnboardingApplicantProvisioner(
        session=db_session,
        identity_service=IdentityService(db_session),
        password_repo=PasswordCredentialRepository(db_session),
        password_hasher=PasswordHasher(settings=settings),
        settings=settings,
    )
    res = prov.initiate_registration(
        email="expired.applicant@example.org",
        password="Valid8Ch",
        full_name="Expired User",
    )
    assert res.challenge_id is not None
    ch = db_session.get(ApplicantEmailVerificationChallenge, res.challenge_id)
    assert ch is not None
    ch.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.flush()

    from app.auth.exceptions import TokenInvalidOrExpiredError

    with pytest.raises(TokenInvalidOrExpiredError, match="expired"):
        prov.admin_verify_and_provision_account(
            res.challenge_id, reviewer_user_id=uuid4()
        )
