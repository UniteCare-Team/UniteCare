"""End-to-end backend authentication & lifecycle integration tests for direct applicant registration.

Exercises the real FastAPI stack (direct registration -> immediate /api/v1/auth/login without
any Platform Admin verification -> applicant /applications access -> 403 on active org APIs ->
cross-applicant 403 -> Platform Admin AAL2 MFA review, correction, resubmit, approval ->
post-approval /organizations/me access -> transaction rollback safety -> partial account safety)
WITHOUT overriding authentication dependencies.
"""

from __future__ import annotations

import base64
import logging
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.mfa_repository import MfaRepository
from app.auth.mfa_service import MfaService
from app.auth.models import UserPasswordCredential
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher, TotpManager
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.enums import InvitationStatus
from app.governance.models import OrganizationAdminInvitation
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
from app.onboarding.applicant_provisioner import OnboardingApplicantProvisioner
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import LocalDiskFileStorage
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.dependencies import get_current_principal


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
def staging_env(sqlite_engine: Engine, tmp_path):
    """Build real FastAPI app configured identically to $0 staging with zero auth overrides."""
    settings = Settings(
        environment="staging",
        email_backend="console",
        csrf_secret_key="test-csrf-secret-key-for-staging-applicant-login-32chars!",
        csrf_trusted_origins=["https://testserver", "http://localhost:3000"],
        cors_allowed_origins=["https://testserver", "http://localhost:3000"],
        argon2_time_cost=1,
        argon2_memory_cost=1024,
        argon2_parallelism=1,
    )
    session_factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )

    admin_email = "platform.admin@unitecare.gov.in"
    admin_password = "AdminPassword2026!"
    ngo_owner_email = "seeded.owner@bengal-relief.org"
    ngo_owner_password = "OwnerPassword2026!"

    with session_factory() as db:
        id_svc = IdentityService(db)
        pwd_repo = PasswordCredentialRepository(db)
        mfa_repo = MfaRepository(db)
        hasher = PasswordHasher(settings=settings)
        mfa_svc = MfaService(
            session=db,
            identity_service=id_svc,
            mfa_repo=mfa_repo,
            password_repo=pwd_repo,
            password_hasher=hasher,
            settings=settings,
        )

        admin_user, admin_ident = id_svc.create_user_with_identifier(
            IdentifierType.EMAIL,
            admin_email,
            is_verified=True,
        )
        id_svc.grant_role(
            user_id=admin_user.id,
            role_code=RoleCode.PLATFORM_ADMIN,
            scope_type=ScopeType.PLATFORM,
        )
        pwd_repo.create_password_credential(
            user_id=admin_user.id,
            password_hash=hasher.hash(admin_password),
        )
        from app.auth.contracts import MfaRequired

        enrolled = mfa_svc.initiate_mfa_enrollment(
            MfaRequired(user_id=admin_user.id, verified_identifier_id=admin_ident.id)
        )
        totp_secret = parse_qs(urlparse(enrolled.totp_uri).query)["secret"][0]
        prev_step = int(datetime.now(UTC).timestamp()) // 30 - 1
        mfa_svc.confirm_mfa_enrollment(
            enrolled.raw_token,
            TotpManager.generate_code(totp_secret, step=prev_step),
        )

        seeded_org = Organization(
            name="Bengal Relief Seeded Foundation",
            display_name="Bengal Relief Seeded",
            slug="bengal-relief-seeded",
            category=OrganizationCategory.DISASTER_RELIEF.value,
            registration_number="WB-SEED-2026-01",
            contact_email="hq@bengal-relief.org",
            contact_phone="+919830011111",
            address_line1="12 Park Street",
            city="Kolkata",
            state_province="West Bengal",
            postal_code="700016",
            country_code="IN",
            status=OrganizationStatus.ACTIVE.value,
            verification_status=VerificationStatus.VERIFIED.value,
            verified_at=datetime.now(UTC),
        )
        db.add(seeded_org)
        db.flush()

        owner_user, _ = id_svc.create_user_with_identifier(
            IdentifierType.EMAIL,
            ngo_owner_email,
            is_verified=True,
        )
        id_svc.grant_role(
            user_id=owner_user.id,
            role_code=RoleCode.NGO_OWNER,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=seeded_org.id,
        )
        pwd_repo.create_password_credential(
            user_id=owner_user.id,
            password_hash=hasher.hash(ngo_owner_password),
        )
        db.commit()

    app = create_app(settings=settings)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    storage = LocalDiskFileStorage(base_directory=tmp_path / "docs", settings=settings)
    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_file_storage] = lambda: storage

    return {
        "app": app,
        "settings": settings,
        "session_factory": session_factory,
        "admin_email": admin_email,
        "admin_password": admin_password,
        "admin_totp_secret": totp_secret,
        "ngo_owner_email": ngo_owner_email,
        "ngo_owner_password": ngo_owner_password,
        "seeded_org_id": seeded_org.id,
    }


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("uc_csrf_token", "")
    return {
        "Origin": "https://testserver",
        "X-CSRF-Token": token,
    }


