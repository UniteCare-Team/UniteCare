"""Regression tests for Needs Officer membership application validation.

Covers:
1. User with no membership in selected NGO can apply as Needs Officer.
2. User with active membership in a different NGO (org or branch scoped) can apply to selected NGO.
3. Inactive memberships (revoked grants, stale removed/transferred owners, inactive/closed branches,
   rejected/revoked requests, unaccepted invitations) do not trigger false active-member rejections.
4. Pending membership requests follow the documented lifecycle (per-NGO scoped, distinct error).
5. Genuinely active members (org or active-branch scoped) receive a truthful, actionable response
   directing them to NGO Admin role assignment without creating duplicate memberships or claiming
   they are already Needs Officers.
6. Existing Needs Officers and duplicate applications follow policy cleanly.
7. Unauthorized, non-existent, unverified, inactive, or lifecycle-suspended organizations, wrong
   branches, and signed-in session vs submitted email mismatches are rejected cleanly.
8. Platform/independent roles and NGO role assignments remain distinct from NGO membership.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.models import UserPasswordCredential
from app.auth.security import PasswordHasher, hash_token
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.enums import InvitationStatus, MembershipRequestStatus, OwnerStatus
from app.governance.models import (
    OrganizationAdminInvitation,
    OrganizationMembershipRequest,
    OrganizationOwner,
)
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount
from app.lifecycle.models import LifecycleEntityState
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


def _issue_bearer(
    session: Session,
    test_settings: Settings,
    user: UserAccount,
) -> str:
    from app.sessions.enums import ClientType
    from app.sessions.transport import MobileMemoryTokenSink

    identity_service = IdentityService(session)
    identifiers = identity_service.repository.list_user_identifiers(user.id)
    assert identifiers
    principal = identity_service.build_authenticated_principal(
        user.id,
        assurance_level=AuthAssuranceLevel.AAL1,
        verified_identifier=identifiers[0],
        allow_unverified_identifier=True,
    )
    session_service = SessionService(session=session, settings=test_settings)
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
    return token


def _create_user(
    session: Session,
    test_settings: Settings,
    *,
    email: str,
    full_name: str,
    password: str = "SecurePass#2026",
) -> tuple[UserAccount, str]:
    identity_service = IdentityService(session)
    hasher = PasswordHasher(settings=test_settings)
    user, _ = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        status=AccountStatus.ACTIVE,
        full_name=full_name,
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    session.add(
        UserPasswordCredential(
            user_id=user.id,
            password_hash=hasher.hash(password),
        )
    )
    session.flush()
    token = _issue_bearer(session, test_settings, user)
    return user, token


def _seed_ngo(
    session: Session,
    test_settings: Settings,
    *,
    name: str,
    slug: str,
    reg_no: str,
    owner_email: str,
    status: str = OrganizationStatus.ACTIVE.value,
    verification_status: str = VerificationStatus.VERIFIED.value,
) -> tuple[Organization, OrganizationBranch, UserAccount, str]:
    identity_service = IdentityService(session)
    hasher = PasswordHasher(settings=test_settings)

    owner_user, _ = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=owner_email,
        status=AccountStatus.ACTIVE,
        full_name=f"{name} Owner",
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    session.add(
        UserPasswordCredential(
            user_id=owner_user.id,
            password_hash=hasher.hash("OwnerSecure#2026"),
        )
    )

    org = Organization(
        name=name,
        display_name=name,
        slug=slug,
        category=OrganizationCategory.HEALTHCARE.value,
        registration_number=reg_no,
        contact_email=f"contact@{slug}.org",
        contact_phone="+919876543210",
        address_line1="10 Relief Road",
        city="Kolkata",
        state_province="West Bengal",
        postal_code="700016",
        country_code="IN",
        jurisdiction="West Bengal / Kolkata",
        status=status,
        verification_status=verification_status,
    )
    session.add(org)
    session.flush()

    hq_branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ",
        branch_code="HQ",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add(hq_branch)
    session.flush()

    identity_service.grant_role(
        user_id=owner_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
        granted_by_user_id=owner_user.id,
    )
    session.add(
        OrganizationOwner(
            organization_id=org.id,
            user_id=owner_user.id,
            is_primary_representative=True,
            status=OwnerStatus.ACTIVE.value,
            appointed_by_user_id=owner_user.id,
        )
    )
    session.flush()

    owner_token = _issue_bearer(session, test_settings, owner_user)
    return org, hq_branch, owner_user, owner_token


def test_user_with_no_membership_can_apply_as_needs_officer(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Rule A / Case 1: Both unauthenticated new users and authenticated non-members can apply."""
    org, _, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Seva Relief Trust",
        slug="seva-relief-trust",
        reg_no="WB-SRT-001",
        owner_email="owner@sevarelief.org",
    )

    # 1a. Unauthenticated new applicant applies as needs_officer
    resp_unauth = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Neha Roy",
            "applicant_email": "neha.roy@example.org",
            "password": "NehaPassword#2026",
            "requested_role": "needs_officer",
            "message": "Applying to serve as Needs Officer.",
        },
        headers={"Origin": "https://testserver"},
    )
    assert resp_unauth.status_code == 201, resp_unauth.text
    assert resp_unauth.json()["requested_role"] == RoleCode.NEEDS_OFFICER.value
    assert resp_unauth.json()["status"] == MembershipRequestStatus.PENDING.value

    # 1b. Authenticated user with zero memberships applies (including mixed-case matching email)
    client.cookies.clear()
    user, token = _create_user(
        db_session,
        test_settings,
        email="arjun.das@example.org",
        full_name="Arjun Das",
    )
    resp_auth = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Arjun Das",
            "applicant_email": "ARJUN.DAS@EXAMPLE.ORG",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp_auth.status_code == 201, resp_auth.text
    assert resp_auth.json()["applicant_user_id"] == str(user.id)
    assert resp_auth.json()["requested_role"] == RoleCode.NEEDS_OFFICER.value


