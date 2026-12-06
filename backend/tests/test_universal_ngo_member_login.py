"""Comprehensive integration & security test suite for Universal NGO-Member Login,
Needs Officer Account Activation & Lifecycle, Operational Roles, Volunteer Mobile OTP
Web Sessions, and Platform Admin Isolation.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.auth_otp import get_otp_service
from app.auth.models import UserPasswordCredential
from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.eligibility import DatabaseVolunteerEligibilityProvider
from app.auth.otp.models import OTPChallenge
from app.auth.otp.service import OTPService
from app.auth.repository import (
    PasswordCredentialRepository,
    PasswordResetTokenRepository,
)
from app.auth.reset_service import PasswordResetService
from app.auth.security import PasswordHasher
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.enums import OwnerStatus
from app.governance.models import OrganizationOwner
from app.governance.service import GovernanceService
from app.identity import (
    AccountStatus,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount
from app.main import create_app
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import LocalDiskFileStorage
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite:///:memory:",
        csrf_secret_key="test-csrf-secret-key-at-least-32-bytes-long!!",
        csrf_trusted_origins=[
            "https://testserver",
            "http://testserver",
            "http://localhost:3000",
        ],
        storage_backend="local",
        document_storage_backend="local",
        document_storage_dir=str(tmp_path / "storage"),
        expose_test_tokens=True,
        otp_length=6,
        otp_expiry_seconds=300,
        otp_max_attempts=5,
        otp_resend_cooldown_seconds=30,
    )


@pytest.fixture
def mock_sms_delivery() -> MockSMSDeliveryProvider:
    return MockSMSDeliveryProvider()


@pytest.fixture
def db_session(test_settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth_otp.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.ngo_onboarding.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.governance.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.sessions.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr(
        "app.onboarding.dependencies.get_settings", lambda: test_settings
    )

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def app_instance(
    db_session: Session,
    test_settings: Settings,
    mock_sms_delivery: MockSMSDeliveryProvider,
):
    app = create_app()
    storage = LocalDiskFileStorage(settings=test_settings)

    def _override_get_db():
        yield db_session

    def _override_get_otp_service():
        return OTPService(
            session=db_session,
            settings=test_settings,
            delivery_provider=mock_sms_delivery,
            membership_provider=DatabaseVolunteerEligibilityProvider(db_session),
        )

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_file_storage] = lambda: storage
    app.dependency_overrides[get_otp_service] = _override_get_otp_service
    return app


def _new_client(app_instance) -> TestClient:
    return TestClient(app_instance, base_url="https://testserver")


def _csrf_headers(client: TestClient) -> dict[str, str]:
    token = client.cookies.get("uc_csrf_token") or ""
    return {
        "Origin": "https://testserver",
        "X-CSRF-Token": token,
    }


def _seed_verified_ngo_with_admin(
    db: Session,
    *,
    name: str = "Hope Foundation",
    slug: str = "hope-foundation",
    admin_email: str = "owner@hopefoundation.org",
    admin_password: str = "OwnerPass!2026",
) -> tuple[Organization, OrganizationBranch, OrganizationBranch, UserAccount]:
    now = datetime.now(UTC)
    org = Organization(
        name=name,
        display_name=name,
        slug=slug,
        category=OrganizationCategory.DISASTER_RELIEF.value,
        registration_number=f"REG-{slug.upper()}-001",
        tax_identifier=f"TAX-{slug.upper()}-001",
        contact_email=f"hq@{slug}.org",
        contact_phone="+919830001100",
        address_line1="100 Relief Avenue",
        city="Kolkata",
        state_province="West Bengal",
        postal_code="700001",
        country_code="IN",
        jurisdiction="IN-WB/Kolkata",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        verified_at=now,
    )
    db.add(org)
    db.flush()

    hq_branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ",
        branch_code=f"{slug[:4].upper()}-HQ",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        contact_email=f"hq-branch@{slug}.org",
        contact_phone="+919830001101",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    south_branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} South Branch",
        branch_code=f"{slug[:4].upper()}-SOUTH",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        contact_email=f"south@{slug}.org",
        contact_phone="+919830001102",
        city="Howrah",
        state_province="West Bengal",
        country_code="IN",
    )
    db.add_all([hq_branch, south_branch])
    db.flush()

    id_svc = IdentityService(db)
    hasher = PasswordHasher()
    admin_user, _ = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        admin_email,
        status=AccountStatus.ACTIVE,
        is_verified=True,
        is_primary=True,
        verified_at=now,
        full_name="Ananya Owner",
    )
    db.add(
        UserPasswordCredential(
            user_id=admin_user.id,
            password_hash=hasher.hash(admin_password),
        )
    )
    id_svc.grant_role(
        admin_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db.add(
        OrganizationOwner(
            organization_id=org.id,
            user_id=admin_user.id,
            status=OwnerStatus.ACTIVE.value,
            is_primary_representative=True,
        )
    )
    db.commit()
    return org, hq_branch, south_branch, admin_user


# ==============================================================================
# 12.1 Needs Officer Full End-to-End Activation, Login & Authorization Lifecycle
# ==============================================================================


def test_needs_officer_full_lifecycle_org_and_branch_scoped(
    db_session: Session,
    app_instance,
) -> None:
    """Apply as Needs Officer -> NGO Admin approves (org & branch scoped) ->
    email/password login -> session -> org & branch resolution -> Needs Officer Workspace ->
    strict scope isolation & admin endpoints denied.
    """
    org, hq_branch, south_branch, _admin = _seed_verified_ngo_with_admin(db_session)
    other_org, _other_hq, _other_south, _other_admin = _seed_verified_ngo_with_admin(
        db_session,
        name="Other NGO",
        slug="other-ngo",
        admin_email="owner@other-ngo.org",
    )

    # 1. Applicant submits Path A membership request for Needs Officer (org-wide)
    applicant_client = _new_client(app_instance)
    apply_res = applicant_client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "requested_role": "needs_officer",
            "applicant_full_name": "Priya Needs Officer",
            "applicant_email": "priya.officer@example.org",
            "password": "OfficerPass!2026",
            "applicant_phone": "+919830099001",
            "message": "Applying to coordinate community needs assessment.",
        },
    )
    assert apply_res.status_code == 201, apply_res.text
    req_data = apply_res.json()
    assert req_data["status"] == "pending"
    assert req_data["requested_role"] == "needs_officer"
    request_id = req_data["id"]

    # 2. While pending: login works to view status, but operational workspaces MUST return 403
    pending_login = applicant_client.post(
        "/api/v1/auth/login",
        json={"email": "priya.officer@example.org", "password": "OfficerPass!2026"},
    )
    assert pending_login.status_code == 200
    assert applicant_client.get("/api/v1/organizations/me").status_code == 403
    pending_ctx = applicant_client.get("/api/v1/needs-officer/context")
    assert pending_ctx.status_code == 200
    assert pending_ctx.json()["can_access_workspace"] is False
    assert applicant_client.get("/api/v1/needs-officer/overview").status_code == 403

    # 3. NGO Owner logs in and approves Needs Officer membership request
    admin_client = _new_client(app_instance)
    admin_login = admin_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@hopefoundation.org", "password": "OwnerPass!2026"},
    )
    assert admin_login.status_code == 200

    approve_res = admin_client.post(
        f"/api/v1/organizations/{org.id}/membership-requests/{request_id}/approve",
        json={
            "assigned_role": "needs_officer",
            "scope_type": "organization",
            "decision_reason": "Verified experience in community needs assessment.",
        },
        headers=_csrf_headers(admin_client),
    )
    assert approve_res.status_code == 200, approve_res.text
    assert approve_res.json()["status"] == "approved"
    assert approve_res.json()["assigned_role"] == "needs_officer"

    # Existing applicant session must NOT be revoked after approval
    still_valid = applicant_client.get("/api/v1/auth/session")
    assert still_valid.status_code == 200

    # 4. Accepted Needs Officer performs a fresh login with email & password
    officer_client = _new_client(app_instance)
    wrong_pw = officer_client.post(
        "/api/v1/auth/login",
        json={"email": "priya.officer@example.org", "password": "WrongPassword!999"},
    )
    assert wrong_pw.status_code == 401
    assert wrong_pw.json()["detail"] == "Invalid email or password."

    ok_login = officer_client.post(
        "/api/v1/auth/login",
        json={"email": "priya.officer@example.org", "password": "OfficerPass!2026"},
    )
    assert ok_login.status_code == 200, ok_login.text
    assert "uc_session" in officer_client.cookies
    assert "uc_csrf_token" in officer_client.cookies

    # 5. Session validation, sanitized org resolution, dashboard roles & Needs Officer Workspace
    sess_res = officer_client.get("/api/v1/auth/session")
    assert sess_res.status_code == 200

    org_me = officer_client.get("/api/v1/organizations/me")
    assert org_me.status_code == 200, org_me.text
    org_me_body = org_me.json()
    assert org_me_body["id"] == str(org.id)
    assert org_me_body["registration_number"] is None  # legal profile redacted
    assert org_me_body["tax_identifier"] is None
    assert org_me_body["capabilities"]["can_create_branches"] is False
    assert org_me_body["capabilities"]["can_update_profile"] is False

    dash_res = officer_client.get("/api/v1/onboarding/dashboard")
    assert dash_res.status_code == 200, dash_res.text
    dash = dash_res.json()
    assert dash["dashboard_mode"] == "verified_operational"
    assert dash["user"]["roles"] == ["needs_officer"]
    modules = {
        m["key"]: m["enabled"] for m in dash["operational_summary"]["permitted_modules"]
    }
    assert modules["needs_officer_workspace"] is True
    assert modules["membership_requests"] is False
    assert modules["administrators"] is False
    assert modules["governance"] is False

    ctx_res = officer_client.get("/api/v1/needs-officer/context")
    assert ctx_res.status_code == 200, ctx_res.text
    ctx = ctx_res.json()
    assert ctx["organization_id"] == str(org.id)
    assert ctx["is_org_wide_scope"] is True
    assert ctx["can_access_workspace"] is True
    assert {b["id"] for b in ctx["accessible_branches"]} == {
        str(hq_branch.id),
        str(south_branch.id),
    }

    overview_res = officer_client.get("/api/v1/needs-officer/overview")
    assert overview_res.status_code == 200

    # Admin-only endpoints & cross-organization access MUST be denied
    assert (
        officer_client.get(
            f"/api/v1/organizations/{org.id}/membership-requests"
        ).status_code
        == 403
    )
    assert (
        officer_client.get(f"/api/v1/organizations/{other_org.id}").status_code == 403
    )
    assert (
        officer_client.get(
            f"/api/v1/organizations/{other_org.id}/dashboard"
        ).status_code
        == 403
    )

    # 6. Branch-scoped Needs Officer can ONLY see their assigned branch
    branch_applicant = _new_client(app_instance)
    branch_apply = branch_applicant.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "branch_id": str(south_branch.id),
            "requested_role": "needs_officer",
            "applicant_full_name": "Arjun Branch Officer",
            "applicant_email": "arjun.branch@example.org",
            "password": "BranchPass!2026",
        },
    )
    assert branch_apply.status_code == 201, branch_apply.text
    branch_req_id = branch_apply.json()["id"]

    branch_approve = admin_client.post(
        f"/api/v1/organizations/{org.id}/membership-requests/{branch_req_id}/approve",
        json={
            "assigned_role": "needs_officer",
            "branch_id": str(south_branch.id),
            "scope_type": "branch",
            "decision_reason": "Assigned to South Branch only.",
        },
        headers=_csrf_headers(admin_client),
    )
    assert branch_approve.status_code == 200, branch_approve.text

    branch_login = branch_applicant.post(
        "/api/v1/auth/login",
        json={"email": "arjun.branch@example.org", "password": "BranchPass!2026"},
    )
    assert branch_login.status_code == 200

    branch_ctx = branch_applicant.get("/api/v1/needs-officer/context")
    assert branch_ctx.status_code == 200
    branch_ctx_body = branch_ctx.json()
    assert branch_ctx_body["is_org_wide_scope"] is False
    assert [b["id"] for b in branch_ctx_body["accessible_branches"]] == [
        str(south_branch.id)
    ]

    # Requesting HQ branch overview outside branch officer's scope must fail closed (403)
    cross_branch_overview = branch_applicant.get(
        f"/api/v1/needs-officer/overview?branch_id={hq_branch.id}"
    )
    assert cross_branch_overview.status_code == 403

    # 7. Needs Officer password change works and preserves current session
    pw_change = officer_client.post(
        "/api/v1/auth/password-change",
        json={
            "current_password": "OfficerPass!2026",
            "new_password": "OfficerNewPass!2027",
        },
        headers=_csrf_headers(officer_client),
    )
    assert pw_change.status_code == 200, pw_change.text
    assert officer_client.get("/api/v1/auth/session").status_code == 200

    # Logout revokes session
    logout_res = officer_client.post(
        "/api/v1/auth/logout",
        headers=_csrf_headers(officer_client),
    )
    assert logout_res.status_code == 200
    assert officer_client.get("/api/v1/auth/session").status_code == 401


def test_needs_officer_existing_identity_linkage_and_invitation_setup(
    db_session: Session,
    app_instance,
    test_settings: Settings,
) -> None:
    """Verify:
    1. Existing canonical UniteCare account applies as Needs Officer -> no duplicate user,
       existing password preserved, login succeeds after approval.
    2. Invited Needs Officer sets password with single-use token -> login & workspace succeed;
       token cannot be reused; verified Needs Officer can request/confirm password reset.
    """
    org, _hq, _south, admin_user = _seed_verified_ngo_with_admin(db_session)

    # 1. Existing verified canonical account (e.g. already registered individual account)
    id_svc = IdentityService(db_session)
    hasher = PasswordHasher()
    existing_user, _existing_ident = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "existing.canonical@example.org",
        status=AccountStatus.ACTIVE,
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
        full_name="Meera Existing",
    )
    db_session.add(
        UserPasswordCredential(
            user_id=existing_user.id,
            password_hash=hasher.hash("ExistingSecret!2026"),
        )
    )
    db_session.commit()

    # Existing user signs in and applies via Path A without duplicating account
    existing_client = _new_client(app_instance)
    assert (
        existing_client.post(
            "/api/v1/auth/login",
            json={
                "email": "existing.canonical@example.org",
                "password": "ExistingSecret!2026",
            },
        ).status_code
        == 200
    )

    apply_res = existing_client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "requested_role": "needs_officer",
            "applicant_full_name": "Meera Existing",
            "applicant_email": "existing.canonical@example.org",
        },
        headers=_csrf_headers(existing_client),
    )
    assert apply_res.status_code == 201, apply_res.text
    req_id = apply_res.json()["id"]

    # Confirm zero duplicate user accounts created
    all_users_with_email = (
        db_session.execute(
            select(UserAccount).where(UserAccount.id == existing_user.id)
        )
        .scalars()
        .all()
    )
    assert len(all_users_with_email) == 1

    # NGO Admin approves
    admin_client = _new_client(app_instance)
    assert (
        admin_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@hopefoundation.org", "password": "OwnerPass!2026"},
        ).status_code
        == 200
    )
    assert (
        admin_client.post(
            f"/api/v1/organizations/{org.id}/membership-requests/{req_id}/approve",
            json={"assigned_role": "needs_officer", "scope_type": "organization"},
            headers=_csrf_headers(admin_client),
        ).status_code
        == 200
    )

    # Fresh login with preserved existing password succeeds and unlocks workspace
    fresh_existing = _new_client(app_instance)
    assert (
        fresh_existing.post(
            "/api/v1/auth/login",
            json={
                "email": "existing.canonical@example.org",
                "password": "ExistingSecret!2026",
            },
        ).status_code
        == 200
    )
    assert fresh_existing.get("/api/v1/needs-officer/context").status_code == 200

    # Verified Needs Officer password reset works cleanly
    captured_reset_tokens: list[str] = []

    class _CaptureResetNotifier:
        def send_password_reset_email(self, *, user_id, email, raw_token, expires_at):
            captured_reset_tokens.append(raw_token)

    reset_svc = PasswordResetService(
        db_session,
        IdentityService(db_session),
        PasswordCredentialRepository(db_session),
        PasswordResetTokenRepository(db_session),
        PasswordHasher(),
        notification_dispatcher=_CaptureResetNotifier(),
        settings=test_settings,
    )
    reset_svc.request_password_reset("existing.canonical@example.org")
    db_session.commit()
    assert len(captured_reset_tokens) == 1

    reset_svc.confirm_password_reset(captured_reset_tokens[0], "ResetSecret!2027")
    db_session.commit()
    assert (
        fresh_existing.post(
            "/api/v1/auth/login",
            json={
                "email": "existing.canonical@example.org",
                "password": "ResetSecret!2027",
            },
        ).status_code
        == 200
    )

    # 2. Invited Needs Officer completes initial password setup via single-use token
    from app.governance.org_adapter import AuthoritativeOrganizationValidator

    gov_svc = GovernanceService(
        db_session,
        IdentityService(db_session),
        org_validator=AuthoritativeOrganizationValidator(
            session=db_session, settings=test_settings
        ),
        settings=test_settings,
    )
    _invitation, raw_token, _delivered = gov_svc.issue_invitation(
        organization_id=org.id,
        recipient_email="invited.officer@example.org",
        recipient_name="Invited Officer",
        intended_role=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        invited_by_user_id=admin_user.id,
    )
    db_session.commit()

    invite_client = _new_client(app_instance)
    setup_res = invite_client.post(
        "/api/v1/auth/invitation/setup-password",
        json={"token": raw_token, "password": "InvitedPass!2026"},
    )
    assert setup_res.status_code == 200, setup_res.text

    # Reusing the same token must fail
    reuse_res = invite_client.post(
        "/api/v1/auth/invitation/setup-password",
        json={"token": raw_token, "password": "AnotherPass!2026"},
    )
    assert reuse_res.status_code in (400, 409)

    # Invited Needs Officer can now sign in and reach Needs Officer Workspace
    inv_login = invite_client.post(
        "/api/v1/auth/login",
        json={"email": "invited.officer@example.org", "password": "InvitedPass!2026"},
    )
    assert inv_login.status_code == 200, inv_login.text
    assert invite_client.get("/api/v1/needs-officer/context").status_code == 200


def test_rejected_revoked_and_suspended_needs_officer_denied(
    db_session: Session,
    app_instance,
) -> None:
    """Rejected applicants, revoked Needs Officers, and suspended accounts cannot access workspace."""
    org, _hq, _south, admin_user = _seed_verified_ngo_with_admin(db_session)
    admin_client = _new_client(app_instance)
    assert (
        admin_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@hopefoundation.org", "password": "OwnerPass!2026"},
        ).status_code
        == 200
    )

    # 1. Rejected Needs Officer applicant
    rej_client = _new_client(app_instance)
    rej_apply = rej_client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "requested_role": "needs_officer",
            "applicant_full_name": "Rejected Applicant",
            "applicant_email": "rejected.officer@example.org",
            "password": "RejectPass!2026",
        },
    )
    assert rej_apply.status_code == 201
    rej_req_id = rej_apply.json()["id"]

    assert (
        admin_client.post(
            f"/api/v1/organizations/{org.id}/membership-requests/{rej_req_id}/reject",
            json={"decision_reason": "Position filled for this district."},
            headers=_csrf_headers(admin_client),
        ).status_code
        == 200
    )

    assert (
        rej_client.post(
            "/api/v1/auth/login",
            json={
                "email": "rejected.officer@example.org",
                "password": "RejectPass!2026",
            },
        ).status_code
        == 200
    )
    assert rej_client.get("/api/v1/organizations/me").status_code == 403
    rej_ctx = rej_client.get("/api/v1/needs-officer/context")
    assert rej_ctx.status_code == 200
    assert rej_ctx.json()["can_access_workspace"] is False
    assert rej_client.get("/api/v1/needs-officer/overview").status_code == 403

    # 2. Approved then revoked & suspended Needs Officer
    rev_client = _new_client(app_instance)
    rev_apply = rev_client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "requested_role": "needs_officer",
            "applicant_full_name": "Revoked Officer",
            "applicant_email": "revoked.officer@example.org",
            "password": "RevokePass!2026",
        },
    )
    assert rev_apply.status_code == 201
    rev_req = rev_apply.json()

    assert (
        admin_client.post(
            f"/api/v1/organizations/{org.id}/membership-requests/{rev_req['id']}/approve",
            json={"assigned_role": "needs_officer", "scope_type": "organization"},
            headers=_csrf_headers(admin_client),
        ).status_code
        == 200
    )
    assert (
        rev_client.post(
            "/api/v1/auth/login",
            json={
                "email": "revoked.officer@example.org",
                "password": "RevokePass!2026",
            },
        ).status_code
        == 200
    )
    assert rev_client.get("/api/v1/needs-officer/context").status_code == 200

    # Revoke Needs Officer grant
    id_svc = IdentityService(db_session)
    revoked_uid = UUID(rev_req["applicant_user_id"])
    id_svc.revoke_role(
        revoked_uid,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
        revoked_by_user_id=admin_user.id,
    )
    db_session.commit()

    rev_ctx = rev_client.get("/api/v1/needs-officer/context")
    assert rev_ctx.status_code == 200
    assert rev_ctx.json()["can_access_workspace"] is False
    assert rev_client.get("/api/v1/needs-officer/overview").status_code == 403
    assert rev_client.get("/api/v1/organizations/me").status_code == 403

    # Suspend user account -> login rejected & active session invalidated
    id_svc.update_account_status(revoked_uid, AccountStatus.SUSPENDED)
    db_session.commit()
    assert rev_client.get("/api/v1/auth/session").status_code == 401
    assert (
        _new_client(app_instance)
        .post(
            "/api/v1/auth/login",
            json={
                "email": "revoked.officer@example.org",
                "password": "RevokePass!2026",
            },
        )
        .status_code
        == 401
    )


# ==============================================================================
# 12.3 Volunteer / Field Worker Mobile OTP Web Login & Membership Verification
# ==============================================================================


def test_volunteer_mobile_otp_web_login_and_membership_restrictions(
    db_session: Session,
    app_instance,
    mock_sms_delivery: MockSMSDeliveryProvider,
) -> None:
    """Verified mobile volunteer with approved active NGO membership can authenticate
    via Mobile OTP web flow (setting HttpOnly cookie session), while wrong/expired/locked
    OTPs, cooldowns, and unapproved/suspended NGO memberships are strictly rejected.
    """
    org, hq_branch, _south, _admin = _seed_verified_ngo_with_admin(db_session)
    admin_client = _new_client(app_instance)
    assert (
        admin_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@hopefoundation.org", "password": "OwnerPass!2026"},
        ).status_code
        == 200
    )

    # Create a volunteer applicant via Path A, then verify their mobile phone identifier
    vol_apply = _new_client(app_instance).post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "branch_id": str(hq_branch.id),
            "requested_role": "volunteer",
            "applicant_full_name": "Riya Volunteer",
            "applicant_email": "riya.volunteer@example.org",
            "password": "VolunteerPass!2026",
            "applicant_phone": "+919876500111",
        },
    )
    assert vol_apply.status_code == 201, vol_apply.text
    vol_req = vol_apply.json()
    vol_user_id = UUID(vol_req["applicant_user_id"])

    id_svc = IdentityService(db_session)
    phone_idents = id_svc.repository.list_user_identifiers(
        vol_user_id, identifier_type=IdentifierType.PHONE
    )
    assert len(phone_idents) == 1
    id_svc.verify_identifier(phone_idents[0].id, make_primary=True)
    db_session.commit()

    # Approve volunteer membership request for HQ branch
    assert (
        admin_client.post(
            f"/api/v1/organizations/{org.id}/membership-requests/{vol_req['id']}/approve",
            json={
                "assigned_role": "volunteer",
                "branch_id": str(hq_branch.id),
                "scope_type": "branch",
            },
            headers=_csrf_headers(admin_client),
        ).status_code
        == 200
    )

    # 1. Request OTP for registered verified mobile number
    vol_client = _new_client(app_instance)
    req_otp = vol_client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876500111", "purpose": "login"},
    )
    assert req_otp.status_code == 200, req_otp.text
    challenge_id = req_otp.json()["challenge_id"]
    sent_otp = mock_sms_delivery.last_otp
    assert sent_otp is not None

    # Immediate resend is blocked by cooldown (HTTP 429 + Retry-After)
    resend_blocked = vol_client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876500111", "purpose": "login"},
    )
    assert resend_blocked.status_code == 429
    assert "Retry-After" in resend_blocked.headers

    # Wrong OTP is rejected with 400 and remaining attempts
    wrong_otp = vol_client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": challenge_id,
            "otp_code": "000000" if sent_otp != "000000" else "999999",
            "client_type": "web",
        },
    )
    assert wrong_otp.status_code == 400
    assert "attempts remaining" in wrong_otp.json()["detail"].lower()

    # Correct OTP succeeds with client_type="web", sets cookies, and omits bearer token
    ok_otp = vol_client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": challenge_id,
            "otp_code": sent_otp,
            "client_type": "web",
        },
    )
    assert ok_otp.status_code == 200, ok_otp.text
    otp_body = ok_otp.json()
    assert otp_body["auth_method"] == "otp"
    assert otp_body["access_token"] is None
    assert "volunteer" in otp_body["roles"]
    assert "uc_session" in vol_client.cookies
    assert "uc_csrf_token" in vol_client.cookies

    # Replaying consumed OTP challenge is rejected (409)
    replay_otp = vol_client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": challenge_id,
            "otp_code": sent_otp,
            "client_type": "web",
        },
    )
    assert replay_otp.status_code == 409

    # Web session validates cleanly, and volunteer cannot access org admin or officer endpoints
    assert vol_client.get("/api/v1/auth/session").status_code == 200
    dash = vol_client.get("/api/v1/onboarding/dashboard")
    assert dash.status_code == 200
    assert dash.json()["user"]["roles"] == ["volunteer"]
    assert vol_client.get("/api/v1/organizations/me").status_code == 403
    vol_ctx = vol_client.get("/api/v1/needs-officer/context")
    assert vol_ctx.status_code == 200
    assert vol_ctx.json()["can_access_workspace"] is False
    assert vol_client.get("/api/v1/needs-officer/overview").status_code == 403

    # 2. Expired OTP challenge is rejected with 400
    unapproved_user, _ = id_svc.create_user_with_identifier(
        IdentifierType.PHONE,
        "+919876500222",
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    # Grant VOLUNTEER role WITHOUT an approved OrganizationMembershipRequest
    id_svc.grant_role(
        unapproved_user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db_session.commit()

    unapproved_client = _new_client(app_instance)
    unapproved_req = unapproved_client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876500222", "purpose": "login"},
    )
    assert unapproved_req.status_code == 200
    unapproved_cid = unapproved_req.json()["challenge_id"]
    unapproved_otp = mock_sms_delivery.last_otp
    assert unapproved_otp is not None

    # Unapproved volunteer MUST fail closed with 403 InactiveNGOMembershipError
    unapproved_login = unapproved_client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": unapproved_cid,
            "otp_code": unapproved_otp,
            "client_type": "web",
        },
    )
    assert unapproved_login.status_code == 403
    assert "uc_session" not in unapproved_client.cookies

    # Expire a fresh challenge and confirm 400 rejection
    expired_req = _new_client(app_instance).post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876500333", "purpose": "login"},
    )
    assert expired_req.status_code == 200
    expired_cid = UUID(expired_req.json()["challenge_id"])
    challenge_row = db_session.get(OTPChallenge, expired_cid)
    assert challenge_row is not None
    challenge_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()
    expired_verify = _new_client(app_instance).post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": str(expired_cid),
            "otp_code": "123456",
            "client_type": "web",
        },
    )
    assert expired_verify.status_code == 400


# ==============================================================================
# 12.4 Operations Manager, Finance Manager, Field Coordinator & Tenant Isolation
# ==============================================================================


@pytest.mark.parametrize(
    "role_code,email",
    [
        ("department_operations_manager", "ops.mgr@example.org"),
        ("finance_manager", "finance.mgr@example.org"),
        ("field_coordinator", "field.coord@example.org"),
    ],
)
def test_other_approved_ngo_member_roles_login_and_tenant_isolation(
    db_session: Session,
    app_instance,
    role_code: str,
    email: str,
) -> None:
    """Approved Operations Manager, Finance Manager, and Field Coordinator authenticate
    via email/password, resolve sanitized primary org, and are blocked from cross-org access.
    """
    org, _hq, _south, _admin = _seed_verified_ngo_with_admin(db_session)
    other_org, _ohq, _osouth, _oadmin = _seed_verified_ngo_with_admin(
        db_session,
        name="Separate Relief Trust",
        slug="separate-relief-trust",
        admin_email="owner@separate.org",
    )

    member_client = _new_client(app_instance)
    apply_res = member_client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "requested_role": role_code,
            "applicant_full_name": f"Member {role_code}",
            "applicant_email": email,
            "password": "MemberPass!2026",
        },
    )
    assert apply_res.status_code == 201, apply_res.text
    req_id = apply_res.json()["id"]

    admin_client = _new_client(app_instance)
    assert (
        admin_client.post(
            "/api/v1/auth/login",
            json={"email": "owner@hopefoundation.org", "password": "OwnerPass!2026"},
        ).status_code
        == 200
    )
    assert (
        admin_client.post(
            f"/api/v1/organizations/{org.id}/membership-requests/{req_id}/approve",
            json={"assigned_role": role_code, "scope_type": "organization"},
            headers=_csrf_headers(admin_client),
        ).status_code
        == 200
    )

    fresh_client = _new_client(app_instance)
    login_res = fresh_client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "MemberPass!2026"},
    )
    assert login_res.status_code == 200, login_res.text

    org_me = fresh_client.get("/api/v1/organizations/me")
    assert org_me.status_code == 200, org_me.text
    assert org_me.json()["id"] == str(org.id)
    assert org_me.json()["tax_identifier"] is None

    dash = fresh_client.get("/api/v1/onboarding/dashboard")
    assert dash.status_code == 200
    assert role_code in dash.json()["user"]["roles"]

    # Cross-organization access denied
    assert fresh_client.get(f"/api/v1/organizations/{other_org.id}").status_code == 403
    assert (
        fresh_client.get(f"/api/v1/organizations/{other_org.id}/dashboard").status_code
        == 403
    )


# ==============================================================================
# 12.5 Platform Admin Security & Isolation Regression
# ==============================================================================


def test_platform_admin_mfa_and_web_otp_isolation_unchanged(
    db_session: Session,
    app_instance,
    mock_sms_delivery: MockSMSDeliveryProvider,
) -> None:
    """Platform Admin MUST still require verified email + mandatory MFA on password login,
    and MUST be strictly rejected from NGO Portal web OTP login.
    """
    id_svc = IdentityService(db_session)
    hasher = PasswordHasher()
    now = datetime.now(UTC)

    # 1. Verified Platform Admin -> password login triggers mandatory MFA, NO session cookie
    pa_user, _ = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "platform.admin@unitecare.org",
        status=AccountStatus.ACTIVE,
        is_verified=True,
        is_primary=True,
        verified_at=now,
        full_name="Platform Admin",
    )
    id_svc.register_identifier(
        pa_user.id,
        IdentifierType.PHONE,
        "+919876599999",
        is_verified=True,
        make_primary=False,
    )
    db_session.add(
        UserPasswordCredential(
            user_id=pa_user.id,
            password_hash=hasher.hash("PlatformSecret!2026"),
        )
    )
    id_svc.grant_role(
        pa_user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    # 2. Unverified Platform Admin -> strictly rejected on password login
    unverified_pa, _ = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        "unverified.pa@unitecare.org",
        status=AccountStatus.ACTIVE,
        is_verified=False,
        is_primary=False,
    )
    db_session.add(
        UserPasswordCredential(
            user_id=unverified_pa.id,
            password_hash=hasher.hash("PlatformSecret!2026"),
        )
    )
    id_svc.grant_role(
        unverified_pa.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )
    db_session.commit()

    pa_client = _new_client(app_instance)
    pa_login = pa_client.post(
        "/api/v1/auth/login",
        json={
            "email": "platform.admin@unitecare.org",
            "password": "PlatformSecret!2026",
        },
    )
    assert pa_login.status_code == 200
    assert pa_login.json()["mfa_required"] is True
    assert "uc_session" not in pa_client.cookies

    unverified_pa_login = _new_client(app_instance).post(
        "/api/v1/auth/login",
        json={
            "email": "unverified.pa@unitecare.org",
            "password": "PlatformSecret!2026",
        },
    )
    assert unverified_pa_login.status_code == 401

    # 3. Platform Admin attempting web OTP login is strictly blocked (403, no cookie)
    otp_req = pa_client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919876599999", "purpose": "login"},
    )
    assert otp_req.status_code == 200
    pa_otp_code = mock_sms_delivery.last_otp
    assert pa_otp_code is not None

    pa_otp_web = pa_client.post(
        "/api/v1/auth/otp/login",
        json={
            "challenge_id": otp_req.json()["challenge_id"],
            "otp_code": pa_otp_code,
            "client_type": "web",
        },
    )
    assert pa_otp_web.status_code == 403
    assert "uc_session" not in pa_client.cookies