def _login_admin_with_mfa(
    client: TestClient,
    *,
    email: str,
    password: str,
    totp_secret: str,
    session_factory,
) -> None:
    """Authenticate Platform Admin through real password + TOTP MFA flow."""
    with session_factory() as db:
        mfa_repo = MfaRepository(db)
        id_svc = IdentityService(db)
        user_ident = id_svc.find_user_by_identifier(IdentifierType.EMAIL, email)
        assert user_ident is not None
        cred = mfa_repo.get_active_mfa_credential(user_ident[0].id)
        assert cred is not None
        cred.last_verified_step = None
        db.commit()

    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
            "scope": {"scope_type": "platform"},
        },
    )
    assert login_resp.status_code == status.HTTP_200_OK
    login_body = login_resp.json()
    assert login_body["mfa_required"] is True
    assert login_body["challenge_token"]

    mfa_resp = client.post(
        "/api/v1/auth/mfa/login/verify",
        json={
            "challenge_token": login_body["challenge_token"],
            "totp_code": TotpManager.generate_code(totp_secret),
        },
    )
    assert mfa_resp.status_code == status.HTTP_200_OK
    mfa_body = mfa_resp.json()
    assert mfa_body["success"] is True
    assert mfa_body["session"]["assurance_level"] == "aal2"
    assert mfa_body["session"]["mfa_verified"] is True