def test_user_with_membership_in_different_ngo_can_apply_to_selected_ngo(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Rule A / Case 2: Active org- or branch-scoped membership in NGO B never blocks NGO A."""
    org_a, _, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Alpha Aid Foundation",
        slug="alpha-aid-foundation",
        reg_no="WB-AAF-001",
        owner_email="owner@alphaaid.org",
    )
    org_b, branch_b, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Beta Care Society",
        slug="beta-care-society",
        reg_no="WB-BCS-002",
        owner_email="owner@betacare.org",
    )

    identity_service = IdentityService(db_session)

    # User 1 has active organization-scoped role in NGO B
    user1, token1 = _create_user(
        db_session,
        test_settings,
        email="member.orgb@example.org",
        full_name="Meera Sen",
    )
    identity_service.grant_role(
        user_id=user1.id,
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_b.id,
    )
    db_session.commit()

    resp1 = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org_a.id),
            "applicant_full_name": "Meera Sen",
            "applicant_email": "member.orgb@example.org",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {token1}"},
    )
    assert resp1.status_code == 201, resp1.text
    assert resp1.json()["organization_id"] == str(org_a.id)

    # User 2 has active branch-scoped Needs Officer role in NGO B's branch
    user2, token2 = _create_user(
        db_session,
        test_settings,
        email="branch.orgb@example.org",
        full_name="Kiran Bose",
    )
    identity_service.grant_role(
        user_id=user2.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.BRANCH,
        scope_id=branch_b.id,
    )
    db_session.commit()

    resp2 = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org_a.id),
            "applicant_full_name": "Kiran Bose",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert resp2.status_code == 201, resp2.text
    assert resp2.json()["organization_id"] == str(org_a.id)


def test_inactive_memberships_do_not_trigger_false_active_member_rejection(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Rule A & C / Case 3: Revoked grants, stale removed owners, inactive branches, rejected requests,
    and unaccepted invitations must never trigger false active-member rejections."""
    org, hq_branch, owner_user, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Sundarban Seva",
        slug="sundarban-seva",
        reg_no="WB-SS-003",
        owner_email="owner@sundarbanseva.org",
    )
    inactive_branch = OrganizationBranch(
        organization_id=org.id,
        name="Old Closed Branch",
        branch_code="OLD-01",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.INACTIVE.value,
        city="Howrah",
        state_province="West Bengal",
        country_code="IN",
    )
    suspended_lc_branch = OrganizationBranch(
        organization_id=org.id,
        name="Suspended Lifecycle Branch",
        branch_code="SUS-01",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Siliguri",
        state_province="West Bengal",
        country_code="IN",
    )
    db_session.add_all([inactive_branch, suspended_lc_branch])
    db_session.flush()
    db_session.add(
        LifecycleEntityState(
            organization_id=org.id,
            branch_id=suspended_lc_branch.id,
            current_state="suspended",
            last_meaningful_activity_at=datetime.now(UTC),
        )
    )
    db_session.commit()

    identity_service = IdentityService(db_session)

    # 3a. Previously approved member whose role grant was revoked
    revoked_user, revoked_token = _create_user(
        db_session,
        test_settings,
        email="revoked.member@example.org",
        full_name="Revoked Member",
    )
    identity_service.grant_role(
        user_id=revoked_user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    identity_service.revoke_role(
        user_id=revoked_user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
        revoked_by_user_id=owner_user.id,
    )
    db_session.add(
        OrganizationMembershipRequest(
            organization_id=org.id,
            applicant_user_id=revoked_user.id,
            applicant_full_name="Revoked Member",
            applicant_email="revoked.member@example.org",
            requested_role=RoleCode.VOLUNTEER.value,
            assigned_role=RoleCode.VOLUNTEER.value,
            scope_type=ScopeType.ORGANIZATION.value,
            scope_id=org.id,
            status=MembershipRequestStatus.APPROVED.value,
        )
    )
    db_session.commit()

    resp_revoked = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Revoked Member",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {revoked_token}"},
    )
    assert resp_revoked.status_code == 201, resp_revoked.text

    # 3b. Stale NGO_OWNER grant whose OrganizationOwner record was marked removed
    stale_owner, stale_owner_token = _create_user(
        db_session,
        test_settings,
        email="stale.owner@example.org",
        full_name="Stale Former Owner",
    )
    identity_service.grant_role(
        user_id=stale_owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db_session.add(
        OrganizationOwner(
            organization_id=org.id,
            user_id=stale_owner.id,
            is_primary_representative=False,
            status=OwnerStatus.REMOVED.value,
            removed_at=datetime.now(UTC),
            appointed_by_user_id=owner_user.id,
        )
    )
    db_session.commit()

    resp_stale_owner = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Stale Former Owner",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {stale_owner_token}"},
    )
    assert resp_stale_owner.status_code == 201, resp_stale_owner.text

    # 3c. Grant tied only to an INACTIVE branch of the selected NGO
    inactive_br_user, inactive_br_token = _create_user(
        db_session,
        test_settings,
        email="inactive.branch@example.org",
        full_name="Inactive Branch Member",
    )
    identity_service.grant_role(
        user_id=inactive_br_user.id,
        role_code=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=inactive_branch.id,
    )
    db_session.commit()

    resp_inactive_br = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Inactive Branch Member",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {inactive_br_token}"},
    )
    assert resp_inactive_br.status_code == 201, resp_inactive_br.text

    # 3d. Grant tied only to a lifecycle-suspended branch of the selected NGO
    sus_br_user, sus_br_token = _create_user(
        db_session,
        test_settings,
        email="suspended.branch@example.org",
        full_name="Suspended Branch Member",
    )
    identity_service.grant_role(
        user_id=sus_br_user.id,
        role_code=RoleCode.FIELD_COORDINATOR,
        scope_type=ScopeType.BRANCH,
        scope_id=suspended_lc_branch.id,
    )
    db_session.commit()

    resp_sus_br = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Suspended Branch Member",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {sus_br_token}"},
    )
    assert resp_sus_br.status_code == 201, resp_sus_br.text

    # 3e. Previously rejected membership request + revoked invitation for selected NGO
    rejected_user, rejected_token = _create_user(
        db_session,
        test_settings,
        email="rejected.past@example.org",
        full_name="Previously Rejected",
    )
    db_session.add(
        OrganizationMembershipRequest(
            organization_id=org.id,
            applicant_user_id=rejected_user.id,
            applicant_full_name="Previously Rejected",
            applicant_email="rejected.past@example.org",
            requested_role=RoleCode.NEEDS_OFFICER.value,
            scope_type=ScopeType.ORGANIZATION.value,
            scope_id=org.id,
            status=MembershipRequestStatus.REJECTED.value,
            decision_reason="Previous cycle closed.",
        )
    )
    db_session.add(
        OrganizationAdminInvitation(
            organization_id=org.id,
            branch_id=hq_branch.id,
            recipient_name="Previously Rejected",
            recipient_email="rejected.past@example.org",
            intended_user_id=rejected_user.id,
            intended_role=RoleCode.NEEDS_OFFICER.value,
            scope_type=ScopeType.ORGANIZATION.value,
            scope_id=org.id,
            invited_by_user_id=owner_user.id,
            token_hash=hash_token("revoked-invite-token"),
            status=InvitationStatus.REVOKED.value,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    db_session.commit()

    resp_reapply = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Previously Rejected",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {rejected_token}"},
    )
    assert resp_reapply.status_code == 201, resp_reapply.text


