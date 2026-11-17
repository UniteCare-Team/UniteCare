"""Comprehensive Cross-Module E2E Integration Journey for UniteCare Work Package 6.

Validates the full technical lifecycle integrating all four Work Package 6 streams:
- WP5: IdentityService, UserAccount, Argon2id credentials, session tokens, and invitation validator protocol.
- WP6-A (Krishnendu): Organization Core, status transitions, headquarters, and branch management.
- WP6-B (Subhrangsu): Applicant account provisioning, email verification challenges, NGO application lifecycle,
  immutable revisions, document storage, review decisions (request correction, resubmit, approval).
- WP6-C (Akash): Organization ownership, multi-owner governance, administrator invitations, token issuance,
  WP6InvitationValidator redemption, and RBAC authorization scoping.
"""

import base64
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.dependencies import (
    get_gov_notification_dispatcher,
    get_org_validator,
)
from app.governance.enums import InvitationStatus, OwnerStatus
from app.governance.events import ConsoleNotificationDispatcher
from app.governance.models import OrganizationOwner
from app.governance.org_adapter import DefaultOrganizationValidator
from app.governance.repository import GovernanceRepository
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.main import create_app
from app.onboarding.dependencies import get_file_storage
from app.onboarding.enums import VerificationStatus
from app.onboarding.storage import LocalDiskFileStorage
from app.organizations.enums import OrganizationStatus
from app.organizations.models import Organization
from app.sessions.contracts import CurrentSessionContext
from app.sessions.dependencies import get_current_principal, get_current_session
from app.sessions.enums import ClientType


@pytest.fixture
def sqlite_engine() -> Generator[Engine]:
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


def _build_integrated_setup(sqlite_engine: Engine, tmp_path: Path):
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    setup_session = factory()

    settings = Settings(
        is_development=True,
        csrf_secret_key="wp6-integrated-e2e-csrf-secret-key-min-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)

    # Wire storage and notification mocks
    storage = LocalDiskFileStorage(
        base_directory=tmp_path / "documents", settings=settings
    )
    app.dependency_overrides[get_file_storage] = lambda: storage

    org_validator = DefaultOrganizationValidator(allow_all_in_dev=True)
    notification_dispatcher = ConsoleNotificationDispatcher()

    app.dependency_overrides[get_org_validator] = lambda: org_validator
    app.dependency_overrides[get_gov_notification_dispatcher] = lambda: (
        notification_dispatcher
    )

    def _get_test_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = _get_test_db

    # Dynamic principal for session dependency
    current_principal_holder: dict[str, AuthenticatedPrincipal | None] = {
        "principal": None
    }

    def _mock_get_current_session():
        p = current_principal_holder["principal"]
        if p is None:
            from fastapi import HTTPException

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        return CurrentSessionContext(
            principal=p,
            session_id=uuid4(),
            client_type=ClientType.WEB,
        )

    def _mock_get_current_principal():
        p = current_principal_holder["principal"]
        if p is None:
            from fastapi import HTTPException

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        return p

    app.dependency_overrides[get_current_session] = _mock_get_current_session
    app.dependency_overrides[get_current_principal] = _mock_get_current_principal

    # Create Platform Admin user account
    id_svc = IdentityService(setup_session)
    admin_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="platform.admin@unitecare.gov.in",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=admin_user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )
    setup_session.commit()

    admin_principal = AuthenticatedPrincipal(
        user_id=admin_user.id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier_id=admin_user.identifiers[0].id,
        verified_identifier_type=IdentifierType.EMAIL,
        grants=id_svc.list_role_grants(admin_user.id),
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
        authenticated_at=datetime.now(UTC),
    )

    client = TestClient(
        app,
        base_url="https://testserver",
        headers={"Authorization": "Bearer test-integrated-e2e-token"},
    )

    yield {
        "client": client,
        "session": setup_session,
        "principal_holder": current_principal_holder,
        "admin_principal": admin_principal,
        "admin_user_id": admin_user.id,
        "notifications": notification_dispatcher,
        "db_factory": factory,
    }
    setup_session.close()


@pytest.fixture
def integrated_setup(sqlite_engine: Engine, tmp_path: Path):
    yield from _build_integrated_setup(sqlite_engine, tmp_path)


def _build_principal_from_user(
    db: Session, user_id: UUID, active_org_id: UUID | None = None
) -> AuthenticatedPrincipal:
    id_svc = IdentityService(db)
    user = id_svc.get_user(user_id)
    assert user is not None
    grants = id_svc.list_role_grants(user_id)

    active_scope = None
    if active_org_id:
        active_scope = ScopeContext(
            scope_type=ScopeType.ORGANIZATION, scope_id=active_org_id
        )

    return AuthenticatedPrincipal(
        user_id=user.id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=user.identifiers[0].id if user.identifiers else uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=grants,
        active_scope=active_scope,
        authenticated_at=datetime.now(UTC),
    )