def test_direct_applicant_registration_immediate_login_and_full_ngo_approval_boundary(
    staging_env,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """End-to-end backend proof covering direct applicant registration, immediate login without
    Platform Admin verification, strict pre-approval NGO API isolation, cross-applicant isolation,
    Platform Admin MFA-protected NGO approval, and post-approval organization activation."""
    app = staging_env["app"]
    session_factory = staging_env["session_factory"]

    original_email = "  Rohit.Applicant@BengalAid.ORG  "
    canonical_email = "rohit.applicant@bengalaid.org"
    eight_char_password = " P@ss12 "  # Exactly 8 characters with spaces (never trimmed)

    second_email = "unapproved.other@bengalaid.org"
    second_password = "OtherPass8!"

    caplog.set_level(logging.INFO, logger="unitecare.security.audit")

    with TestClient(app, base_url="https://testserver") as client:
        # 1. Unregistered email cannot authenticate
        unreg_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@bengalaid.org", "password": eight_char_password},
        )
        assert unreg_resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert unreg_resp.json()["detail"] == "Invalid email or password."

        # 2. Direct applicant registration creates canonical account immediately (no admin verification)
        reg_resp = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": original_email,
                "password": eight_char_password,
                "full_name": "Rohit Sharma",
                "phone": "+91 ",
            },
        )
        assert reg_resp.status_code == status.HTTP_201_CREATED
        reg_body = reg_resp.json()
        assert reg_body["success"] is True
        assert reg_body["email"] == canonical_email
        assert reg_body["email_verified"] is False
        assert reg_body["debug_raw_token"] is None
        assert "Your account has been created successfully" in reg_body["message"]
        assert "Platform Administrator" not in reg_body["message"]

        # Canonical UserAccount, honest unverified UserIdentifier, Argon2id credential, ZERO roles,
        # and ZERO new Organizations exist immediately
        with session_factory() as db:
            ident = db.execute(
                select(UserIdentifier).where(
                    UserIdentifier.normalized_value == canonical_email
                )
            ).scalar_one()
            applicant_user_id = ident.user_id
            assert ident.is_verified is False
            assert ident.is_primary is False
            assert ident.verified_at is None

            user = db.get(UserAccount, applicant_user_id)
            assert user is not None
            assert user.account_status == AccountStatus.ACTIVE

            cred = db.execute(
                select(UserPasswordCredential).where(
                    UserPasswordCredential.user_id == applicant_user_id
                )
            ).scalar_one()
            assert cred.algorithm == "argon2id"
            assert cred.password_hash.startswith("$argon2id$")

            id_svc = IdentityService(db)
            assert id_svc.list_role_grants(applicant_user_id) == ()
            orgs = db.execute(select(Organization)).scalars().all()
            assert len(orgs) == 1  # Only the seeded org

        # 3. Duplicate registration is handled safely (no duplicate rows, password NOT overwritten)
        dup_reg = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": "ROHIT.APPLICANT@BENGALAID.ORG",
                "password": "DifferentPassword99!",
                "full_name": "Duplicate Attempt",
            },
        )
        assert dup_reg.status_code == status.HTTP_201_CREATED
        assert dup_reg.json()["debug_raw_token"] is None

        with session_factory() as db:
            assert (
                len(
                    db.execute(
                        select(UserIdentifier).where(
                            UserIdentifier.normalized_value == canonical_email
                        )
                    )
                    .scalars()
                    .all()
                )
                == 1
            )
            assert (
                len(
                    db.execute(
                        select(UserPasswordCredential).where(
                            UserPasswordCredential.user_id == applicant_user_id
                        )
                    )
                    .scalars()
                    .all()
                )
                == 1
            )

        # 4. Incorrect password (including the duplicate attempt's password) remains rejected
        for wrong_pw in ("WrongPassword!", "DifferentPassword99!"):
            bad_pw_resp = client.post(
                "/api/v1/auth/login",
                json={"email": canonical_email, "password": wrong_pw},
            )
            assert bad_pw_resp.status_code == status.HTTP_401_UNAUTHORIZED
            assert bad_pw_resp.json()["detail"] == "Invalid email or password."

        # 5. Immediate login succeeds with original email & password (with mixed-case normalization!)
        # WITHOUT any Platform Admin verification action
        login_resp = client.post(
            "/api/v1/auth/login",
            json={
                "email": "   ROHIT.APPLICANT@BENGALAID.ORG  ",
                "password": eight_char_password,
            },
        )
        assert login_resp.status_code == status.HTTP_200_OK
        login_body = login_resp.json()
        assert login_body["status"] == "authenticated"
        assert login_body["mfa_required"] is False
        assert login_body["session"]["user_id"] == str(applicant_user_id)
        assert "uc_session" in client.cookies
        assert "uc_csrf_token" in client.cookies

        # Active session works
        session_resp = client.get("/api/v1/auth/session")
        assert session_resp.status_code == status.HTTP_200_OK
        assert session_resp.json()["user_id"] == str(applicant_user_id)

        # 6. Pre-approval boundary: applicant CANNOT access active NGO operational APIs
        assert (
            client.get("/api/v1/organizations/me").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert (
            client.get(
                f"/api/v1/organizations/{staging_env['seeded_org_id']}"
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert (
            client.get("/api/v1/onboarding/admin/applications").status_code
            == status.HTTP_403_FORBIDDEN
        )

        # 7. Applicant CAN access own onboarding application APIs (list, draft, upload, submit)
        assert client.get("/api/v1/onboarding/applications/mine").json() == []

        draft_resp = client.post(
            "/api/v1/onboarding/applications",
            headers=_csrf_headers(client),
            json={
                "legal_name": "Bengal Direct Relief Society",
                "display_name": "Bengal Direct Relief",
                "ngo_category": "society",
                "registration_number": "WB/DIR/2026/001",
                "official_email": "info@bengal-direct.org",
                "official_phone": "+919830111222",
                "address_line1": "21 Park Street",
                "city": "Kolkata",
                "district": "Kolkata",
                "state": "West Bengal",
                "postal_code": "700016",
                "assistance_categories": ["disaster_relief"],
                "areas_of_operation": ["Kolkata"],
                "primary_representative_name": "Rohit Sharma",
                "primary_representative_designation": "Secretary",
                "primary_representative_email": canonical_email,
                "primary_representative_phone": "+919830111222",
            },
        )
        assert draft_resp.status_code == status.HTTP_201_CREATED
        app_id = draft_resp.json()["id"]

        pdf_b64 = base64.b64encode(b"%PDF-1.4 compliance test document").decode("ascii")
        up_resp = client.post(
            f"/api/v1/onboarding/applications/{app_id}/documents",
            headers=_csrf_headers(client),
            json={
                "document_type": "registration_certificate",
                "file_name": "reg_cert.pdf",
                "file_content_base64": pdf_b64,
                "mime_type": "application/pdf",
            },
        )
        assert up_resp.status_code == status.HTTP_201_CREATED
        doc_id = up_resp.json()["id"]

        sub_resp = client.post(
            f"/api/v1/onboarding/applications/{app_id}/submit",
            headers=_csrf_headers(client),
            json={"submission_notes": "Submitted for Platform Admin verification."},
        )
        assert sub_resp.status_code == status.HTTP_200_OK
        assert sub_resp.json()["revision_number"] == 1

        # Log out first applicant
        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 8. Cross-applicant isolation: second newly registered applicant cannot read/download first app
        assert (
            client.post(
                "/api/v1/onboarding/register",
                json={
                    "email": second_email,
                    "password": second_password,
                    "full_name": "Other Applicant",
                },
            ).status_code
            == status.HTTP_201_CREATED
        )
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": second_email, "password": second_password},
            ).status_code
            == status.HTTP_200_OK
        )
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
        assert (
            client.get("/api/v1/organizations/me").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 9. Platform Admin logs in with mandatory AAL2 MFA, requests correction, approves after resubmit
        _login_admin_with_mfa(
            client,
            email=staging_env["admin_email"],
            password=staging_env["admin_password"],
            totp_secret=staging_env["admin_totp_secret"],
            session_factory=session_factory,
        )

        corr_resp = client.post(
            f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
            headers=_csrf_headers(client),
            json={
                "general_comments": "Please clarify Kolkata address details.",
                "requested_changes": [
                    {
                        "field_or_doc": "address_line1",
                        "instructions": "Include building floor number.",
                    }
                ],
            },
        )
        assert corr_resp.status_code == status.HTTP_200_OK
        assert corr_resp.json()["status"] == "correction_requested"

        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # Applicant logs back in, updates, and resubmits (Rev 2)
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": canonical_email, "password": eight_char_password},
            ).status_code
            == status.HTTP_200_OK
        )
        assert (
            client.put(
                f"/api/v1/onboarding/applications/{app_id}",
                headers=_csrf_headers(client),
                json={"address_line1": "21 Park Street, 3rd Floor"},
            ).status_code
            == status.HTTP_200_OK
        )
        resub_resp = client.post(
            f"/api/v1/onboarding/applications/{app_id}/resubmit",
            headers=_csrf_headers(client),
            json={"submission_notes": "Updated floor number."},
        )
        assert resub_resp.status_code == status.HTTP_200_OK
        assert resub_resp.json()["revision_number"] == 2

        # Still blocked from /organizations/me BEFORE approval
        assert (
            client.get("/api/v1/organizations/me").status_code
            == status.HTTP_403_FORBIDDEN
        )
        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # Platform Admin logs in with MFA and approves the NGO application
        _login_admin_with_mfa(
            client,
            email=staging_env["admin_email"],
            password=staging_env["admin_password"],
            totp_secret=staging_env["admin_totp_secret"],
            session_factory=session_factory,
        )
        approve_resp = client.post(
            f"/api/v1/onboarding/admin/applications/{app_id}/approve",
            headers=_csrf_headers(client),
            json={"decision_reason": "Verified all statutory documents."},
        )
        assert approve_resp.status_code == status.HTTP_200_OK
        approved_org_id = UUID(approve_resp.json()["organization_id"])
        assert approve_resp.json()["status"] == "approved"
        assert approve_resp.json()["verification_status"] == "verified"

        audit_text = " ".join(r.getMessage() for r in caplog.records)
        assert "ngo_application_approved" in audit_text
        assert eight_char_password not in caplog.text

        # Confirm canonical Organization active, HQ branch active, NGO_OWNER granted,
        # AND email identifier honestly remains is_verified=False (not falsified by admin NGO approval)
        with session_factory() as db:
            org = db.get(Organization, approved_org_id)
            assert org is not None
            assert org.status == OrganizationStatus.ACTIVE.value
            assert org.verification_status == VerificationStatus.VERIFIED.value

            hq = db.execute(
                select(OrganizationBranch).where(
                    OrganizationBranch.organization_id == approved_org_id,
                    OrganizationBranch.is_headquarters.is_(True),
                )
            ).scalar_one()
            assert hq.branch_code == "HQ"
            assert hq.operational_status == "active"

            id_svc = IdentityService(db)
            grants = id_svc.list_role_grants(applicant_user_id)
            assert any(
                g.role_code == RoleCode.NGO_OWNER
                and g.scope.scope_id == approved_org_id
                for g in grants
            )

            ident = db.execute(
                select(UserIdentifier).where(
                    UserIdentifier.user_id == applicant_user_id,
                    UserIdentifier.identifier_type == IdentifierType.EMAIL.value,
                )
            ).scalar_one()
            assert ident.is_verified is False

        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 10. Approved applicant logs in and CAN now access active NGO organization APIs!
        post_approval_login = client.post(
            "/api/v1/auth/login",
            json={"email": canonical_email, "password": eight_char_password},
        )
        assert post_approval_login.status_code == status.HTTP_200_OK
        assert post_approval_login.json()["status"] == "authenticated"

        org_me_after = client.get("/api/v1/organizations/me")
        assert org_me_after.status_code == status.HTTP_200_OK
        assert org_me_after.json()["id"] == str(approved_org_id)
        assert org_me_after.json()["status"] == "active"

        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 11. Existing seeded NGO Owner continues to work
        owner_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": staging_env["ngo_owner_email"],
                "password": staging_env["ngo_owner_password"],
            },
        )
        assert owner_login.status_code == status.HTTP_200_OK
        owner_org = client.get("/api/v1/organizations/me")
        assert owner_org.status_code == status.HTTP_200_OK
        assert owner_org.json()["id"] == str(staging_env["seeded_org_id"])