def test_pending_membership_follows_documented_lifecycle(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Rule C / Case 4: Pending request blocks duplicate on same NGO (distinct error) but not other NGOs."""
    org_a, _, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Ganga Relief",
        slug="ganga-relief",
        reg_no="WB-GR-004",
        owner_email="owner@gangarelief.org",
    )
    org_b, _, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Hooghly Care",
        slug="hooghly-care",
        reg_no="WB-HC-005",
        owner_email="owner@hooghlycare.org",
    )

    _, token = _create_user(
        db_session,
        test_settings,
        email="pending.applicant@example.org",
        full_name="Ritu Paul",
    )

    first = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org_a.id),
            "applicant_full_name": "Ritu Paul",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert first.status_code == 201

    # Duplicate request for SAME NGO -> 409 PENDING_MEMBERSHIP_REQUEST_EXISTS, NOT active member
    dup = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org_a.id),
            "applicant_full_name": "Ritu Paul",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert dup.status_code == 409
    body = dup.json()
    assert body["error_code"] == "PENDING_MEMBERSHIP_REQUEST_EXISTS"
    assert "pending membership request" in body["detail"].lower()
    assert "already an active member" not in body["detail"].lower()

    # Applying to a DIFFERENT NGO while pending at NGO A -> 201 Created
    other = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org_b.id),
            "applicant_full_name": "Ritu Paul",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert other.status_code == 201, other.text


def test_genuinely_active_member_receives_actionable_role_assignment_guidance(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Rule B / Case 5: Active NGO/branch member applying as Needs Officer gets truthful actionable 409,
    creates zero duplicate membership requests, and is not falsely called a Needs Officer."""
    org, hq_branch, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Bengal Aid Network",
        slug="bengal-aid-network",
        reg_no="WB-BAN-006",
        owner_email="owner@bengalaid.org",
    )
    identity_service = IdentityService(db_session)

    # 5a. Org-scoped Volunteer applies as Needs Officer
    vol_user, vol_token = _create_user(
        db_session,
        test_settings,
        email="active.volunteer@example.org",
        full_name="Suman Mitra",
    )
    identity_service.grant_role(
        user_id=vol_user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db_session.commit()

    resp_vol = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Suman Mitra",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {vol_token}"},
    )
    assert resp_vol.status_code == 409
    vol_body = resp_vol.json()
    assert vol_body["error_code"] == "ALREADY_ACTIVE_NGO_MEMBER"
    assert "already an active member of this ngo" in vol_body["detail"].lower()
    assert "ngo administrator" in vol_body["detail"].lower()
    assert "needs officer" in vol_body["detail"].lower()
    assert "already hold the needs officer role" not in vol_body["detail"].lower()

    # Confirm zero duplicate membership requests created
    created_rows = (
        db_session.execute(
            select(OrganizationMembershipRequest).where(
                OrganizationMembershipRequest.applicant_user_id == vol_user.id
            )
        )
        .scalars()
        .all()
    )
    assert created_rows == []

    # 5b. Active Branch Admin in an active branch of this NGO applies (with branch_id=None and branch_id=hq_branch.id)
    br_user, br_token = _create_user(
        db_session,
        test_settings,
        email="active.branch.admin@example.org",
        full_name="Tania Ghosh",
    )
    identity_service.grant_role(
        user_id=br_user.id,
        role_code=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=hq_branch.id,
    )
    db_session.commit()

    resp_br_org = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Tania Ghosh",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {br_token}"},
    )
    assert resp_br_org.status_code == 409
    assert resp_br_org.json()["error_code"] == "ALREADY_ACTIVE_NGO_MEMBER"
    assert "ngo administrator" in resp_br_org.json()["detail"].lower()

    resp_br_scoped = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "branch_id": str(hq_branch.id),
            "applicant_full_name": "Tania Ghosh",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {br_token}"},
    )
    assert resp_br_scoped.status_code == 409
    assert resp_br_scoped.json()["error_code"] == "ALREADY_ACTIVE_BRANCH_MEMBER"
    assert (
        "already an active member of this branch"
        in resp_br_scoped.json()["detail"].lower()
    )
    assert "ngo administrator" in resp_br_scoped.json()["detail"].lower()