def test_wp6_full_cross_module_e2e_journey(integrated_setup):
    """Executes the master cross-package E2E lifecycle journey from self-registration to branch administration.

    Lifecycle Steps:
    1. Applicant self-registers via WP6-B & WP5.
    2. Applicant completes email verification challenge.
    3. Applicant creates draft NGO application, triggering WP6-A Organization draft creation.
    4. Applicant uploads compliance document (PDF byte validation).
    5. Applicant submits application.
    6. Platform Admin reviews queue and requests corrections.
    7. Applicant resubmits with addressed corrections.
    8. Platform Admin approves application.
    9. System activates Organization Core, grants NGO_OWNER role, and records OrganizationOwner.
    10. NGO Owner retrieves active organization profile.
    11. NGO Owner creates an operational branch via WP6-A.
    12. NGO Owner issues an administrator invitation for the new branch via WP6-C.
    13. Invitee inspects invitation details publicly via POST /invitations/details.
    14. Invitee redeems invitation and establishes password via WP5-B /auth/invitation/setup-password.
    15. Replay attempt on redeemed invitation is rejected.
    16. Invitee assumes BRANCH_ADMIN role and RBAC limits cross-organization access.
    """
    client: TestClient = integrated_setup["client"]
    principal_holder = integrated_setup["principal_holder"]
    admin_principal: AuthenticatedPrincipal = integrated_setup["admin_principal"]
    notifications: ConsoleNotificationDispatcher = integrated_setup["notifications"]
    db: Session = integrated_setup["session"]

    applicant_email = "ananya.roy@carebengal.org"
    applicant_password = "ApplicantSecurePass2026!"

    # =========================================================================
    # PHASE A: Self-Service Applicant Registration & Email Verification (WP6-B + WP5)
    # =========================================================================
    principal_holder["principal"] = None

    # Step 1: Initiate applicant registration
    reg_payload = {
        "email": applicant_email,
        "password": applicant_password,
        "full_name": "Dr. Ananya Roy",
        "phone": "+919830012345",
    }
    reg_resp = client.post("/api/v1/onboarding/register", json=reg_payload)
    assert reg_resp.status_code == status.HTTP_201_CREATED
    reg_data = reg_resp.json()
    assert reg_data["success"] is True
    raw_verification_token = reg_data.get("debug_raw_token")
    assert raw_verification_token is not None, (
        "Debug raw token must be returned in dev/test mode"
    )

    # Step 2: Verify email and provision canonical WP5 UserAccount
    verify_resp = client.post(
        "/api/v1/onboarding/verify-email",
        json={"token": raw_verification_token},
    )
    assert verify_resp.status_code == status.HTTP_200_OK
    verify_data = verify_resp.json()
    assert verify_data["success"] is True
    applicant_user_id = UUID(verify_data["user_id"])

    # Confirm canonical WP5 identity state
    id_svc = IdentityService(db)
    applicant_user = id_svc.get_user(applicant_user_id)
    assert applicant_user is not None
    assert applicant_user.status == AccountStatus.ACTIVE
    assert any(
        ident.normalized_value == applicant_email and ident.is_verified
        for ident in applicant_user.identifiers
    )

    # =========================================================================
    # PHASE B: Draft Application Creation, Document Upload & Submission (WP6-B)
    # =========================================================================
    applicant_principal = _build_principal_from_user(db, applicant_user_id)
    principal_holder["principal"] = applicant_principal

    # Step 3: Create draft NGO application
    app_payload = {
        "legal_name": "Bengal Healthcare & Relief Mission",
        "display_name": "Care Bengal",
        "ngo_category": "society",
        "registration_number": "WB/ACT/2026/00142",
        "official_email": "contact@carebengal.org",
        "official_phone": "+913322119900",
        "address_line1": "100 Park Circus Road",
        "city": "Kolkata",
        "district": "Kolkata",
        "state": "West Bengal",
        "postal_code": "700017",
        "country": "India",
        "mission_statement": "Providing emergency healthcare and disaster relief.",
        "assistance_categories": ["health", "disaster_relief"],
        "areas_of_operation": ["Kolkata", "South 24 Parganas"],
        "primary_representative_name": "Dr. Ananya Roy",
        "primary_representative_designation": "Executive Director",
        "primary_representative_email": applicant_email,
        "primary_representative_phone": "+919830012345",
    }
    create_resp = client.post("/api/v1/onboarding/applications", json=app_payload)
    assert create_resp.status_code == status.HTTP_201_CREATED
    create_data = create_resp.json()
    application_id = UUID(create_data["id"])
    organization_id = UUID(create_data["organization_id"])
    assert create_data["status"] == "draft"

    # Confirm draft organization created in WP6-A core table
    org_record = (
        db.query(Organization).filter(Organization.id == organization_id).first()
    )
    assert org_record is not None
    assert org_record.status == OrganizationStatus.PENDING.value

    # Step 4: Upload valid PDF compliance document
    pdf_bytes = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Count 0>>endobj\nxref\n0 3\ntrailer<</Size 3/Root 1 0 R>>\nstartxref\n99\n%%EOF"
    doc_payload = {
        "document_type": "registration_certificate",
        "file_name": "WB_Registration_Certificate_2026.pdf",
        "file_content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        "mime_type": "application/pdf",
    }
    doc_resp = client.post(
        f"/api/v1/onboarding/applications/{application_id}/documents",
        json=doc_payload,
    )
    assert doc_resp.status_code == status.HTTP_201_CREATED
    doc_data = doc_resp.json()
    assert doc_data["document_type"] == "registration_certificate"
    assert doc_data["file_size_bytes"] > 0

    # Step 5: Submit application for Platform Admin verification
    submit_resp = client.post(
        f"/api/v1/onboarding/applications/{application_id}/submit",
        json={"submission_notes": "Submitted with statutory registration certificate."},
    )
    assert submit_resp.status_code == status.HTTP_200_OK
    submit_data = submit_resp.json()
    assert submit_data["revision_number"] == 1
    assert submit_data["submitted_by_user_id"] == str(applicant_user_id)

    # =========================================================================
    # PHASE C: Platform Admin Review, Correction Request & Approval (WP6-B)
    # =========================================================================
    # Step 6: Platform Admin accesses queue and inspects application bundle
    principal_holder["principal"] = admin_principal

    queue_resp = client.get("/api/v1/onboarding/admin/applications?status=submitted")
    assert queue_resp.status_code == status.HTTP_200_OK
    queue_data = queue_resp.json()
    assert any(item["id"] == str(application_id) for item in queue_data["items"])

    detail_resp = client.get(f"/api/v1/onboarding/admin/applications/{application_id}")
    assert detail_resp.status_code == status.HTTP_200_OK
    detail_data = detail_resp.json()
    assert len(detail_data["documents"]) >= 1

    # Step 7: Platform Admin requests correction
    corr_payload = {
        "general_comments": "Please provide an updated bylaws document and contact phone clarification.",
        "requested_changes": [
            {
                "field_or_doc": "bylaws",
                "instructions": "Upload signed copy of approved bylaws.",
            }
        ],
    }
    corr_resp = client.post(
        f"/api/v1/onboarding/admin/applications/{application_id}/request-correction",
        json=corr_payload,
    )
    assert corr_resp.status_code == status.HTTP_200_OK
    corr_data = corr_resp.json()
    assert corr_data["status"] == "correction_requested"

    # Step 8: Applicant resubmits with addressed response
    principal_holder["principal"] = applicant_principal
    resubmit_resp = client.post(
        f"/api/v1/onboarding/applications/{application_id}/resubmit",
        json={"submission_notes": "Bylaws uploaded and verified by executive council."},
    )
    assert resubmit_resp.status_code == status.HTTP_200_OK
    resubmit_data = resubmit_resp.json()
    assert resubmit_data["revision_number"] == 2

    # Step 9: Platform Admin approves the application
    principal_holder["principal"] = admin_principal
    approve_payload = {
        "decision_reason": "Statutory certificates and bylaws verified against West Bengal societies registry.",
        "review_checklist": {"registration_valid": True, "bylaws_valid": True},
    }
    approve_resp = client.post(
        f"/api/v1/onboarding/admin/applications/{application_id}/approve",
        json=approve_payload,
    )
    assert approve_resp.status_code == status.HTTP_200_OK
    approve_data = approve_resp.json()
    assert approve_data["status"] == "approved"
    assert approve_data["verification_status"] == "verified"

    # Verify database state after approval:
    # 1. Organization Core is active, verified, and synced with application profile
    db.expire_all()
    org_record = (
        db.query(Organization).filter(Organization.id == organization_id).first()
    )
    assert org_record.status == OrganizationStatus.ACTIVE.value
    assert org_record.verification_status == VerificationStatus.VERIFIED.value
    assert org_record.registration_number == "WB/ACT/2026/00142"
    assert org_record.contact_email == "contact@carebengal.org"
    assert org_record.city == "Kolkata"
    assert org_record.state_province == "West Bengal"

    # 1b. Canonical Headquarters branch was provisioned on Organization Core
    from app.organizations.models import OrganizationBranch

    hq_branch = (
        db.query(OrganizationBranch)
        .filter(
            OrganizationBranch.organization_id == organization_id,
            OrganizationBranch.is_headquarters.is_(True),
        )
        .first()
    )
    assert hq_branch is not None
    assert hq_branch.branch_code == "HQ"
    assert hq_branch.operational_status == "active"
    assert hq_branch.address_line1 == "100 Park Circus Road"

    # 2. Applicant was granted technical role grant NGO_OWNER
    applicant_grants = id_svc.list_role_grants(applicant_user_id)
    assert any(
        g.role_code == RoleCode.NGO_OWNER
        and g.scope.scope_type == ScopeType.ORGANIZATION
        and g.scope.scope_id == organization_id
        for g in applicant_grants
    )

    # 3. OrganizationOwner record was created in governance
    owner_record = (
        db.query(OrganizationOwner)
        .filter(
            OrganizationOwner.organization_id == organization_id,
            OrganizationOwner.user_id == applicant_user_id,
        )
        .first()
    )
    assert owner_record is not None
    assert owner_record.status == OwnerStatus.ACTIVE.value
    assert owner_record.is_primary_representative is True

    # =========================================================================
    # PHASE D: Organization Management & Operational Branch Creation (WP6-A)
    # =========================================================================
    # Step 10: Switch to newly authorized NGO Owner
    owner_principal = _build_principal_from_user(
        db, applicant_user_id, active_org_id=organization_id
    )
    principal_holder["principal"] = owner_principal

    org_get_resp = client.get(f"/api/v1/organizations/{organization_id}")
    assert org_get_resp.status_code == status.HTTP_200_OK
    org_get_data = org_get_resp.json()
    assert org_get_data["name"] == "Bengal Healthcare & Relief Mission"
    assert org_get_data["status"] == "active"

    # Step 11: Create an operational branch
    branch_payload = {
        "name": "North Kolkata Health Clinic",
        "branch_code": "BR-NK-01",
        "is_headquarters": False,
        "contact_email": "northkolkata@carebengal.org",
        "contact_phone": "+913325550101",
        "address_line1": "45 Shyambazar Street",
        "city": "Kolkata",
        "state_province": "West Bengal",
        "postal_code": "700004",
        "country_code": "IN",
        "operational_status": "active",
    }
    branch_create_resp = client.post(
        f"/api/v1/organizations/{organization_id}/branches",
        json=branch_payload,
    )
    assert branch_create_resp.status_code == status.HTTP_201_CREATED
    branch_data = branch_create_resp.json()
    branch_id = UUID(branch_data["id"])
    assert branch_data["name"] == "North Kolkata Health Clinic"
    assert branch_data["branch_code"] == "BR-NK-01"

    # =========================================================================
    # PHASE E: Governance Policy & Administrator Invitation (WP6-C)
    # =========================================================================
    # Step 12: List administrators (owner is present)
    admin_list_resp = client.get(
        f"/api/v1/organizations/{organization_id}/administrators"
    )
    assert admin_list_resp.status_code == status.HTTP_200_OK
    assert admin_list_resp.json()["total"] >= 1

    # Step 13: Issue an administrator invitation for branch_admin role
    invitee_email = "clinic.manager@carebengal.org"
    invite_payload = {
        "email": invitee_email,
        "role_code": "branch_admin",
        "scope_type": "branch",
        "branch_id": str(branch_id),
        "personal_message": "Welcome to Care Bengal. Please manage our North Kolkata clinic.",
        "expiration_hours": 48,
    }
    invite_resp = client.post(
        f"/api/v1/organizations/{organization_id}/invitations",
        json=invite_payload,
    )
    assert invite_resp.status_code == status.HTTP_201_CREATED
    invite_data = invite_resp.json()
    assert invite_data["delivery_success"] is True
    invitation_id = UUID(invite_data["invitation"]["id"])

    # Retrieve raw token from test notification dispatcher
    raw_invite_token = notifications.get_latest_token_for(invitee_email)
    assert raw_invite_token is not None, (
        "Raw invitation token must be captured by dispatcher"
    )

    # Step 14: Inspect invitation details publicly (POST body token transport)
    principal_holder["principal"] = None  # Public unauthenticated caller

    details_resp = client.post(
        "/api/v1/invitations/details", json={"token": raw_invite_token}
    )
    assert details_resp.status_code == status.HTTP_200_OK
    details = details_resp.json()
    assert details["is_valid"] is True
    assert details["recipient_email"] == invitee_email
    assert details["intended_role"] == "branch_admin"
    assert details["has_existing_account"] is False

    # Step 14b: Wrong-email / different-user claim attempt is rejected
    wrong_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="wrong.person@other.org",
        is_verified=True,
    )
    db.commit()
    principal_holder["principal"] = _build_principal_from_user(db, wrong_user.id)
    wrong_accept_resp = client.post(
        "/api/v1/invitations/accept", json={"token": raw_invite_token}
    )
    assert wrong_accept_resp.status_code == status.HTTP_403_FORBIDDEN
    principal_holder["principal"] = None

    # =========================================================================
    # PHASE F: WP5-B Credential Setup & Invitation Redemption (WP5 + WP6-C)
    # =========================================================================
    # Step 15: Establish credentials using WP5 /api/v1/auth/invitation/setup-password
    setup_payload = {
        "token": raw_invite_token,
        "password": "ClinicManagerSecurePass2026!",
    }
    setup_resp = client.post(
        "/api/v1/auth/invitation/setup-password", json=setup_payload
    )
    assert setup_resp.status_code == status.HTTP_200_OK
    setup_data = setup_resp.json()
    assert setup_data["success"] is True
    new_admin_user_id = UUID(setup_data["user_id"])

    # Confirm user provisioned and role granted scoped to branch
    db.expire_all()
    new_admin_user = id_svc.get_user(new_admin_user_id)
    assert new_admin_user is not None
    assert new_admin_user.status == AccountStatus.ACTIVE
    new_admin_grants = id_svc.list_role_grants(new_admin_user_id)
    assert any(
        g.role_code == RoleCode.BRANCH_ADMIN
        and g.scope.scope_type == ScopeType.BRANCH
        and g.scope.scope_id == branch_id
        for g in new_admin_grants
    )

    # Confirm invitation status is marked ACCEPTED
    gov_repo = GovernanceRepository(db)
    persisted_inv = gov_repo.get_invitation_by_id(invitation_id)
    assert persisted_inv.status == InvitationStatus.ACCEPTED.value

    # Step 16: Replay attack prevention: Attempting to redeem already used token
    replay_resp = client.post(
        "/api/v1/auth/invitation/setup-password", json=setup_payload
    )
    assert replay_resp.status_code == status.HTTP_400_BAD_REQUEST

    # Step 16b: Multi-owner governance and ownership transfer workflow (WP6-C)
    co_owner_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="co.owner@carebengal.org",
        is_verified=True,
    )
    successor_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="successor.owner@carebengal.org",
        is_verified=True,
    )
    db.commit()

    principal_holder["principal"] = owner_principal
    appoint_co_owner_resp = client.post(
        f"/api/v1/organizations/{organization_id}/owners",
        json={
            "user_id": str(co_owner_user.id),
            "is_primary_representative": False,
        },
    )
    assert appoint_co_owner_resp.status_code == status.HTTP_201_CREATED

    # Initiate ownership transfer from co-owner to successor
    co_owner_principal = _build_principal_from_user(
        db, co_owner_user.id, active_org_id=organization_id
    )
    principal_holder["principal"] = co_owner_principal
    transfer_init_resp = client.post(
        f"/api/v1/organizations/{organization_id}/governance/transfers",
        json={
            "proposed_owner_id": str(successor_user.id),
            "reason": "Succession planning for board transition.",
        },
    )
    assert transfer_init_resp.status_code == status.HTTP_201_CREATED
    transfer_id = transfer_init_resp.json()["id"]

    # Primary owner approves transfer at organization level, Platform Admin approves at platform level
    principal_holder["principal"] = owner_principal
    org_transfer_approve = client.post(
        f"/api/v1/organizations/{organization_id}/governance/transfers/{transfer_id}/review",
        json={"decision": "approved", "comments": "Primary owner confirms transfer."},
    )
    assert org_transfer_approve.status_code == status.HTTP_200_OK

    principal_holder["principal"] = admin_principal
    plat_transfer_approve = client.post(
        f"/api/v1/organizations/{organization_id}/governance/transfers/{transfer_id}/review",
        json={
            "decision": "approved",
            "comments": "Platform Admin approves succession transfer.",
        },
    )
    assert plat_transfer_approve.status_code == status.HTTP_200_OK
    assert plat_transfer_approve.json()["status"] == "completed"

    principal_holder["principal"] = owner_principal
    gov_hist_resp = client.get(
        f"/api/v1/organizations/{organization_id}/governance/history"
    )
    assert gov_hist_resp.status_code == status.HTTP_200_OK
    assert len(gov_hist_resp.json()) >= 2

    # =========================================================================
    # PHASE G: Cross-Organization Isolation & RBAC Verification
    # =========================================================================
    # Step 17: Authenticate as the new Branch Admin
    branch_admin_principal = _build_principal_from_user(db, new_admin_user_id)
    principal_holder["principal"] = branch_admin_principal

    # Branch admin can read branches
    branches_resp = client.get("/api/v1/branches")
    assert branches_resp.status_code == status.HTTP_200_OK

    # Branch admin cannot create a branch (requires NGO_OWNER or NGO_HQ_ADMIN)
    unauth_branch_resp = client.post(
        f"/api/v1/organizations/{organization_id}/branches",
        json={
            "name": "Unauthorized Second Branch",
            "branch_code": "BR-UNAUTH",
            "is_headquarters": False,
            "operational_status": "active",
        },
    )
    assert unauth_branch_resp.status_code == status.HTTP_403_FORBIDDEN

    # Branch admin cannot issue invitations
    unauth_invite_resp = client.post(
        f"/api/v1/organizations/{organization_id}/invitations",
        json={
            "email": "intruder@carebengal.org",
            "role_code": "ngo_owner",
            "scope_type": "organization",
        },
    )
    assert unauth_invite_resp.status_code == status.HTTP_403_FORBIDDEN

    # =========================================================================
    # PHASE H: WP6-D Organization & Branch Lifecycle Management
    # =========================================================================
    from datetime import timedelta

    from app.lifecycle.domain.closure import (
        ClosureCheckResult,
        ClosureReadinessEvaluator,
    )
    from app.lifecycle.enums import ClosureCheckType, ClosureReadinessStatus
    from app.lifecycle.outbox import LifecycleOutboxService
    from app.lifecycle.service import LifecycleService
    from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

    # Step 18: Initialize organization and branch in lifecycle repository
    lifecycle_repo = SqlAlchemyLifecycleRepository(db)
    lifecycle_svc = LifecycleService(repository=lifecycle_repo)
    t_base = datetime.now(UTC) - timedelta(days=10)
    lifecycle_svc.ensure_organization_initialized(organization_id, created_at=t_base)
    lifecycle_svc.ensure_branch_initialized(
        branch_id, organization_id, created_at=t_base
    )
    db.commit()

    # Authenticate as NGO Owner and inspect both independent lifecycle clocks
    principal_holder["principal"] = owner_principal
    org_lc_resp = client.get(f"/api/v1/lifecycle/organizations/{organization_id}")
    assert org_lc_resp.status_code == status.HTTP_200_OK
    assert org_lc_resp.json()["current_state"] == "active"

    branch_lc_resp = client.get(f"/api/v1/lifecycle/branches/{branch_id}")
    assert branch_lc_resp.status_code == status.HTTP_200_OK
    assert branch_lc_resp.json()["current_state"] == "active"

    # Step 19: Record qualifying operational activity on branch and non-qualifying login on org
    qualifying_event_time = datetime.now(UTC)
    act_qual_resp = client.post(
        "/api/v1/lifecycle/activity",
        json={
            "event_id": "evt-qualifying-branch-001",
            "organization_id": str(organization_id),
            "branch_id": str(branch_id),
            "activity_type": "need_verification",
            "occurred_at": qualifying_event_time.isoformat(),
            "source": "ngo_portal",
            "metadata": {"need_id": "need-101"},
        },
    )
    assert act_qual_resp.status_code == status.HTTP_202_ACCEPTED
    assert act_qual_resp.json()["clock_updated"] == "true"

    # Duplicate event prevention: re-sending same event_id returns 409 or clock_updated=false
    act_dup_resp = client.post(
        "/api/v1/lifecycle/activity",
        json={
            "event_id": "evt-qualifying-branch-001",
            "organization_id": str(organization_id),
            "branch_id": str(branch_id),
            "activity_type": "need_verification",
            "occurred_at": qualifying_event_time.isoformat(),
            "source": "ngo_portal",
        },
    )
    assert act_dup_resp.status_code == status.HTTP_202_ACCEPTED
    assert act_dup_resp.json()["clock_updated"] == "false"

    # Non-qualifying login activity does not advance organization clock
    act_login_resp = client.post(
        "/api/v1/lifecycle/activity",
        json={
            "event_id": "evt-login-org-001",
            "organization_id": str(organization_id),
            "activity_type": "user_login",
            "occurred_at": qualifying_event_time.isoformat(),
            "source": "auth_service",
        },
    )
    assert act_login_resp.status_code == status.HTTP_202_ACCEPTED
    assert act_login_resp.json()["clock_updated"] == "false"

    # Step 20: Standby placement, extension request, Platform Admin review, and auto-resumption
    standby_resp = client.post(
        f"/api/v1/lifecycle/branches/{branch_id}/standby",
        json={
            "duration_days": 14,
            "reason": "Monsoon clinic renovation and stock audit.",
        },
    )
    assert standby_resp.status_code == status.HTTP_200_OK
    assert standby_resp.json()["status"] == "active"

    # Verify WP6-A branch operational_status is synchronized to standby
    db.expire_all()
    branch_in_standby = (
        db.query(OrganizationBranch).filter(OrganizationBranch.id == branch_id).first()
    )
    assert branch_in_standby is not None
    assert branch_in_standby.operational_status == "standby"

    ext_req_resp = client.post(
        f"/api/v1/lifecycle/standby/{branch_id}/extension",
        json={
            "extension_days": 7,
            "reason": "Electrical safety certification inspection.",
        },
    )
    assert ext_req_resp.status_code == status.HTTP_200_OK
    assert ext_req_resp.json()["extension_requested_days"] == 7

    # Unauthorized non-admin cannot review standby extension
    unauth_ext_review = client.post(
        f"/api/v1/lifecycle/standby/{branch_id}/review-extension",
        json={"approved": True, "review_notes": "Attempted self-approval"},
    )
    assert unauth_ext_review.status_code == status.HTTP_403_FORBIDDEN

    # Platform Admin approves standby extension
    principal_holder["principal"] = admin_principal
    ext_review_resp = client.post(
        f"/api/v1/lifecycle/standby/{branch_id}/review-extension",
        json={"approved": True, "review_notes": "Approved for safety inspection."},
    )
    assert ext_review_resp.status_code == status.HTTP_200_OK
    assert ext_review_resp.json()["extension_approved"] is True
    assert ext_review_resp.json()["approved_duration_days"] == 21

    # Simulate standby expiration and automatic resumption via scheduler
    db.expire_all()
    future_after_standby = datetime.now(UTC) + timedelta(days=25)
    resumed_count = lifecycle_svc.process_expired_standbys(as_of=future_after_standby)
    db.commit()
    assert resumed_count == 1
    assert lifecycle_repo.get_lifecycle_record(branch_id).current_state == "active"
    db.expire_all()
    assert (
        db.query(OrganizationBranch)
        .filter(OrganizationBranch.id == branch_id)
        .first()
        .operational_status
        == "active"
    )

    # Step 21: Inactivity reminder milestones and automatic inactive transition
    # Advance evaluation time to 150 days elapsed (30 days remaining -> day_30 milestone)
    evals_150 = lifecycle_svc.process_inactivity_cycle(
        as_of=t_base + timedelta(days=150)
    )
    db.commit()
    assert any(e.entity_id == organization_id for e in evals_150)

    # Advance evaluation time beyond 180 days for organization -> transitions to inactive
    lifecycle_svc.process_inactivity_cycle(as_of=t_base + timedelta(days=181))
    db.commit()
    assert (
        lifecycle_repo.get_lifecycle_record(organization_id).current_state == "inactive"
    )

    # Verify WP6-A Organization.status == "inactive" and WP6-B OrganizationApplication.verification_status == "reverification_required"
    from app.onboarding.models import OrganizationApplication

    db.expire_all()
    org_inactive = (
        db.query(Organization).filter(Organization.id == organization_id).first()
    )
    assert org_inactive.status == "inactive"
    app_inactive = (
        db.query(OrganizationApplication)
        .filter(OrganizationApplication.id == application_id)
        .first()
    )
    assert app_inactive.verification_status == "reverification_required"

    # Repeat scheduler execution via Platform Admin endpoint is idempotent
    sched_resp_1 = client.post("/api/v1/lifecycle/admin/scheduler/run")
    assert sched_resp_1.status_code == status.HTTP_200_OK
    sched_resp_2 = client.post("/api/v1/lifecycle/admin/scheduler/run")
    assert sched_resp_2.status_code == status.HTTP_200_OK

    # Step 22: Reactivation request, WP6-B reverification requirement, and Platform Admin approval
    principal_holder["principal"] = owner_principal

    # Bypass attempt: injecting reverification_completed=True in submission payload MUST be rejected (422)
    bypass_submit_resp = client.post(
        "/api/v1/lifecycle/reactivations",
        json={
            "entity_id": str(organization_id),
            "is_branch": False,
            "updated_information": {"official_phone": "+913322119900"},
            "document_reference_ids": [str(doc_data["id"])],
            "reverification_completed": True,
        },
    )
    assert bypass_submit_resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    react_submit_resp = client.post(
        "/api/v1/lifecycle/reactivations",
        json={
            "entity_id": str(organization_id),
            "is_branch": False,
            "updated_information": {
                "official_phone": "+913322119900",
                "compliance_confirmation": "Annual return filed for FY 2026",
            },
            "document_reference_ids": [str(doc_data["id"])],
        },
    )
    assert react_submit_resp.status_code == status.HTTP_201_CREATED
    react_request_id = react_submit_resp.json()["request_id"]
    assert react_submit_resp.json()["reverification_completed"] is False

    # Premature approval before WP6-B reverification MUST be rejected (400 Bad Request)
    principal_holder["principal"] = admin_principal
    premature_approve = client.post(
        f"/api/v1/lifecycle/reactivations/{react_request_id}/review",
        json={"approved": True, "reason": "Premature approval without reverification"},
    )
    assert premature_approve.status_code == status.HTTP_400_BAD_REQUEST

    # Complete WP6-B reverification
    reverify_resp = client.post(
        f"/api/v1/lifecycle/reactivations/{react_request_id}/reverify"
    )
    assert reverify_resp.status_code == status.HTTP_200_OK
    assert reverify_resp.json()["reverification_completed"] is True

    # Confirm WP6-B OrganizationApplication.verification_status was restored to "verified"
    db.expire_all()
    app_reverified = (
        db.query(OrganizationApplication)
        .filter(OrganizationApplication.id == application_id)
        .first()
    )
    assert app_reverified.verification_status == "verified"

    # Approve reactivation after reverification completes
    react_approve_resp = client.post(
        f"/api/v1/lifecycle/reactivations/{react_request_id}/review",
        json={
            "approved": True,
            "reason": "WP6-B compliance documents reverified and approved.",
        },
    )
    assert react_approve_resp.status_code == status.HTTP_200_OK
    assert react_approve_resp.json()["status"] == "approved"

    # Confirm organization returned to active state in both WP6-D and WP6-A
    org_after_react = client.get(f"/api/v1/lifecycle/organizations/{organization_id}")
    assert org_after_react.status_code == status.HTTP_200_OK
    assert org_after_react.json()["current_state"] == "active"
    db.expire_all()
    assert (
        db.query(Organization).filter(Organization.id == organization_id).first().status
        == "active"
    )

    # Step 23: Branch closure readiness (fail-closed when providers missing, then ready when cleared)
    principal_holder["principal"] = owner_principal
    closure_req_resp = client.post(
        f"/api/v1/lifecycle/branches/{branch_id}/closure-request",
        json={"reason": "Consolidating North Kolkata clinic into HQ facility."},
    )
    assert closure_req_resp.status_code == status.HTTP_200_OK
    assert closure_req_resp.json()["status"] == "closure_pending"
    db.expire_all()
    assert (
        db.query(OrganizationBranch)
        .filter(OrganizationBranch.id == branch_id)
        .first()
        .operational_status
        == "temporarily_closed"
    )

    # Without configured volunteer/inventory/assistance providers, closure readiness fails closed
    readiness_blocked = client.get(
        f"/api/v1/lifecycle/branches/{branch_id}/closure-readiness"
    )
    assert readiness_blocked.status_code == status.HTTP_200_OK
    assert readiness_blocked.json()["is_closure_ready"] is False

    complete_blocked = client.post(
        f"/api/v1/lifecycle/branches/{branch_id}/closure-complete"
    )
    assert complete_blocked.status_code == status.HTTP_409_CONFLICT

    # Wire ready providers for closure readiness and complete branch closure
    from app.lifecycle.dependencies import get_closure_evaluator

    class _ReadyProvider:
        def __init__(self, check_type: ClosureCheckType) -> None:
            self._type = check_type

        def check_volunteers(self, entity_id: UUID, is_branch: bool):
            return ClosureCheckResult(
                check_type=self._type,
                status=ClosureReadinessStatus.READY,
                outstanding_count=0,
                details="All volunteer assignments transferred.",
            )

        def check_inventory(self, entity_id: UUID, is_branch: bool):
            return ClosureCheckResult(
                check_type=self._type,
                status=ClosureReadinessStatus.READY,
                outstanding_count=0,
                details="All inventory transferred to HQ.",
            )

        def check_assistance(self, entity_id: UUID, is_branch: bool):
            return ClosureCheckResult(
                check_type=self._type,
                status=ClosureReadinessStatus.READY,
                outstanding_count=0,
                details="All assistance cases closed.",
            )

    ready_evaluator = ClosureReadinessEvaluator(
        volunteer_checker=_ReadyProvider(ClosureCheckType.VOLUNTEERS),
        inventory_checker=_ReadyProvider(ClosureCheckType.INVENTORY),
        assistance_checker=_ReadyProvider(ClosureCheckType.ASSISTANCE),
    )
    client.app.dependency_overrides[get_closure_evaluator] = lambda: ready_evaluator

    complete_ready = client.post(
        f"/api/v1/lifecycle/branches/{branch_id}/closure-complete"
    )
    assert complete_ready.status_code == status.HTTP_200_OK
    assert complete_ready.json()["status"] == "closed"
    db.expire_all()
    assert (
        db.query(OrganizationBranch)
        .filter(OrganizationBranch.id == branch_id)
        .first()
        .operational_status
        == "inactive"
    )

    # Permanently closed branch cannot be re-opened via WP6-A branch status endpoint (even by Platform Admin)
    reopen_closed_owner = client.patch(
        f"/api/v1/branches/{branch_id}/status",
        json={"operational_status": "active"},
    )
    assert reopen_closed_owner.status_code == status.HTTP_403_FORBIDDEN

    principal_holder["principal"] = admin_principal
    reopen_closed_admin = client.patch(
        f"/api/v1/branches/{branch_id}/status",
        json={"operational_status": "active"},
    )
    assert reopen_closed_admin.status_code == status.HTTP_400_BAD_REQUEST
    principal_holder["principal"] = owner_principal

    # Step 24: Audit history, transactional outbox delivery, and Platform Admin overview
    org_history_resp = client.get(f"/api/v1/lifecycle/history/{organization_id}")
    assert org_history_resp.status_code == status.HTTP_200_OK
    org_events = [e["event_name"] for e in org_history_resp.json()]
    assert "organization.lifecycle.inactivity_warning" in org_events
    assert "organization.lifecycle.became_inactive" in org_events
    assert "organization.lifecycle.reactivation_requested" in org_events
    assert "organization.lifecycle.reactivated" in org_events

    branch_history_resp = client.get(f"/api/v1/lifecycle/history/{branch_id}")
    assert branch_history_resp.status_code == status.HTTP_200_OK
    branch_events = [e["event_name"] for e in branch_history_resp.json()]
    assert "organization.branch.lifecycle.standby_started" in branch_events
    assert "organization.branch.lifecycle.standby_ended" in branch_events
    assert "organization.branch.closure_requested" in branch_events
    assert "organization.branch.closed" in branch_events

    # Outbox messages persisted atomically and published cleanly
    outbox_svc = LifecycleOutboxService(db)
    pending_outbox = outbox_svc.fetch_pending(limit=100)
    assert len(pending_outbox) >= 6
    published_count = outbox_svc.process_outbox(limit=100)
    db.commit()
    assert published_count == len(pending_outbox)

    # Autonomous LifecycleScheduler execution & idempotency
    from app.lifecycle.scheduler import LifecycleScheduler

    scheduler = LifecycleScheduler(session_factory=integrated_setup["db_factory"])
    sched_res_a = scheduler.run_once()
    sched_res_b = scheduler.run_once()
    assert sched_res_b.resumed_standbys == 0
    assert sched_res_b.transitions_to_inactive == 0

    # Non-admin rejected from Platform Admin overview
    unauth_overview = client.get("/api/v1/lifecycle/admin/overview")
    assert unauth_overview.status_code == status.HTTP_403_FORBIDDEN

    # Platform Admin overview succeeds
    principal_holder["principal"] = admin_principal
    admin_overview = client.get("/api/v1/lifecycle/admin/overview")
    assert admin_overview.status_code == status.HTTP_200_OK
    assert admin_overview.json()["total_active_organizations"] >= 1
    assert sched_res_a.started_at <= sched_res_b.started_at