def test_platform_admin_without_mfa_cannot_approve_ngo_applications(
    staging_env,
) -> None:
    """Platform Admin NGO application review & approval endpoints strictly enforce AAL2 MFA."""
    app = staging_env["app"]
    aal1_admin = AuthenticatedPrincipal(
        user_id=uuid4(),
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(
            RoleGrantDTO(
                grant_id=uuid4(),
                role_code=RoleCode.PLATFORM_ADMIN,
                scope=ScopeContext(scope_type=ScopeType.PLATFORM),
                granted_at=datetime.now(UTC),
            ),
        ),
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
        authenticated_at=datetime.now(UTC),
    )

    app.dependency_overrides[get_current_principal] = lambda: aal1_admin
    try:
        with TestClient(app, base_url="https://testserver") as client:
            list_resp = client.get("/api/v1/onboarding/admin/applications")
            assert list_resp.status_code == status.HTTP_403_FORBIDDEN
            assert "MFA verification (AAL2)" in list_resp.json()["detail"]

            approve_resp = client.post(
                f"/api/v1/onboarding/admin/applications/{uuid4()}/approve",
                json={"decision_reason": "Bypass attempt"},
            )
            assert approve_resp.status_code == status.HTTP_403_FORBIDDEN
            assert "MFA verification (AAL2)" in approve_resp.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_current_principal, None)


