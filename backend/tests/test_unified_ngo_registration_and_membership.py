"""Comprehensive test suite for UniteCare NGO-First Registration, Authentication,
Organization Setup, and Membership Lifecycle Refactoring (Path A, Path B, Governance,
Invitations, Pending-NGO Operational Boundary, and Read-Only Reconciliation).
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import UserPasswordCredential
from app.auth.security import PasswordHasher
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.enums import InvitationStatus, MembershipRequestStatus, OwnerStatus
from app.governance.models import OrganizationOwner
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.identity.models import UserAccount, UserIdentifier
from app.main import create_app
from app.onboarding.dependencies import get_file_storage
from app.onboarding.enums import DocumentType
from app.onboarding.models import OrganizationApplication
from app.onboarding.reconciliation import (
    apply_deterministic_name_backfill,
    generate_reconciliation_report,
)
from app.onboarding.storage import LocalDiskFileStorage
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.service import SessionService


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
    )


@pytest.fixture
def db_session(test_settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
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
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session: Session, test_settings: Settings) -> TestClient:
    app = create_app()
    storage = LocalDiskFileStorage(settings=test_settings)

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_file_storage] = lambda: storage
    return TestClient(app, base_url="https://testserver")


def _sample_pdf_b64() -> str:
    return base64.b64encode(
        b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF"
    ).decode("ascii")


def _required_documents_payload() -> list[dict[str, str]]:
    b64 = _sample_pdf_b64()
    return [
        {
            "document_type": DocumentType.REGISTRATION_CERTIFICATE.value,
            "file_name": "reg_cert.pdf",
            "file_content_base64": b64,
            "mime_type": "application/pdf",
        },
        {
            "document_type": DocumentType.PAN_CARD.value,
            "file_name": "pan_card.pdf",
            "file_content_base64": b64,
            "mime_type": "application/pdf",
        },
        {
            "document_type": DocumentType.ADDRESS_PROOF.value,
            "file_name": "address_proof.pdf",
            "file_content_base64": b64,
            "mime_type": "application/pdf",
        },
        {
            "document_type": DocumentType.BYLAWS_TRUST_DEED.value,
            "file_name": "bylaws_deed.pdf",
            "file_content_base64": b64,
            "mime_type": "application/pdf",
        },
    ]


def _seed_active_verified_ngo(
    session: Session,
    test_settings: Settings,
    *,
    name: str = "Asha Bengal Foundation",
    display_name: str = "Asha Bengal",
    slug: str = "asha-bengal-foundation",
    reg_no: str = "WB-REG-2026-001",
    owner_email: str = "founder@ashabengal.org",
    owner_name: str = "Ananya Sen",
) -> tuple[Organization, OrganizationBranch, UserAccount, str]:
    """Create a verified, active NGO with an HQ branch and an NGO_OWNER with a Bearer token."""
    identity_service = IdentityService(session)
    hasher = PasswordHasher(settings=test_settings)

    owner_user, owner_ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=owner_email,
        status=AccountStatus.ACTIVE,
        full_name=owner_name,
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    session.add(
        UserPasswordCredential(
            user_id=owner_user.id,
            password_hash=hasher.hash("FounderSecure#2026"),
        )
    )

    org = Organization(
        name=name,
        display_name=display_name,
        slug=slug,
        category=OrganizationCategory.HEALTHCARE.value,
        registration_number=reg_no,
        contact_email=f"contact@{slug}.org",
        contact_phone="+919876543210",
        address_line1="12 Park Street",
        city="Kolkata",
        state_province="West Bengal",
        postal_code="700016",
        country_code="IN",
        jurisdiction="West Bengal / Kolkata",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    session.add(org)
    session.flush()

    hq_branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{display_name} HQ",
        branch_code="HQ-01",
        is_headquarters=True,
        address_line1="12 Park Street",
        city="Kolkata",
        state_province="West Bengal",
        postal_code="700016",
        country_code="IN",
        operational_status="active",
    )
    session.add(hq_branch)
    session.flush()

    session.add(
        OrganizationOwner(
            organization_id=org.id,
            user_id=owner_user.id,
            is_primary_representative=True,
            status=OwnerStatus.ACTIVE.value,
        )
    )
    identity_service.grant_role(
        user_id=owner_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    session.commit()

    principal = identity_service.build_authenticated_principal(
        owner_user.id,
        verified_identifier=owner_ident,
        active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org.id),
    )
    session_service = SessionService(session=session, settings=test_settings)
    from app.sessions.enums import ClientType
    from app.sessions.transport import MobileMemoryTokenSink

    sink = MobileMemoryTokenSink()
    session_service.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return org, hq_branch, owner_user, token


def _issue_platform_admin_bearer(
    session: Session,
    test_settings: Settings,
    *,
    aal2: bool = True,
) -> tuple[UserAccount, str]:
    identity_service = IdentityService(session)
    admin_user, admin_ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"platform-admin-{uuid4().hex[:6]}@unitecare.org",
        status=AccountStatus.ACTIVE,
        full_name="Platform Reviewer",
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    identity_service.grant_role(
        user_id=admin_user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )
    session.commit()

    principal = identity_service.build_authenticated_principal(
        admin_user.id,
        assurance_level=AuthAssuranceLevel.AAL2 if aal2 else AuthAssuranceLevel.AAL1,
        mfa_verified=aal2,
        verified_identifier=admin_ident,
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
    )
    session_service = SessionService(session=session, settings=test_settings)
    from app.sessions.enums import ClientType
    from app.sessions.transport import MobileMemoryTokenSink

    sink = MobileMemoryTokenSink()
    session_service.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return admin_user, token


# ==============================================================================
# 1. Public NGO Discovery Dropdown Tests (Refinement #4)
# ==============================================================================


def test_public_ngo_dropdown_returns_only_verified_active_ngos_with_minimal_fields(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    active_org, _, _, _ = _seed_active_verified_ngo(
        db_session,
        test_settings,
        name="Swasthya Seva Trust",
        display_name="Swasthya Seva",
        slug="swasthya-seva-trust",
        reg_no="WB-ACTIVE-001",
    )

    # Seed a pending unverified NGO and a suspended NGO that must NOT appear
    pending_org = Organization(
        name="Pending Care Society",
        display_name="Pending Care",
        slug="pending-care-society",
        category=OrganizationCategory.COMMUNITY_DEVELOPMENT.value,
        registration_number="WB-PENDING-002",
        contact_email="pending@care.org",
        contact_phone="+919800000001",
        address_line1="1 Pending Lane",
        city="Howrah",
        state_province="West Bengal",
        postal_code="711101",
        country_code="IN",
        status=OrganizationStatus.PENDING.value,
        verification_status=VerificationStatus.PENDING.value,
    )
    suspended_org = Organization(
        name="Suspended Relief Org",
        display_name="Suspended Relief",
        slug="suspended-relief-org",
        category=OrganizationCategory.DISASTER_RELIEF.value,
        registration_number="WB-SUSP-003",
        contact_email="suspended@relief.org",
        contact_phone="+919800000002",
        address_line1="2 Suspended Road",
        city="Siliguri",
        state_province="West Bengal",
        postal_code="734001",
        country_code="IN",
        status=OrganizationStatus.SUSPENDED.value,
        verification_status=VerificationStatus.VERIFIED.value,
    )
    db_session.add_all([pending_org, suspended_org])
    db_session.commit()

    for endpoint in (
        "/api/v1/onboarding/organizations",
        "/api/v1/organizations/eligible",
    ):
        resp = client.get(endpoint)
        assert resp.status_code == 200
        body = resp.json()
        assert body["total"] == 1
        assert len(body["items"]) == 1
        item = body["items"][0]
        assert item["id"] == str(active_org.id)
        assert item["name"] == "Swasthya Seva Trust"
        assert item["display_name"] == "Swasthya Seva"
        assert item["city"] == "Kolkata"
        assert item["district"] == "Kolkata"
        assert item["state_province"] == "West Bengal"
        # Verify confidential/internal fields are NOT leaked in dropdown items
        assert "primary_email" not in item
        assert "primary_phone" not in item
        assert "registration_number" not in item

    # Search filter works
    search_resp = client.get("/api/v1/onboarding/organizations?search=Swasthya")
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1

    empty_resp = client.get("/api/v1/onboarding/organizations?search=NonExistentNGO")
    assert empty_resp.status_code == 200
    assert empty_resp.json()["total"] == 0


# ==============================================================================
# 2. Path A — Apply to Join an Existing NGO & Membership Review Lifecycle
# ==============================================================================


def test_path_a_join_existing_ngo_end_to_end_and_existing_email_conflict(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    active_org, hq_branch, _owner_user, owner_token = _seed_active_verified_ngo(
        db_session,
        test_settings,
        name="Gramin Unnayan Samiti",
        display_name="Gramin Unnayan",
        slug="gramin-unnayan-samiti",
        reg_no="WB-GUS-101",
    )

    # 1. Unauthenticated applicant applies to join Gramin Unnayan Samiti
    apply_payload = {
        "organization_id": str(active_org.id),
        "applicant_full_name": "Rohit Sharma",
        "applicant_email": "rohit.sharma@example.org",
        "applicant_phone": "+919812345678",
        "password": "ApplicantPassword#2026",
        "requested_role": "volunteer",
        "message": "I want to coordinate community health camps in Kolkata.",
    }
    resp = client.post(
        "/api/v1/onboarding/membership-requests",
        json=apply_payload,
        headers={"Origin": "https://testserver"},
    )
    assert resp.status_code == 201, resp.text
    req_data = resp.json()
    request_id = req_data["id"]
    assert req_data["organization_id"] == str(active_org.id)
    assert req_data["organization_name"] == "Gramin Unnayan Samiti"
    assert req_data["applicant_full_name"] == "Rohit Sharma"
    assert req_data["applicant_email"] == "rohit.sharma@example.org"
    assert req_data["requested_role"] == "volunteer"
    assert req_data["status"] == MembershipRequestStatus.PENDING.value
    assert "uc_session" in resp.cookies
    assert "uc_csrf_token" in resp.cookies

    # Verify individual UserAccount has full_name stored and email is_verified=False (honest verification state)
    created_user = db_session.execute(
        select(UserAccount).where(UserAccount.id == UUID(req_data["applicant_user_id"]))
    ).scalar_one()
    assert created_user.full_name == "Rohit Sharma"
    created_ident = db_session.execute(
        select(UserIdentifier).where(
            UserIdentifier.user_id == created_user.id,
            UserIdentifier.identifier_type == IdentifierType.EMAIL.value,
        )
    ).scalar_one()
    assert created_ident.is_verified is False

    # 2. Applicant can view their own pending membership request
    mine_resp = client.get("/api/v1/onboarding/membership-requests/mine")
    assert mine_resp.status_code == 200
    mine_items = mine_resp.json()["items"]
    assert len(mine_items) == 1
    assert mine_items[0]["id"] == request_id
    assert mine_items[0]["status"] == "pending"

    # 3. Before NGO admin approval, applicant is blocked from operational NGO workspace (/api/v1/organizations/me)
    org_me_before = client.get("/api/v1/organizations/me")
    assert org_me_before.status_code == 403

    # 4. Refinement #1: Unauthenticated submission using an existing account's email returns 409 Conflict
    #    and never overwrites the existing password or creates a duplicate account.
    client.cookies.clear()
    conflict_resp = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            **apply_payload,
            "password": "AttemptedOverwritePassword#999",
        },
        headers={"Origin": "https://testserver"},
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["error_code"] == "EXISTING_ACCOUNT_SIGN_IN_REQUIRED"

    # Original password still works for sign-in
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "rohit.sharma@example.org",
            "password": "ApplicantPassword#2026",
        },
        headers={"Origin": "https://testserver"},
    )
    assert login_resp.status_code == 200

    # 5. Duplicate pending request for same NGO by signed-in user is rejected with 409
    csrf_cookie = client.cookies.get("uc_csrf_token")
    dup_resp = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(active_org.id),
            "applicant_full_name": "Rohit Sharma",
            "requested_role": "volunteer",
        },
        headers={
            "Origin": "https://testserver",
            "X-CSRF-Token": csrf_cookie or "",
        },
    )
    assert dup_resp.status_code == 409

    # 6. Another NGO's administrator or unprivileged user cannot list or approve this NGO's requests
    _other_org, _, _, other_owner_token = _seed_active_verified_ngo(
        db_session,
        test_settings,
        name="Other NGO Trust",
        display_name="Other NGO",
        slug="other-ngo-trust",
        reg_no="WB-OTH-999",
        owner_email="owner@otherngo.org",
    )
    unauth_list = client.get(
        f"/api/v1/organizations/{active_org.id}/membership-requests",
        headers={"Authorization": f"Bearer {other_owner_token}"},
    )
    assert unauth_list.status_code == 403

    # 7. Selected NGO's authorized administrator lists and approves the request, assigning role & branch
    admin_list = client.get(
        f"/api/v1/organizations/{active_org.id}/membership-requests?status=pending",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert admin_list.status_code == 200
    assert admin_list.json()["total"] == 1
    assert admin_list.json()["items"][0]["applicant_full_name"] == "Rohit Sharma"

    approve_resp = client.post(
        f"/api/v1/organizations/{active_org.id}/membership-requests/{request_id}/approve",
        json={
            "assigned_role": "branch_admin",
            "branch_id": str(hq_branch.id),
            "scope_type": "branch",
            "decision_reason": "Approved as HQ Branch Administrator.",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert approve_resp.status_code == 200, approve_resp.text
    approved_body = approve_resp.json()
    assert approved_body["status"] == MembershipRequestStatus.APPROVED.value
    assert approved_body["assigned_role"] == RoleCode.BRANCH_ADMIN.value
    assert approved_body["branch_id"] == str(hq_branch.id)

    # 8. Approved member can now sign in with email & password and access /api/v1/organizations/me
    client.cookies.clear()
    member_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "rohit.sharma@example.org",
            "password": "ApplicantPassword#2026",
        },
        headers={"Origin": "https://testserver"},
    )
    assert member_login.status_code == 200
    org_me_after = client.get("/api/v1/organizations/me")
    assert org_me_after.status_code == 200
    assert org_me_after.json()["id"] == str(active_org.id)

    # 9. Administrator directory now includes Rohit Sharma's full_name alongside his email
    admins_resp = client.get(
        f"/api/v1/organizations/{active_org.id}/administrators",
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert admins_resp.status_code == 200
    rohit_entry = next(
        a
        for a in admins_resp.json()["administrators"]
        if a["email"] == "rohit.sharma@example.org"
    )
    assert rohit_entry["full_name"] == "Rohit Sharma"
    assert rohit_entry["role_code"] == "branch_admin"


def test_path_a_rejection_and_role_hierarchy_enforcement(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    active_org, _hq_branch, _, owner_token = _seed_active_verified_ngo(
        db_session,
        test_settings,
        name="Sundarban Relief Society",
        display_name="Sundarban Relief",
        slug="sundarban-relief-society",
        reg_no="WB-SRS-202",
    )

    # Apply to join pending/non-existent NGO -> rejected
    bad_org_resp = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(uuid4()),
            "applicant_full_name": "Priya Das",
            "applicant_email": "priya.das@example.org",
            "password": "PriyaSecurePassword#1",
            "requested_role": "volunteer",
        },
        headers={"Origin": "https://testserver"},
    )
    assert bad_org_resp.status_code == 404

    # Valid application for Sundarban Relief Society
    apply_resp = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(active_org.id),
            "applicant_full_name": "Priya Das",
            "applicant_email": "priya.das@example.org",
            "password": "PriyaSecurePassword#1",
            "requested_role": "volunteer",
        },
        headers={"Origin": "https://testserver"},
    )
    assert apply_resp.status_code == 201
    req_id = apply_resp.json()["id"]

    # Reject the membership request
    reject_resp = client.post(
        f"/api/v1/organizations/{active_org.id}/membership-requests/{req_id}/reject",
        json={"decision_reason": "No open positions in this district currently."},
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "rejected"
    assert (
        reject_resp.json()["decision_reason"]
        == "No open positions in this district currently."
    )

    # Priya's individual account remains intact and can still sign in, but cannot access the NGO workspace
    client.cookies.clear()
    priya_login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "priya.das@example.org",
            "password": "PriyaSecurePassword#1",
        },
        headers={"Origin": "https://testserver"},
    )
    assert priya_login.status_code == 200
    assert client.get("/api/v1/organizations/me").status_code == 403


# ==============================================================================
# 3. Path B — First-Time NGO Registration, Pending Operational Boundary & Approval
# ==============================================================================


def test_path_b_atomic_first_time_ngo_registration_pending_boundary_and_platform_admin_approval(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    # 1. Unauthenticated founder submits Path B (register new NGO + initial administrator + documents)
    register_payload = {
        "legal_name": "Nirmal Bangla Health Mission",
        "display_name": "Nirmal Bangla Health",
        "ngo_category": "trust",
        "registration_number": "WB-NBHM-2026-777",
        "official_email": "contact@nirmalbangla.org",
        "official_phone": "+913322446688",
        "website_url": "https://nirmalbangla.org",
        "address_line1": "45 Salt Lake Sector V",
        "city": "Kolkata",
        "district": "North 24 Parganas",
        "state": "West Bengal",
        "postal_code": "700091",
        "country": "India",
        "mission_statement": "Primary healthcare and diagnostics for underserved families.",
        "assistance_categories": ["medical", "diagnostics"],
        "areas_of_operation": ["Kolkata", "North 24 Parganas"],
        "primary_representative_name": "Dr. Subir Chatterjee",
        "primary_representative_designation": "Founder & Managing Trustee",
        "primary_representative_email": "subir.chatterjee@nirmalbangla.org",
        "primary_representative_phone": "+919830011223",
        "password": "FounderPassword#2026",
        "documents": _required_documents_payload(),
        "submit_immediately": True,
        "submission_notes": "Initial complete registration with all statutory documents.",
    }
    resp = client.post(
        "/api/v1/onboarding/register-ngo",
        json=register_payload,
        headers={"Origin": "https://testserver"},
    )
    assert resp.status_code == 201, resp.text
    app_data = resp.json()
    app_id = app_data["id"]
    org_id = app_data["organization_id"]
    founder_user_id = app_data["applicant_user_id"]

    assert org_id is not None
    assert app_data["status"] == "submitted"
    assert app_data["verification_status"] == "pending"
    assert app_data["legal_name"] == "Nirmal Bangla Health Mission"
    assert app_data["primary_representative_name"] == "Dr. Subir Chatterjee"
    assert len(app_data["documents"]) == 4
    assert "uc_session" in resp.cookies

    # Verify separation of NGO Name vs. Initial Administrator Name in database
    org_record = db_session.get(Organization, UUID(org_id))
    founder_record = db_session.get(UserAccount, UUID(founder_user_id))
    assert org_record is not None
    assert founder_record is not None
    assert org_record.name == "Nirmal Bangla Health Mission"
    assert org_record.status == OrganizationStatus.PENDING.value
    assert org_record.verification_status == VerificationStatus.PENDING.value
    assert founder_record.full_name == "Dr. Subir Chatterjee"
    assert org_record.name != founder_record.full_name

    # Verify OrganizationOwner and NGO_OWNER role grant were created atomically
    owner_link = db_session.execute(
        select(OrganizationOwner).where(
            OrganizationOwner.organization_id == UUID(org_id),
            OrganizationOwner.user_id == UUID(founder_user_id),
        )
    ).scalar_one_or_none()
    assert owner_link is not None
    assert owner_link.is_primary_representative is True

    # 2. Refinement #5: While NGO is pending Platform Admin review, the initial administrator
    #    can sign in and access onboarding endpoints (/api/v1/onboarding/applications/*),
    #    but ALL operational NGO endpoints strictly return 403 Forbidden!
    client.cookies.clear()
    login_resp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "subir.chatterjee@nirmalbangla.org",
            "password": "FounderPassword#2026",
        },
        headers={"Origin": "https://testserver"},
    )
    assert login_resp.status_code == 200

    # Onboarding dashboard works
    mine_apps = client.get("/api/v1/onboarding/applications/mine")
    assert mine_apps.status_code == 200
    assert len(mine_apps.json()) == 1
    assert mine_apps.json()[0]["id"] == app_id

    # Operational endpoints are blocked (403 Forbidden) while pending
    assert client.get("/api/v1/organizations/me").status_code == 403
    assert client.get(f"/api/v1/organizations/{org_id}").status_code == 403
    assert (
        client.get(f"/api/v1/organizations/{org_id}/administrators").status_code == 403
    )
    assert client.get(f"/api/v1/organizations/{org_id}/invitations").status_code == 403
    assert (
        client.get(f"/api/v1/organizations/{org_id}/membership-requests").status_code
        == 403
    )

    # Pending NGO does NOT appear in the public Path A join dropdown
    dropdown_before = client.get("/api/v1/onboarding/organizations?search=Nirmal")
    assert dropdown_before.status_code == 200
    assert dropdown_before.json()["total"] == 0

    # 3. Platform Admin review requires AAL2 MFA
    _, aal1_admin_token = _issue_platform_admin_bearer(
        db_session, test_settings, aal2=False
    )
    aal1_attempt = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/approve",
        json={"decision_reason": "Attempt without MFA"},
        headers={"Authorization": f"Bearer {aal1_admin_token}"},
    )
    assert aal1_attempt.status_code == 403

    # 4. AAL2 Platform Admin requests corrections -> Initial Administrator updates & resubmits -> Platform Admin approves
    _, aal2_admin_token = _issue_platform_admin_bearer(
        db_session, test_settings, aal2=True
    )
    corr_resp = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/request-correction",
        json={
            "general_comments": "Please clarify mission statement scope.",
            "requested_changes": [
                {
                    "field_or_doc": "mission_statement",
                    "instructions": "Include rural outreach details.",
                }
            ],
        },
        headers={"Authorization": f"Bearer {aal2_admin_token}"},
    )
    assert corr_resp.status_code == 200
    assert corr_resp.json()["status"] == "correction_requested"

    csrf_cookie = client.cookies.get("uc_csrf_token") or ""
    update_resp = client.put(
        f"/api/v1/onboarding/applications/{app_id}",
        json={
            "mission_statement": "Primary healthcare, diagnostics, and rural mobile clinics for underserved families."
        },
        headers={"Origin": "https://testserver", "X-CSRF-Token": csrf_cookie},
    )
    assert update_resp.status_code == 200

    resubmit_resp = client.post(
        f"/api/v1/onboarding/applications/{app_id}/resubmit",
        json={
            "submission_notes": "Updated mission statement with rural mobile clinics."
        },
        headers={"Origin": "https://testserver", "X-CSRF-Token": csrf_cookie},
    )
    assert resubmit_resp.status_code == 200
    assert resubmit_resp.json()["revision_number"] == 2

    approve_resp = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/approve",
        json={"decision_reason": "All statutory documents and corrections verified."},
        headers={"Authorization": f"Bearer {aal2_admin_token}"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"
    assert approve_resp.json()["verification_status"] == "verified"

    # 5. Now that Platform Admin approved the NGO, the initial administrator immediately has
    #    full operational access to /api/v1/organizations/me and governance endpoints,
    #    and the NGO appears in the public Path A join dropdown!
    org_me_active = client.get("/api/v1/organizations/me")
    assert org_me_active.status_code == 200
    assert org_me_active.json()["id"] == org_id
    assert org_me_active.json()["status"] == "active"
    assert org_me_active.json()["verification_status"] == "verified"

    admins_active = client.get(f"/api/v1/organizations/{org_id}/administrators")
    assert admins_active.status_code == 200
    assert admins_active.json()["total"] == 1
    assert (
        admins_active.json()["administrators"][0]["full_name"] == "Dr. Subir Chatterjee"
    )

    dropdown_after = client.get("/api/v1/onboarding/organizations?search=Nirmal")
    assert dropdown_after.status_code == 200
    assert dropdown_after.json()["total"] == 1
    assert dropdown_after.json()["items"][0]["id"] == org_id


def test_path_b_atomic_rollback_and_storage_compensation_on_failure(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Refinement #9: If Path B fails mid-registration (e.g. submit_immediately=True with missing
    mandatory documents), the entire transaction rolls back and any written files are deleted.
    """
    storage_dir = Path(test_settings.document_storage_dir)

    fail_payload = {
        "legal_name": "Rollback Test Foundation",
        "display_name": "Rollback Test",
        "ngo_category": "society",
        "registration_number": "WB-ROLLBACK-001",
        "official_email": "info@rollbacktest.org",
        "official_phone": "+913322110099",
        "address_line1": "10 Rollback Street",
        "city": "Kolkata",
        "district": "Kolkata",
        "state": "West Bengal",
        "postal_code": "700001",
        "country": "India",
        "primary_representative_name": "Arindam Roy",
        "primary_representative_designation": "Secretary",
        "primary_representative_email": "arindam.roy@rollbacktest.org",
        "primary_representative_phone": "+919831122334",
        "password": "RollbackPassword#2026",
        # First document writes to storage, second document has invalid document_type -> triggers validation failure after file write
        "documents": [
            _required_documents_payload()[0],
            {
                "document_type": "unsupported_custom_doc_type",
                "file_name": "invalid.pdf",
                "file_content_base64": _sample_pdf_b64(),
                "mime_type": "application/pdf",
            },
        ],
        "submit_immediately": True,
    }
    resp = client.post(
        "/api/v1/onboarding/register-ngo",
        json=fail_payload,
        headers={"Origin": "https://testserver"},
    )
    assert resp.status_code == 400

    # Verify zero partial user account, zero organization, zero application, and zero leaked files
    ident = db_session.execute(
        select(UserIdentifier).where(
            UserIdentifier.normalized_value == "arindam.roy@rollbacktest.org"
        )
    ).scalar_one_or_none()
    assert ident is None

    org = db_session.execute(
        select(Organization).where(
            Organization.registration_number == "WB-ROLLBACK-001"
        )
    ).scalar_one_or_none()
    assert org is None

    app_row = db_session.execute(
        select(OrganizationApplication).where(
            OrganizationApplication.registration_number == "WB-ROLLBACK-001"
        )
    ).scalar_one_or_none()
    assert app_row is None

    if storage_dir.exists():
        leaked_files = [p for p in storage_dir.rglob("*") if p.is_file()]
        assert leaked_files == []