def test_self_verification_prevention(integrated_setup):
    """Enforce strict conflict of interest prevention: applicant cannot approve their own application."""
    client: TestClient = integrated_setup["client"]
    principal_holder = integrated_setup["principal_holder"]
    db: Session = integrated_setup["session"]

    id_svc = IdentityService(db)
    # Create user who holds BOTH applicant identity and Platform Admin grant (rogue admin)
    rogue_user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="rogue.admin@unitecare.gov.in",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=rogue_user.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )
    db.commit()

    rogue_principal = AuthenticatedPrincipal(
        user_id=rogue_user.id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier_id=rogue_user.identifiers[0].id,
        verified_identifier_type=IdentifierType.EMAIL,
        grants=id_svc.list_role_grants(rogue_user.id),
        active_scope=ScopeContext(scope_type=ScopeType.PLATFORM),
        authenticated_at=datetime.now(UTC),
    )
    principal_holder["principal"] = rogue_principal

    # Create application as rogue user
    app_payload = {
        "legal_name": "Conflict NGO Foundation",
        "display_name": "Conflict NGO",
        "ngo_category": "society",
        "registration_number": "WB/ACT/2026/ROGUE01",
        "official_email": "rogue@care.org",
        "official_phone": "+913322118899",
        "address_line1": "99 Conflict Way",
        "city": "Kolkata",
        "district": "Kolkata",
        "state": "West Bengal",
        "postal_code": "700001",
        "country": "India",
        "primary_representative_name": "Rogue Admin",
        "primary_representative_designation": "Director",
        "primary_representative_email": "rogue.admin@unitecare.gov.in",
        "primary_representative_phone": "+913322118899",
    }
    create_resp = client.post("/api/v1/onboarding/applications", json=app_payload)
    assert create_resp.status_code == status.HTTP_201_CREATED
    app_id = create_resp.json()["id"]

    # Upload document
    pdf_bytes = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\nxref\n0 2\ntrailer<</Size 2/Root 1 0 R>>\nstartxref\n50\n%%EOF"
    client.post(
        f"/api/v1/onboarding/applications/{app_id}/documents",
        json={
            "document_type": "registration_certificate",
            "file_name": "cert.pdf",
            "file_content_base64": base64.b64encode(pdf_bytes).decode("ascii"),
            "mime_type": "application/pdf",
        },
    )

    # Submit application
    submit_resp = client.post(
        f"/api/v1/onboarding/applications/{app_id}/submit",
        json={"submission_notes": "Attempting self verification."},
    )
    assert submit_resp.status_code == status.HTTP_200_OK

    # Attempt self-approval as the reviewer
    approve_resp = client.post(
        f"/api/v1/onboarding/admin/applications/{app_id}/approve",
        json={"decision_reason": "Self-approving my own organization."},
    )
    assert approve_resp.status_code == status.HTTP_403_FORBIDDEN
    assert "Conflict of interest" in approve_resp.json()["detail"]