def test_existing_needs_officer_and_duplicate_application_policy(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Case 6: Existing Needs Officer (org- or branch-scoped) receives ALREADY_HAS_REQUESTED_ROLE."""
    org, hq_branch, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Kalyani Relief",
        slug="kalyani-relief",
        reg_no="WB-KR-007",
        owner_email="owner@kalyanirelief.org",
    )
    identity_service = IdentityService(db_session)

    org_officer, org_officer_token = _create_user(
        db_session,
        test_settings,
        email="org.officer@example.org",
        full_name="Devika Pal",
    )
    identity_service.grant_role(
        user_id=org_officer.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )

    branch_officer, branch_officer_token = _create_user(
        db_session,
        test_settings,
        email="branch.officer@example.org",
        full_name="Rohan Sen",
    )
    identity_service.grant_role(
        user_id=branch_officer.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.BRANCH,
        scope_id=hq_branch.id,
    )
    db_session.commit()

    resp_org = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Devika Pal",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {org_officer_token}"},
    )
    assert resp_org.status_code == 409
    assert resp_org.json()["error_code"] == "ALREADY_HAS_REQUESTED_ROLE"
    assert "already hold the needs officer role" in resp_org.json()["detail"].lower()

    resp_branch_same = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "branch_id": str(hq_branch.id),
            "applicant_full_name": "Rohan Sen",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {branch_officer_token}"},
    )
    assert resp_branch_same.status_code == 409
    assert resp_branch_same.json()["error_code"] == "ALREADY_HAS_REQUESTED_ROLE"
    assert "this branch" in resp_branch_same.json()["detail"].lower()

    resp_branch_to_org = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Rohan Sen",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {branch_officer_token}"},
    )
    assert resp_branch_to_org.status_code == 409
    assert resp_branch_to_org.json()["error_code"] == "ALREADY_HAS_REQUESTED_ROLE"
    assert "branch of this ngo" in resp_branch_to_org.json()["detail"].lower()


def test_unauthorized_org_and_signed_in_session_email_mismatch_rejected(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Case 7: Invalid/inactive orgs, wrong branches, and signed-in session email mismatch fail cleanly."""
    active_org, _, _, owner_token = _seed_ngo(
        db_session,
        test_settings,
        name="Verified Active NGO",
        slug="verified-active-ngo",
        reg_no="WB-VAN-008",
        owner_email="owner@verifiedactive.org",
    )
    pending_org, _, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Pending Unverified NGO",
        slug="pending-unverified-ngo",
        reg_no="WB-PUN-009",
        owner_email="owner@pendingunverified.org",
        status=OrganizationStatus.PENDING.value,
        verification_status=VerificationStatus.PENDING.value,
    )
    lifecycle_suspended_org, _, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Lifecycle Suspended NGO",
        slug="lifecycle-suspended-ngo",
        reg_no="WB-LSN-010",
        owner_email="owner@lifecyclesuspended.org",
    )
    db_session.add(
        LifecycleEntityState(
            organization_id=lifecycle_suspended_org.id,
            branch_id=None,
            current_state="suspended",
            last_meaningful_activity_at=datetime.now(UTC),
        )
    )
    other_org, other_branch, _, _ = _seed_ngo(
        db_session,
        test_settings,
        name="Other Active NGO",
        slug="other-active-ngo",
        reg_no="WB-OAN-011",
        owner_email="owner@otheractive.org",
    )
    db_session.commit()

    _, applicant_token = _create_user(
        db_session,
        test_settings,
        email="clean.applicant@example.org",
        full_name="Clean Applicant",
    )

    # 7a. Non-existent organization -> 404
    resp_404 = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(uuid4()),
            "applicant_full_name": "Clean Applicant",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert resp_404.status_code == 404

    # 7b. Pending/unverified organization -> 403
    resp_pending = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(pending_org.id),
            "applicant_full_name": "Clean Applicant",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert resp_pending.status_code == 403

    # 7c. Lifecycle-suspended organization -> 403
    resp_suspended = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(lifecycle_suspended_org.id),
            "applicant_full_name": "Clean Applicant",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert resp_suspended.status_code == 403

    # 7d. Branch belonging to a different NGO -> 404
    resp_wrong_branch = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(active_org.id),
            "branch_id": str(other_branch.id),
            "applicant_full_name": "Clean Applicant",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert resp_wrong_branch.status_code == 404

    # 7e. Escalated/disallowed role -> 403
    resp_role = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(active_org.id),
            "applicant_full_name": "Clean Applicant",
            "requested_role": "ngo_owner",
        },
        headers={"Authorization": f"Bearer {applicant_token}"},
    )
    assert resp_role.status_code == 403

    # 7f. CRITICAL BUG REGRESSION: Signed-in NGO Owner submits a DIFFERENT applicant's email on /register?mode=join
    # Must return SIGNED_IN_ACCOUNT_MISMATCH, NOT falsely blame the new email as "already an active member of this NGO"
    resp_mismatch = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(active_org.id),
            "applicant_full_name": "Brand New Officer",
            "applicant_email": "brand.new.officer@example.org",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert resp_mismatch.status_code == 409
    mismatch_body = resp_mismatch.json()
    assert mismatch_body["error_code"] == "SIGNED_IN_ACCOUNT_MISMATCH"
    assert "sign out" in mismatch_body["detail"].lower()
    assert "already an active member" not in mismatch_body["detail"].lower()
    assert other_org.id != active_org.id