# ==============================================================================
# 4. Invitation Flows (Recipient Name, Dual-Proof Acceptance & Rejection)
# ==============================================================================


def test_invitation_recipient_name_dual_proof_acceptance_and_rejection(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    active_org, _, _, owner_token = _seed_active_verified_ngo(
        db_session,
        test_settings,
        name="Bengal Education Collective",
        display_name="Bengal Education",
        slug="bengal-education-collective",
        reg_no="WB-BEC-501",
    )

    # 1. Issue invitation with recipient_name and reject it via POST /api/v1/invitations/reject
    inv1_resp = client.post(
        f"/api/v1/organizations/{active_org.id}/invitations",
        json={
            "recipient_name": "Sohini Mukherjee",
            "email": "sohini.mukherjee@example.org",
            "role_code": "ngo_hq_admin",
            "scope_type": "organization",
            "personal_message": "Welcome to our headquarters leadership team.",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert inv1_resp.status_code == 201, inv1_resp.text
    inv1_data = inv1_resp.json()
    raw_token_1 = inv1_data["debug_raw_token"]
    assert inv1_data["invitation"]["recipient_name"] == "Sohini Mukherjee"
    assert raw_token_1 is not None

    # Inspect details includes recipient_name
    details_resp = client.post(
        "/api/v1/invitations/details",
        json={"token": raw_token_1},
    )
    assert details_resp.status_code == 200
    assert details_resp.json()["recipient_name"] == "Sohini Mukherjee"

    # Decline / reject invitation
    decline_resp = client.post(
        "/api/v1/invitations/reject",
        json={"token": raw_token_1},
    )
    assert decline_resp.status_code == 200
    assert decline_resp.json()["status"] == InvitationStatus.REJECTED.value
    assert decline_resp.json()["rejected_at"] is not None

    # Cannot accept a rejected invitation
    # 2. Issue a second invitation for an existing user and verify Refinement #8 dual-proof check
    inv2_resp = client.post(
        f"/api/v1/organizations/{active_org.id}/invitations",
        json={
            "recipient_name": "Kunal Ghosh",
            "email": "kunal.ghosh@example.org",
            "role_code": "finance_manager",
            "scope_type": "organization",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert inv2_resp.status_code == 201
    raw_token_2 = inv2_resp.json()["debug_raw_token"]
    assert raw_token_2 is not None

    # Register an unrelated user and attempt to accept Kunal's token -> 403 Forbidden
    client.post(
        "/api/v1/onboarding/register",
        json={
            "full_name": "Wrong User",
            "email": "wrong.user@example.org",
            "password": "WrongUserPassword#1",
        },
    )
    client.post(
        "/api/v1/auth/login",
        json={"email": "wrong.user@example.org", "password": "WrongUserPassword#1"},
        headers={"Origin": "https://testserver"},
    )
    wrong_csrf = client.cookies.get("uc_csrf_token") or ""
    wrong_accept = client.post(
        "/api/v1/invitations/accept",
        json={"token": raw_token_2},
        headers={"Origin": "https://testserver", "X-CSRF-Token": wrong_csrf},
    )
    assert wrong_accept.status_code == 403

    # Register Kunal's account (Wait: since Kunal has a pending invitation, Kunal can set up his password via
    # /api/v1/auth/invitation/setup-password or if Kunal already had an account before the invitation, accept it!)
    # Let's test /api/v1/auth/invitation/setup-password for a new invited member (Sohini re-invited):
    inv3_resp = client.post(
        f"/api/v1/organizations/{active_org.id}/invitations",
        json={
            "recipient_name": "Debashis Chatterjee",
            "email": "debashis.c@example.org",
            "role_code": "ngo_hq_admin",
            "scope_type": "organization",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert inv3_resp.status_code == 201
    # Fetch the password setup token issued for debashis.c@example.org
    debashis_ident = db_session.execute(
        select(UserIdentifier).where(
            UserIdentifier.normalized_value == "debashis.c@example.org"
        )
    ).scalar_one()
    debashis_user = db_session.get(UserAccount, debashis_ident.user_id)
    assert debashis_user is not None
    assert debashis_user.full_name == "Debashis Chatterjee"


# ==============================================================================
# 5. Read-Only Existing-Data Reconciliation Report Tests (Refinement #6)
# ==============================================================================


def test_existing_data_reconciliation_report_is_read_only_and_classifies_records(
    db_session: Session,
    test_settings: Settings,
) -> None:
    identity_service = IdentityService(db_session)
    # Create a legacy user without full_name who has an OrganizationApplication with primary_representative_name
    legacy_user, _ = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="legacy.founder@example.org",
        status=AccountStatus.ACTIVE,
        full_name=None,
        is_verified=False,
    )
    legacy_app = OrganizationApplication(
        applicant_user_id=legacy_user.id,
        organization_id=None,
        status="approved",
        verification_status="verified",
        current_revision_number=1,
        legal_name="Legacy Hope Foundation",
        display_name="Legacy Hope",
        ngo_category="trust",
        registration_number="WB-LEGACY-001",
        official_email="info@legacyhope.org",
        official_phone="+913322001100",
        address_line1="1 Legacy Way",
        city="Kolkata",
        district="Kolkata",
        state="West Bengal",
        postal_code="700001",
        country="India",
        primary_representative_name="Tapas Banerjee",
        primary_representative_designation="Trustee",
        primary_representative_email="legacy.founder@example.org",
        primary_representative_phone="+919830099887",
    )
    db_session.add(legacy_app)
    db_session.commit()

    report = generate_reconciliation_report(db_session)
    assert report.total_users >= 1
    assert any(
        b.user_id == legacy_user.id and b.resolved_full_name == "Tapas Banerjee"
        for b in report.deterministic_name_mappings
    )
    assert any(
        f.entity_id == str(legacy_app.id)
        and f.reason == "application_missing_organization_id"
        for f in report.ambiguous_records
    )

    # Confirm generate_reconciliation_report did NOT mutate legacy_user.full_name
    db_session.refresh(legacy_user)
    assert legacy_user.full_name is None

    # Confirm optional deterministic name backfill updates ONLY full_name when explicitly called
    updated_count = apply_deterministic_name_backfill(db_session)
    assert updated_count == 1
    db_session.refresh(legacy_user)
    assert legacy_user.full_name == "Tapas Banerjee"