def test_non_admin_cannot_access_verification_workspace(integrated_setup):
    """Verify that ordinary applicants cannot access the Platform Admin verification endpoints."""
    client: TestClient = integrated_setup["client"]
    principal_holder = integrated_setup["principal_holder"]
    db: Session = integrated_setup["session"]

    id_svc = IdentityService(db)
    user, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="standard.user@care.org",
        is_verified=True,
    )
    db.commit()

    standard_principal = _build_principal_from_user(db, user.id)
    principal_holder["principal"] = standard_principal

    # Attempt to list verification queue
    queue_resp = client.get("/api/v1/onboarding/admin/applications")
    assert queue_resp.status_code == status.HTTP_403_FORBIDDEN


def test_wp6_postgresql_full_cross_module_journey(tmp_path: Path):
    """Execute the full WP6 cross-module E2E journey against an isolated PostgreSQL schema when TEST_DATABASE_URL is set."""
    from sqlalchemy import text

    from tests.test_database_integration import get_test_database_url

    db_url = get_test_database_url()
    if db_url is None:
        pytest.skip(
            "TEST_DATABASE_URL is not configured; skipping PostgreSQL E2E journey."
        )

    schema_name = f"wp6_e2e_{uuid4().hex[:12]}"
    admin_engine = create_engine(
        db_url, pool_pre_ping=True, isolation_level="AUTOCOMMIT"
    )
    pg_engine = create_engine(
        db_url,
        pool_pre_ping=True,
        connect_args={"options": f"-csearch_path={schema_name}"},
    )
    try:
        with admin_engine.connect() as conn:
            conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))

        Base.metadata.create_all(pg_engine)

        # Re-use _build_integrated_setup with schema-isolated pg_engine
        setup_gen = _build_integrated_setup(pg_engine, tmp_path)
        setup_ctx = next(setup_gen)
        try:
            test_wp6_full_cross_module_e2e_journey(setup_ctx)
        finally:
            try:
                next(setup_gen)
            except StopIteration:
                pass
    finally:
        pg_engine.dispose()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()