def test_membership_and_role_assignment_remain_distinct(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    """Case 8: Platform/independent roles are not NGO memberships, and existing NGO members
    can be assigned the Needs Officer role via the existing invitation/role-management flow."""
    org, _, _, owner_token = _seed_ngo(
        db_session,
        test_settings,
        name="Pragati Welfare",
        slug="pragati-welfare",
        reg_no="WB-PW-012",
        owner_email="owner@pragatiwelfare.org",
    )
    identity_service = IdentityService(db_session)

    # 8a. User holding platform-scoped roles (donor + field_reporter + platform volunteer) can apply
    platform_user, platform_token = _create_user(
        db_session,
        test_settings,
        email="independent.user@example.org",
        full_name="Anirban Sen",
    )
    identity_service.grant_role(
        user_id=platform_user.id,
        role_code=RoleCode.DONOR,
        scope_type=ScopeType.PLATFORM,
    )
    identity_service.grant_role(
        user_id=platform_user.id,
        role_code=RoleCode.FIELD_REPORTER,
        scope_type=ScopeType.PLATFORM,
    )
    identity_service.grant_role(
        user_id=platform_user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.PLATFORM,
    )
    db_session.commit()

    resp_platform = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Anirban Sen",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {platform_token}"},
    )
    assert resp_platform.status_code == 201, resp_platform.text

    # 8b. Existing active Volunteer in Pragati Welfare cannot create duplicate membership,
    #     but NGO Admin CAN assign Needs Officer via the existing staff invitation workflow.
    member_user, member_token = _create_user(
        db_session,
        test_settings,
        email="existing.member@example.org",
        full_name="Shreya Chatterjee",
    )
    identity_service.grant_role(
        user_id=member_user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db_session.commit()

    blocked = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Shreya Chatterjee",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert blocked.status_code == 409
    assert blocked.json()["error_code"] == "ALREADY_ACTIVE_NGO_MEMBER"

    invite_resp = client.post(
        f"/api/v1/organizations/{org.id}/invitations",
        json={
            "email": "existing.member@example.org",
            "recipient_name": "Shreya Chatterjee",
            "role_code": "needs_officer",
            "scope_type": "organization",
        },
        headers={"Authorization": f"Bearer {owner_token}"},
    )
    assert invite_resp.status_code == 201, invite_resp.text
    raw_token = invite_resp.json()["debug_raw_token"]
    assert raw_token

    accept_resp = client.post(
        "/api/v1/invitations/accept",
        json={"token": raw_token},
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert accept_resp.status_code == 200, accept_resp.text

    grants_after = identity_service.list_role_grants(member_user.id)
    org_roles = {
        g.role_code
        for g in grants_after
        if g.scope.scope_type == ScopeType.ORGANIZATION and g.scope.scope_id == org.id
    }
    assert RoleCode.VOLUNTEER in org_roles
    assert RoleCode.NEEDS_OFFICER in org_roles

    # Now applying again as Needs Officer accurately reports ALREADY_HAS_REQUESTED_ROLE
    after_assign = client.post(
        "/api/v1/onboarding/membership-requests",
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Shreya Chatterjee",
            "requested_role": "needs_officer",
        },
        headers={"Authorization": f"Bearer {member_token}"},
    )
    assert after_assign.status_code == 409
    assert after_assign.json()["error_code"] == "ALREADY_HAS_REQUESTED_ROLE"
    assert UUID(str(member_user.id)) == member_user.id
