"""End-to-end backend authentication integration tests for verified applicants.

Exercises the real FastAPI stack (registration -> admin MFA login -> admin-assisted
verification -> logout -> normal /api/v1/auth/login -> session & authorization checks)
WITHOUT overriding authentication dependencies.
"""

from __future__ import annotations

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

from app.auth.exceptions import DuplicateCredentialError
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
from app.onboarding.models import ApplicantEmailVerificationChallenge
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization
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
def staging_env(sqlite_engine: Engine):
    """Build real FastAPI app configured identically to staging with zero auth overrides."""
    settings = Settings(
        environment="staging",
        email_backend="console",
        allow_admin_applicant_verification=True,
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

    # Seed canonical Platform Admin with TOTP MFA (mirroring scripts/seed_staging.py)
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
        # Confirm enrollment using previous TOTP step so current step remains usable in test
        prev_step = int(datetime.now(UTC).timestamp()) // 30 - 1
        mfa_svc.confirm_mfa_enrollment(
            enrolled.raw_token,
            TotpManager.generate_code(totp_secret, step=prev_step),
        )

        # Seed existing active NGO owner account to verify regression compatibility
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

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: settings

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
    # Reset last_verified_step so multiple logins in the same 30s window succeed cleanly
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


def test_full_staging_applicant_registration_admin_mfa_verification_and_login_flow(
    staging_env,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Proves requirements 1-12 end-to-end over real HTTP auth, MFA, session, and RBAC."""
    app = staging_env["app"]
    session_factory = staging_env["session_factory"]

    original_email = "  Rohit.Applicant@BengalAid.ORG  "
    canonical_email = "rohit.applicant@bengalaid.org"
    eight_char_password = (
        " P@ss12 "  # Exactly 8 characters with leading/trailing spaces
    )

    caplog.set_level(logging.INFO, logger="unitecare.auth")

    with TestClient(app, base_url="https://testserver") as client:
        # 1 & 2. Register with 8-character password -> pending challenge created in admin_approval mode
        reg_resp = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": original_email,
                "password": eight_char_password,
                "full_name": "Rohit Sharma",
                "phone": "+91 ",  # Mirrors default UI phone input
            },
        )
        assert reg_resp.status_code == status.HTTP_201_CREATED
        reg_body = reg_resp.json()
        assert reg_body["success"] is True
        assert reg_body["email"] == canonical_email
        assert reg_body["verification_mode"] == "admin_approval"
        assert reg_body["debug_raw_token"] is None

        with session_factory() as db:
            challenges = (
                db.execute(
                    select(ApplicantEmailVerificationChallenge).where(
                        ApplicantEmailVerificationChallenge.email == canonical_email
                    )
                )
                .scalars()
                .all()
            )
            assert len(challenges) == 1
            assert challenges[0].consumed_at is None
            challenge_id = challenges[0].id

        # 3 & 9. Unverified applicant CANNOT log in before verification
        pre_verify_login = client.post(
            "/api/v1/auth/login",
            json={"email": canonical_email, "password": eight_char_password},
        )
        assert pre_verify_login.status_code == status.HTTP_401_UNAUTHORIZED
        assert pre_verify_login.json()["detail"] == "Invalid email or password."
        auth_logs = " ".join(
            r.getMessage() for r in caplog.records if r.name == "unitecare.auth"
        )
        assert "reason=email_not_found_or_unverified" in auth_logs
        assert eight_char_password not in caplog.text
        assert canonical_email not in auth_logs

        # 4. Platform Admin with required MFA verifies the applicant
        _login_admin_with_mfa(
            client,
            email=staging_env["admin_email"],
            password=staging_env["admin_password"],
            totp_secret=staging_env["admin_totp_secret"],
            session_factory=session_factory,
        )

        pending_resp = client.get("/api/v1/onboarding/admin/pending-applicants")
        assert pending_resp.status_code == status.HTTP_200_OK
        pending_items = pending_resp.json()["items"]
        assert any(item["id"] == str(challenge_id) for item in pending_items)

        verify_resp = client.post(
            f"/api/v1/onboarding/admin/pending-applicants/{challenge_id}/verify",
            headers=_csrf_headers(client),
        )
        assert verify_resp.status_code == status.HTTP_200_OK
        verify_body = verify_resp.json()
        assert verify_body["success"] is True
        assert verify_body["email"] == canonical_email
        applicant_user_id = UUID(verify_body["user_id"])

        # 5. Canonical account, verified primary email, and Argon2id password credential exist
        with session_factory() as db:
            user = db.get(UserAccount, applicant_user_id)
            assert user is not None
            assert user.account_status == AccountStatus.ACTIVE

            ident = db.execute(
                select(UserIdentifier).where(
                    UserIdentifier.user_id == applicant_user_id,
                    UserIdentifier.identifier_type == IdentifierType.EMAIL.value,
                )
            ).scalar_one()
            assert ident.normalized_value == canonical_email
            assert ident.is_verified is True
            assert ident.is_primary is True
            assert ident.verified_at is not None

            cred = db.execute(
                select(UserPasswordCredential).where(
                    UserPasswordCredential.user_id == applicant_user_id
                )
            ).scalar_one()
            assert cred.algorithm == "argon2id"
            assert cred.password_hash.startswith("$argon2id$")

            id_svc = IdentityService(db)
            assert id_svc.list_role_grants(applicant_user_id) == ()

        # 11. Repeated verification cannot create duplicate accounts or credentials
        repeat_resp = client.post(
            f"/api/v1/onboarding/admin/pending-applicants/{challenge_id}/verify",
            headers=_csrf_headers(client),
        )
        assert repeat_resp.status_code == status.HTTP_404_NOT_FOUND

        with session_factory() as db:
            ident_rows = (
                db.execute(
                    select(UserIdentifier).where(
                        UserIdentifier.normalized_value == canonical_email
                    )
                )
                .scalars()
                .all()
            )
            cred_rows = (
                db.execute(
                    select(UserPasswordCredential).where(
                        UserPasswordCredential.user_id == applicant_user_id
                    )
                )
                .scalars()
                .all()
            )
            assert len(ident_rows) == 1
            assert len(cred_rows) == 1

        # Log out of Platform Admin before applicant login
        logout_resp = client.post(
            "/api/v1/auth/logout",
            headers=_csrf_headers(client),
        )
        assert logout_resp.status_code == status.HTTP_200_OK

        # 8. Incorrect password still returns generic 401 authentication failure
        bad_pw_resp = client.post(
            "/api/v1/auth/login",
            json={"email": canonical_email, "password": "WrongPassword!"},
        )
        assert bad_pw_resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert bad_pw_resp.json()["detail"] == "Invalid email or password."

        # 6. Applicant logs in using the exact original registration email & password
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": canonical_email, "password": eight_char_password},
        )
        assert login_resp.status_code == status.HTTP_200_OK
        login_body = login_resp.json()
        assert login_body["status"] == "authenticated"
        assert login_body["mfa_required"] is False
        assert login_body["session"]["user_id"] == str(applicant_user_id)
        assert "uc_session" in client.cookies
        assert "uc_csrf_token" in client.cookies

        # Active session endpoint succeeds
        session_resp = client.get("/api/v1/auth/session")
        assert session_resp.status_code == status.HTTP_200_OK
        assert session_resp.json()["user_id"] == str(applicant_user_id)

        # 10. Verified applicant has NO NGO workspace privileges before NGO application approval
        org_me_resp = client.get("/api/v1/organizations/me")
        assert org_me_resp.status_code == status.HTTP_403_FORBIDDEN

        my_apps_resp = client.get("/api/v1/onboarding/applications/mine")
        assert my_apps_resp.status_code == status.HTTP_200_OK
        assert my_apps_resp.json() == []

        # Log out applicant
        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 7. Login works with email normalization rules (mixed case + surrounding spaces)
        mixed_login_resp = client.post(
            "/api/v1/auth/login",
            json={
                "email": "   ROHIT.APPLICANT@BENGALAID.ORG  ",
                "password": eight_char_password,
            },
        )
        assert mixed_login_resp.status_code == status.HTTP_200_OK
        assert mixed_login_resp.json()["session"]["user_id"] == str(applicant_user_id)
        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # 12. Existing seeded accounts (NGO Owner + Platform Admin) continue to work
        owner_login = client.post(
            "/api/v1/auth/login",
            json={
                "email": staging_env["ngo_owner_email"],
                "password": staging_env["ngo_owner_password"],
            },
        )
        assert owner_login.status_code == status.HTTP_200_OK
        assert owner_login.json()["status"] == "authenticated"
        owner_org = client.get("/api/v1/organizations/me")
        assert owner_org.status_code == status.HTTP_200_OK
        assert owner_org.json()["id"] == str(staging_env["seeded_org_id"])


def test_platform_admin_without_mfa_cannot_verify_pending_applicants(
    staging_env,
) -> None:
    """Platform Admin endpoints strictly enforce AAL2 + mfa_verified=True."""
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
            list_resp = client.get("/api/v1/onboarding/admin/pending-applicants")
            assert list_resp.status_code == status.HTTP_403_FORBIDDEN
            assert "MFA verification (AAL2)" in list_resp.json()["detail"]

            verify_resp = client.post(
                f"/api/v1/onboarding/admin/pending-applicants/{uuid4()}/verify"
            )
            assert verify_resp.status_code == status.HTTP_403_FORBIDDEN
            assert "MFA verification (AAL2)" in verify_resp.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_current_principal, None)


def test_partial_unverified_account_recovered_safely_without_duplicate_or_overwrite(
    staging_env,
) -> None:
    """An earlier partial applicant account (unverified email, no password, no roles/invites)
    is completed cleanly on verification; existing password credentials and invited admins
    are strictly protected from overwrite/hijack and leave zero partial/orphan records."""
    app = staging_env["app"]
    settings = staging_env["settings"]
    session_factory = staging_env["session_factory"]

    partial_email = "partial.recovery@bengalaid.org"
    invited_email = "invited.admin@bengalaid.org"
    recovery_password = "Recov@88"

    with session_factory() as db:
        id_svc = IdentityService(db)
        # 1. Pre-existing incomplete applicant account (unverified email, no password, no roles)
        partial_user, _ = id_svc.create_user_with_identifier(
            IdentifierType.EMAIL,
            partial_email,
            status=AccountStatus.ACTIVE,
            is_verified=False,
            is_primary=False,
        )
        partial_user_id = partial_user.id

        # 2. Pre-existing invited NGO administrator (unverified email, no password, pending invite)
        invited_user, _ = id_svc.create_user_with_identifier(
            IdentifierType.EMAIL,
            invited_email,
            status=AccountStatus.ACTIVE,
            is_verified=False,
            is_primary=False,
        )
        admin_ident = id_svc.find_user_by_identifier(
            IdentifierType.EMAIL, staging_env["admin_email"]
        )
        assert admin_ident is not None
        db.add(
            OrganizationAdminInvitation(
                organization_id=staging_env["seeded_org_id"],
                recipient_email=invited_email,
                intended_user_id=invited_user.id,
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
        # Register partial email -> creates challenge cleanly
        r_partial = client.post(
            "/api/v1/onboarding/register",
            json={
                "email": partial_email,
                "password": recovery_password,
                "full_name": "Rohit Sharma",
            },
        )
        assert r_partial.status_code == status.HTTP_201_CREATED

        # Register invited email -> anti-enumeration success, NO challenge created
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
            invited_challenges = (
                db.execute(
                    select(ApplicantEmailVerificationChallenge).where(
                        ApplicantEmailVerificationChallenge.email == invited_email
                    )
                )
                .scalars()
                .all()
            )
            assert len(invited_challenges) == 0

            partial_challenge = db.execute(
                select(ApplicantEmailVerificationChallenge).where(
                    ApplicantEmailVerificationChallenge.email == partial_email
                )
            ).scalar_one()
            partial_challenge_id = partial_challenge.id

        # Admin verifies partial applicant -> reuses same UserAccount ID, zero duplicates
        _login_admin_with_mfa(
            client,
            email=staging_env["admin_email"],
            password=staging_env["admin_password"],
            totp_secret=staging_env["admin_totp_secret"],
            session_factory=session_factory,
        )
        v_resp = client.post(
            f"/api/v1/onboarding/admin/pending-applicants/{partial_challenge_id}/verify",
            headers=_csrf_headers(client),
        )
        assert v_resp.status_code == status.HTTP_200_OK
        assert v_resp.json()["user_id"] == str(partial_user_id)

        assert (
            client.post(
                "/api/v1/auth/logout", headers=_csrf_headers(client)
            ).status_code
            == status.HTTP_200_OK
        )

        # Recovered applicant logs in cleanly with the original password
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": partial_email, "password": recovery_password},
        )
        assert login_resp.status_code == status.HTTP_200_OK
        assert login_resp.json()["session"]["user_id"] == str(partial_user_id)

        # Direct service-level race check: verifying a stale challenge for an account that
        # already has a password credential raises DuplicateCredentialError and leaves
        # ZERO orphaned UserAccount rows and does NOT overwrite the password.
        with session_factory() as db:
            user_count_before = len(db.execute(select(UserAccount)).scalars().all())
            hasher = PasswordHasher(settings=settings)
            stale_challenge = ApplicantEmailVerificationChallenge(
                email=partial_email,
                token_hash="b" * 64,
                password_hash=hasher.hash("DifferentPass99"),
                full_name="Stale Duplicate",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
            db.add(stale_challenge)
            db.flush()

            prov = OnboardingApplicantProvisioner(
                session=db,
                identity_service=IdentityService(db),
                password_repo=PasswordCredentialRepository(db),
                password_hasher=hasher,
                settings=settings,
            )
            with pytest.raises(DuplicateCredentialError):
                prov.admin_verify_and_provision_account(
                    stale_challenge.id, reviewer_user_id=uuid4()
                )

            # Nested savepoint guarantees ZERO orphan UserAccount was flushed and password unchanged
            user_count_after = len(db.execute(select(UserAccount)).scalars().all())
            assert user_count_after == user_count_before
            cred = PasswordCredentialRepository(db).get_password_credential(
                partial_user_id
            )
            assert cred is not None
            assert hasher.verify(cred.password_hash, recovery_password) is True
            assert hasher.verify(cred.password_hash, "DifferentPass99") is False
            db.rollback()