def test_partial_account_recovery_invited_admin_protection_and_rollback_safety(
    staging_env,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies:
    1. Eligible incomplete partial applicant account (unverified, no password, no roles/invites)
       is safely completed on direct registration without duplicates.
    2. Invited NGO administrator with pending invitation is strictly protected from hijack
       and cannot sign in via unverified email before redeeming the invitation.
    3. Transaction rollback during credential creation leaves ZERO orphan UserAccount,
       UserIdentifier, or UserPasswordCredential rows.
    """
    app = staging_env["app"]
    settings = staging_env["settings"]
    session_factory = staging_env["session_factory"]

    partial_email = "partial.recovery@bengalaid.org"
    invited_email = "invited.admin@bengalaid.org"
    recovery_password = "Recov@88"

    with session_factory() as db:
        id_svc = IdentityService(db)
        partial_user, _ = id_svc.create_user_with_identifier(
            IdentifierType.EMAIL,
            partial_email,
            status=AccountStatus.ACTIVE,
            is_verified=False,
            is_primary=False,
        )
        partial_user_id = partial_user.id

        invited_user, _ = id_svc.create_user_with_identifier(
            IdentifierType.EMAIL,
            invited_email,
            status=AccountStatus.ACTIVE,
            is_verified=False,
            is_primary=False,
        )
        invited_user_id = invited_user.id
        admin_ident = id_svc.find_user_by_identifier(
            IdentifierType.EMAIL, staging_env["admin_email"]
        )
        assert admin_ident is not None
        db.add(
            OrganizationAdminInvitation(
                organization_id=staging_env["seeded_org_id"],
                recipient_email=invited_email,
                intended_user_id=invited_user_id,
                intended_role=RoleCode.NGO_HQ_ADMIN.value,
                scope_type=ScopeType.ORGANIZATION.value,
                scope_id=staging_env["seeded_org_id"],
                invited_by_user_id=admin_ident[0].id,
                token_hash="a" * 64,
                status=InvitationStatus.PENDING.value,
                expires_at=datetime.now(UTC) + timedelta(hours=24),
            )
        )
        db.commit()

    with TestClient(app, base_url="https://testserver") as client:
        # 1. Partial account completed directly -> immediately authenticatable with same user_id
        r_partial = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": partial_email,
                "password": recovery_password,
                "full_name": "Rohit Sharma",
            },
        )
        assert r_partial.status_code == status.HTTP_201_CREATED

        login_partial = client.post(
            "/api/v1/auth/login",
            json={"email": partial_email, "password": recovery_password},
        )
        assert login_partial.status_code == status.HTTP_200_OK
        assert login_partial.json()["session"]["user_id"] == str(partial_user_id)
        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 2. Invited admin email -> anti-enumeration success, NO password created, login rejected
        r_invited = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": invited_email,
                "password": "HijackAttempt1!",
                "full_name": "Attacker",
            },
        )
        assert r_invited.status_code == status.HTTP_201_CREATED

        with session_factory() as db:
            assert (
                PasswordCredentialRepository(db).get_password_credential(
                    invited_user_id
                )
                is None
            )

        hijack_login = client.post(
            "/api/v1/auth/login",
            json={"email": invited_email, "password": "HijackAttempt1!"},
        )
        assert hijack_login.status_code == status.HTTP_401_UNAUTHORIZED

    # 3. Simulated DB failure mid-registration rolls back nested savepoint cleanly (0 orphans)
    with session_factory() as db:
        users_before = len(db.execute(select(UserAccount)).scalars().all())
        idents_before = len(db.execute(select(UserIdentifier)).scalars().all())
        creds_before = len(db.execute(select(UserPasswordCredential)).scalars().all())

        pwd_repo = PasswordCredentialRepository(db)

        def _boom(*args, **kwargs):
            raise RuntimeError("Simulated credential write failure")

        monkeypatch.setattr(pwd_repo, "create_password_credential", _boom)

        prov = OnboardingApplicantProvisioner(
            session=db,
            identity_service=IdentityService(db),
            password_repo=pwd_repo,
            password_hasher=PasswordHasher(settings=settings),
            settings=settings,
        )
        with pytest.raises(RuntimeError, match="Simulated credential write failure"):
            prov.initiate_registration(
                email="rollback.orphan@bengalaid.org",
                password="Rollback8!",
                full_name="Rollback User",
            )

        assert len(db.execute(select(UserAccount)).scalars().all()) == users_before
        assert len(db.execute(select(UserIdentifier)).scalars().all()) == idents_before
        assert (
            len(db.execute(select(UserPasswordCredential)).scalars().all())
            == creds_before
        )
