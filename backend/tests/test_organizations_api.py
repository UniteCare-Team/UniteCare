"""Integration tests for Organization and Branch API endpoints (WP6-A).

Verifies authentication requirements, tenant isolation, fine-grained RBAC,
validation rules, and error envelopes across all endpoints.
"""

from collections.abc import Generator
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI, status
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.branches import router as branches_router
from app.api.v1.organizations import router as organizations_router
from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.service import IdentityService
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import TestingTokenSink


@pytest.fixture
def api_engine() -> Generator[Engine]:
    """Isolated SQLite engine for API testing."""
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
def api_db(api_engine: Engine) -> Generator[Session]:
    """Provide session for API testing."""
    factory = sessionmaker(bind=api_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def api_app(api_db: Session) -> FastAPI:
    """FastAPI test app mounting organizations and branches routers."""
    app = FastAPI()
    app.include_router(organizations_router, prefix="/api/v1/organizations")
    app.include_router(branches_router, prefix="/api/v1/branches")

    app.dependency_overrides[get_db] = lambda: api_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        csrf_secret_key="api-test-secret-key-at-least-32-chars-long",
        csrf_trusted_origins=["http://localhost:3000"],
    )
    return app


def _create_authenticated_client(
    db: Session,
    app: FastAPI,
    *,
    role_grants: list[tuple[RoleCode, ScopeType, UUID | None]],
    email: str | None = None,
    account_status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[TestClient, dict[str, str], UUID]:
    """Helper creating user, granting roles, issuing Android session, returning (client, auth_headers, user_id)."""
    clean_email = email or f"user-{uuid4().hex[:12]}@unitecare.org"
    id_svc = IdentityService(db)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        clean_email,
        status=account_status,
        is_verified=True,
    )

    for role_code, scope_type, scope_id in role_grants:
        id_svc.grant_role(user.id, role_code, scope_type, scope_id=scope_id)

    db.flush()

    principal = id_svc.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier=identifier,
    )

    sink = TestingTokenSink()
    session_service = SessionService(db)
    session_service.issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    db.commit()
    sink.publish_after_commit()

    raw_token = sink.published_token
    assert raw_token is not None

    headers = {"Authorization": f"Bearer {raw_token}"}
    client = TestClient(app)
    return client, headers, user.id


def test_unauthenticated_requests_fail_with_401(api_app: FastAPI) -> None:
    """Accessing protected endpoints without credentials returns HTTP 401."""
    client = TestClient(api_app)

    r1 = client.get("/api/v1/organizations/me")
    assert r1.status_code == status.HTTP_401_UNAUTHORIZED

    r2 = client.get(f"/api/v1/organizations/{uuid4()}")
    assert r2.status_code == status.HTTP_401_UNAUTHORIZED

    r3 = client.get("/api/v1/branches")
    assert r3.status_code == status.HTTP_401_UNAUTHORIZED


def test_get_my_organization(api_db: Session, api_app: FastAPI) -> None:
    """GET /api/v1/organizations/me returns caller's organization."""
    # Seed an organization
    org = Organization(
        name="Direct Relief International",
        slug="direct-relief",
        category=OrganizationCategory.DISASTER_RELIEF.value,
        city="Santa Barbara",
        country_code="US",
    )
    api_db.add(org)
    api_db.commit()

    # User with NGO_HQ_ADMIN role on this org
    client, headers, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )

    resp = client.get("/api/v1/organizations/me", headers=headers)
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()
    assert data["id"] == str(org.id)
    assert data["name"] == "Direct Relief International"
    assert data["slug"] == "direct-relief"


def test_cross_tenant_isolation_denies_access(
    api_db: Session, api_app: FastAPI
) -> None:
    """User of Org A cannot access or modify Org B's organization or branch data (HTTP 403)."""
    # Seed Org A and Org B
    org_a = Organization(name="Organization Alpha", slug="org-alpha")
    org_b = Organization(name="Organization Beta", slug="org-beta")
    api_db.add_all([org_a, org_b])
    api_db.commit()

    branch_b = OrganizationBranch(
        organization_id=org_b.id,
        name="Branch Beta 1",
        branch_code="BR-BETA-01",
    )
    api_db.add(branch_b)
    api_db.commit()

    # Authenticate as Org A Administrator
    client, headers, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_a.id)],
    )

    # 1. Attempt to read Org B profile -> 403 Forbidden
    r_get_org = client.get(f"/api/v1/organizations/{org_b.id}", headers=headers)
    assert r_get_org.status_code == status.HTTP_403_FORBIDDEN

    # 2. Attempt to update Org B profile -> 403 Forbidden
    r_patch_org = client.patch(
        f"/api/v1/organizations/{org_b.id}",
        json={"display_name": "Hacked Name"},
        headers=headers,
    )
    assert r_patch_org.status_code == status.HTTP_403_FORBIDDEN

    # 3. Attempt to list Org B branches -> 403 Forbidden
    r_list_branches = client.get(
        f"/api/v1/organizations/{org_b.id}/branches", headers=headers
    )
    assert r_list_branches.status_code == status.HTTP_403_FORBIDDEN

    # 4. Attempt to create branch in Org B -> 403 Forbidden
    r_create_branch = client.post(
        f"/api/v1/organizations/{org_b.id}/branches",
        json={"name": "Rogue Branch", "branch_code": "BR-ROGUE"},
        headers=headers,
    )
    assert r_create_branch.status_code == status.HTTP_403_FORBIDDEN

    # 5. Attempt to read Org B branch -> 403 Forbidden
    r_get_branch = client.get(f"/api/v1/branches/{branch_b.id}", headers=headers)
    assert r_get_branch.status_code == status.HTTP_403_FORBIDDEN

    # 6. Attempt to update Org B branch -> 403 Forbidden
    r_patch_branch = client.patch(
        f"/api/v1/branches/{branch_b.id}",
        json={"name": "Malicious Update"},
        headers=headers,
    )
    assert r_patch_branch.status_code == status.HTTP_403_FORBIDDEN


def test_update_organization_profile_permitted_fields(
    api_db: Session, api_app: FastAPI
) -> None:
    """Permitted fields are updated; protected verification/registration fields cannot be altered."""
    org = Organization(
        name="Original Legal Name",
        slug="original-org",
        registration_number="REG-PROTECTED-123",
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="initial@org.com",
    )
    api_db.add(org)
    api_db.commit()

    client, headers, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )

    valid_payload = {
        "display_name": "Friendly Display Name",
        "contact_email": "updated@org.com",
        "contact_phone": "+14155554321",
        "city": "Kolkata",
        "country_code": "IN",
    }

    resp = client.patch(
        f"/api/v1/organizations/{org.id}", json=valid_payload, headers=headers
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    # Permitted fields are updated
    assert data["display_name"] == "Friendly Display Name"
    assert data["contact_email"] == "updated@org.com"
    assert data["contact_phone"] == "+14155554321"
    assert data["city"] == "Kolkata"
    assert data["country_code"] == "IN"

    # Protected legal fields remain strictly intact
    assert data["registration_number"] == "REG-PROTECTED-123"
    assert data["verification_status"] == VerificationStatus.VERIFIED.value
    assert data["status"] == OrganizationStatus.ACTIVE.value

    # Attempting to forge protected fields is rejected with 422 (extra='forbid')
    forged_resp = client.patch(
        f"/api/v1/organizations/{org.id}",
        json={"registration_number": "FORGED-REG-999"},
        headers=headers,
    )
    assert forged_resp.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_create_and_list_branches_workflow(api_db: Session, api_app: FastAPI) -> None:
    """Full workflow: create branch, list branches with filtering, prevent duplicate codes."""
    org = Organization(name="ActionAid", slug="actionaid")
    api_db.add(org)
    api_db.commit()

    client, headers, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )

    # 1. Create first branch
    create_payload = {
        "name": "Kolkata Hub",
        "branch_code": "BR-KOL-01",
        "is_headquarters": True,
        "operational_status": "active",
        "city": "Kolkata",
        "country_code": "IN",
    }
    r_create = client.post(
        f"/api/v1/organizations/{org.id}/branches",
        json=create_payload,
        headers=headers,
    )
    assert r_create.status_code == status.HTTP_201_CREATED
    b1_data = r_create.json()
    assert b1_data["branch_code"] == "BR-KOL-01"
    assert b1_data["is_headquarters"] is True

    # 2. Duplicate branch code returns 409 Conflict
    r_dup = client.post(
        f"/api/v1/organizations/{org.id}/branches",
        json=create_payload,
        headers=headers,
    )
    assert r_dup.status_code == status.HTTP_409_CONFLICT
    assert "already exists" in r_dup.json()["detail"]

    # 3. Create second branch (standby)
    client.post(
        f"/api/v1/organizations/{org.id}/branches",
        json={
            "name": "Howrah Field Office",
            "branch_code": "BR-HOW-01",
            "is_headquarters": False,
            "operational_status": "standby",
            "city": "Howrah",
        },
        headers=headers,
    )

    # 4. List branches via organization endpoint
    r_list = client.get(f"/api/v1/organizations/{org.id}/branches", headers=headers)
    assert r_list.status_code == status.HTTP_200_OK
    list_data = r_list.json()
    assert list_data["total"] == 2
    assert len(list_data["items"]) == 2

    # 5. List branches with filter
    r_filter = client.get(
        f"/api/v1/organizations/{org.id}/branches?operational_status=standby",
        headers=headers,
    )
    assert r_filter.status_code == status.HTTP_200_OK
    assert r_filter.json()["total"] == 1
    assert r_filter.json()["items"][0]["branch_code"] == "BR-HOW-01"


def test_branch_admin_restricted_to_assigned_branch(
    api_db: Session, api_app: FastAPI
) -> None:
    """Branch Admin can read parent org and assigned branch, but cannot update org or sibling branch."""
    org = Organization(name="Oxfam India", slug="oxfam-india")
    api_db.add(org)
    api_db.commit()

    b_assigned = OrganizationBranch(
        organization_id=org.id,
        name="Assigned Branch",
        branch_code="BR-ASSIGNED",
    )
    b_sibling = OrganizationBranch(
        organization_id=org.id,
        name="Sibling Branch",
        branch_code="BR-SIBLING",
    )
    api_db.add_all([b_assigned, b_sibling])
    api_db.commit()

    # Authenticate as Branch Admin for b_assigned ONLY
    client, headers, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_assigned.id)],
    )

    # 1. Read assigned branch -> 200 OK
    r_assigned = client.get(f"/api/v1/branches/{b_assigned.id}", headers=headers)
    assert r_assigned.status_code == status.HTTP_200_OK
    assert r_assigned.json()["name"] == "Assigned Branch"

    # 2. Update assigned branch -> 200 OK
    r_update_assigned = client.patch(
        f"/api/v1/branches/{b_assigned.id}",
        json={"contact_phone": "+919876543210"},
        headers=headers,
    )
    assert r_update_assigned.status_code == status.HTTP_200_OK
    assert r_update_assigned.json()["contact_phone"] == "+919876543210"

    # 3. Status transition governance: Branch admin CANNOT set temporarily_closed (403)
    r_temp_closed = client.patch(
        f"/api/v1/branches/{b_assigned.id}/status",
        json={"operational_status": "temporarily_closed"},
        headers=headers,
    )
    assert r_temp_closed.status_code == status.HTTP_403_FORBIDDEN

    # Branch admin CAN place active branch on standby (200 OK)
    r_standby = client.patch(
        f"/api/v1/branches/{b_assigned.id}/status",
        json={"operational_status": "standby"},
        headers=headers,
    )
    assert r_standby.status_code == status.HTTP_200_OK
    assert r_standby.json()["operational_status"] == "standby"

    # Branch admin CANNOT self-reactivate standby branch to active (403)
    r_reactivate = client.patch(
        f"/api/v1/branches/{b_assigned.id}/status",
        json={"operational_status": "active"},
        headers=headers,
    )
    assert r_reactivate.status_code == status.HTTP_403_FORBIDDEN

    # 4. Attempt to read sibling branch -> 403 Forbidden
    r_sibling = client.get(f"/api/v1/branches/{b_sibling.id}", headers=headers)
    assert r_sibling.status_code == status.HTTP_403_FORBIDDEN

    # 5. Attempt to update sibling branch -> 403 Forbidden
    r_update_sibling = client.patch(
        f"/api/v1/branches/{b_sibling.id}",
        json={"name": "Hacked"},
        headers=headers,
    )
    assert r_update_sibling.status_code == status.HTTP_403_FORBIDDEN

    # 6. Attempt to update organization profile -> 403 Forbidden
    r_update_org = client.patch(
        f"/api/v1/organizations/{org.id}",
        json={"display_name": "Branch Admin Cannot Change This"},
        headers=headers,
    )
    assert r_update_org.status_code == status.HTTP_403_FORBIDDEN


def test_sensitive_legal_fields_role_aware_exposure(
    api_db: Session, api_app: FastAPI
) -> None:
    """Verify role-aware data exposure: legal/tax identifiers are sanitized for Branch Admins and inaccessible to volunteers."""
    from datetime import date

    org = Organization(
        name="Sensitive NGO",
        slug="sensitive-ngo",
        registration_number="REG-LEGAL-777",
        tax_identifier="TAX-PRIV-888",
        registration_date=date(2021, 5, 12),
    )
    unrelated_org = Organization(name="Other NGO", slug="other-ngo")
    api_db.add_all([org, unrelated_org])
    api_db.commit()

    branch = OrganizationBranch(
        organization_id=org.id,
        name="Operational Unit",
        branch_code="OU-01",
        is_headquarters=True,
    )
    api_db.add(branch)
    api_db.commit()

    # 1. Platform Admin -> Sees full legal information
    c_plat, h_plat, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)],
    )
    r_plat = c_plat.get(f"/api/v1/organizations/{org.id}", headers=h_plat)
    assert r_plat.status_code == status.HTTP_200_OK
    assert r_plat.json()["registration_number"] == "REG-LEGAL-777"
    assert r_plat.json()["tax_identifier"] == "TAX-PRIV-888"

    # 2. NGO Owner -> Sees full legal information
    c_owner, h_owner, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org.id)],
    )
    r_owner = c_owner.get(f"/api/v1/organizations/{org.id}", headers=h_owner)
    assert r_owner.status_code == status.HTTP_200_OK
    assert r_owner.json()["registration_number"] == "REG-LEGAL-777"
    assert r_owner.json()["tax_identifier"] == "TAX-PRIV-888"

    # 3. NGO HQ Admin -> Sees full legal information via /organizations/{id} and /organizations/me
    c_hq, h_hq, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )
    r_hq_profile = c_hq.get(f"/api/v1/organizations/{org.id}", headers=h_hq)
    assert r_hq_profile.status_code == status.HTTP_200_OK
    assert r_hq_profile.json()["registration_number"] == "REG-LEGAL-777"
    assert r_hq_profile.json()["tax_identifier"] == "TAX-PRIV-888"

    r_hq_me = c_hq.get("/api/v1/organizations/me", headers=h_hq)
    assert r_hq_me.status_code == status.HTTP_200_OK
    assert r_hq_me.json()["registration_number"] == "REG-LEGAL-777"

    # 4. Branch Admin -> Permitted to view parent organization context, but sensitive fields are SANITIZED
    c_branch, h_branch, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, branch.id)],
    )
    r_branch_profile = c_branch.get(f"/api/v1/organizations/{org.id}", headers=h_branch)
    assert r_branch_profile.status_code == status.HTTP_200_OK
    assert r_branch_profile.json()["registration_number"] is None
    assert r_branch_profile.json()["tax_identifier"] is None
    assert r_branch_profile.json()["registration_date"] is None
    assert r_branch_profile.json()["verified_at"] is None
    assert r_branch_profile.json()["name"] == "Sensitive NGO"

    r_branch_me = c_branch.get("/api/v1/organizations/me", headers=h_branch)
    assert r_branch_me.status_code == status.HTTP_200_OK
    assert r_branch_me.json()["registration_number"] is None
    assert r_branch_me.json()["tax_identifier"] is None

    # Summary endpoint sanitizes sub-organization for branch admin as well
    r_branch_sum = c_branch.get(
        f"/api/v1/organizations/{org.id}/summary", headers=h_branch
    )
    assert r_branch_sum.status_code == status.HTTP_200_OK
    assert r_branch_sum.json()["organization"]["registration_number"] is None

    # 5. Volunteer with organization-scoped grant -> Blocked from administrative /me and organization endpoints
    c_vol_org, h_vol_org, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org.id)],
    )
    r_vol_org_me = c_vol_org.get("/api/v1/organizations/me", headers=h_vol_org)
    assert r_vol_org_me.status_code == status.HTTP_403_FORBIDDEN

    r_vol_org_view = c_vol_org.get(f"/api/v1/organizations/{org.id}", headers=h_vol_org)
    assert r_vol_org_view.status_code == status.HTTP_403_FORBIDDEN

    # 6. Volunteer with branch-scoped grant -> Blocked from administrative endpoints
    c_vol_br, h_vol_br, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.VOLUNTEER, ScopeType.BRANCH, branch.id)],
    )
    r_vol_br_me = c_vol_br.get("/api/v1/organizations/me", headers=h_vol_br)
    assert r_vol_br_me.status_code == status.HTTP_403_FORBIDDEN

    # 7. Unrelated Organization Admin -> 403 Forbidden
    c_unrelated, h_unrelated, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, unrelated_org.id)],
    )
    r_unrelated = c_unrelated.get(
        f"/api/v1/organizations/{org.id}", headers=h_unrelated
    )
    assert r_unrelated.status_code == status.HTTP_403_FORBIDDEN


def test_branch_admin_field_level_authorization_blocks_code_and_hq(
    api_db: Session, api_app: FastAPI
) -> None:
    """Branch admin cannot modify branch_code or is_headquarters via PATCH /branches/{id}."""
    org = Organization(name="Structural Test Org", slug="struct-org")
    api_db.add(org)
    api_db.commit()

    branch = OrganizationBranch(
        organization_id=org.id,
        name="Branch Admin Office",
        branch_code="BR-AUTH-01",
        is_headquarters=False,
    )
    api_db.add(branch)
    api_db.commit()

    c_branch, h_branch, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, branch.id)],
    )

    # 1. Attempt to escalate and claim headquarters designation -> 403 Forbidden
    r_hq_escalate = c_branch.patch(
        f"/api/v1/branches/{branch.id}",
        json={"is_headquarters": True},
        headers=h_branch,
    )
    assert r_hq_escalate.status_code == status.HTTP_403_FORBIDDEN
    assert (
        "not permitted to modify branch codes or headquarters"
        in r_hq_escalate.json()["detail"]
    )

    # 2. Attempt to alter branch_code -> 403 Forbidden
    r_code_change = c_branch.patch(
        f"/api/v1/branches/{branch.id}",
        json={"branch_code": "BR-ROGUE-99"},
        headers=h_branch,
    )
    assert r_code_change.status_code == status.HTTP_403_FORBIDDEN

    # 3. Legitimate operational profile update -> 200 OK
    r_valid_op = c_branch.patch(
        f"/api/v1/branches/{branch.id}",
        json={"city": "Kolkata", "contact_phone": "+919830000000"},
        headers=h_branch,
    )
    assert r_valid_op.status_code == status.HTTP_200_OK
    assert r_valid_op.json()["city"] == "Kolkata"

    # 4. Attempt to pass immutable organization_id -> 422 Unprocessable Content (extra='forbid')
    r_org_change = c_branch.patch(
        f"/api/v1/branches/{branch.id}",
        json={"organization_id": str(uuid4())},
        headers=h_branch,
    )
    assert r_org_change.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # 5. NGO HQ Admin permitted to modify branch_code and headquarters
    c_hq, h_hq, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )
    r_hq_update = c_hq.patch(
        f"/api/v1/branches/{branch.id}",
        json={"branch_code": "BR-AUTH-02", "is_headquarters": True},
        headers=h_hq,
    )
    assert r_hq_update.status_code == status.HTTP_200_OK
    assert r_hq_update.json()["branch_code"] == "BR-AUTH-02"
    assert r_hq_update.json()["is_headquarters"] is True


def test_legal_name_immutable_and_extra_forbid(
    api_db: Session, api_app: FastAPI
) -> None:
    """Routine operational updates forbid altering legal name or sending unlisted fields."""
    org = Organization(name="Immutable Legal Name", slug="immutable-legal-org")
    api_db.add(org)
    api_db.commit()

    c_hq, h_hq, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )

    # 1. Attempting to change legal name 'name' returns 422 Unprocessable Content (extra='forbid')
    r_legal_name = c_hq.patch(
        f"/api/v1/organizations/{org.id}",
        json={"name": "Altered Legal Name"},
        headers=h_hq,
    )
    assert r_legal_name.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # 2. Updating display_name is permitted -> 200 OK
    r_display = c_hq.patch(
        f"/api/v1/organizations/{org.id}",
        json={"display_name": "Friendly Public Name"},
        headers=h_hq,
    )
    assert r_display.status_code == status.HTTP_200_OK
    assert r_display.json()["display_name"] == "Friendly Public Name"
    # Legal name remains completely untouched
    assert r_display.json()["name"] == "Immutable Legal Name"


def test_validation_errors_return_422(api_db: Session, api_app: FastAPI) -> None:
    """Invalid payload formats (e.g. invalid country code or email) return HTTP 422."""
    org = Organization(name="Test Org", slug="test-org")
    api_db.add(org)
    api_db.commit()

    client, headers, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )

    # Invalid email format
    r1 = client.patch(
        f"/api/v1/organizations/{org.id}",
        json={"contact_email": "not-an-email"},
        headers=headers,
    )
    assert r1.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # Invalid country code (not 2 chars)
    r2 = client.patch(
        f"/api/v1/organizations/{org.id}",
        json={"country_code": "INDIA"},
        headers=headers,
    )
    assert r2.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    # Invalid branch code (contains spaces)
    r3 = client.post(
        f"/api/v1/organizations/{org.id}/branches",
        json={"name": "Invalid Branch", "branch_code": "INVALID CODE WITH SPACES"},
        headers=headers,
    )
    assert r3.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY


def test_branch_directory_authorization_and_isolation(
    api_db: Session, api_app: FastAPI
) -> None:
    """Validate branch directory isolation, pagination totals, and multi-branch grant support."""
    org_alpha = Organization(
        name="Alpha Relief",
        slug="alpha-relief",
        registration_number="ALPHA-REG-101",
    )
    org_beta = Organization(
        name="Beta Medical",
        slug="beta-medical",
        registration_number="BETA-REG-202",
    )
    api_db.add_all([org_alpha, org_beta])
    api_db.commit()

    # Org Alpha has HQ, Branch 1, Branch 2
    b_hq = OrganizationBranch(
        organization_id=org_alpha.id,
        name="Alpha HQ Branch",
        branch_code="ALPHA-HQ",
        is_headquarters=True,
    )
    b_alpha1 = OrganizationBranch(
        organization_id=org_alpha.id,
        name="Alpha Branch One",
        branch_code="ALPHA-BR-1",
        is_headquarters=False,
    )
    b_alpha2 = OrganizationBranch(
        organization_id=org_alpha.id,
        name="Alpha Branch Two",
        branch_code="ALPHA-BR-2",
        is_headquarters=False,
    )
    # Org Beta has one branch
    b_beta = OrganizationBranch(
        organization_id=org_beta.id,
        name="Beta Branch One",
        branch_code="BETA-BR-1",
        is_headquarters=False,
    )
    api_db.add_all([b_hq, b_alpha1, b_alpha2, b_beta])
    api_db.commit()

    # 1. Single Branch Admin assigned only to Alpha Branch One
    c_single, h_single, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_alpha1.id)],
    )

    # 1a. Can list assigned branch
    r_single = c_single.get(
        f"/api/v1/organizations/{org_alpha.id}/branches", headers=h_single
    )
    assert r_single.status_code == status.HTTP_200_OK
    data_single = r_single.json()
    assert len(data_single["items"]) == 1
    assert data_single["items"][0]["id"] == str(b_alpha1.id)
    assert data_single["items"][0]["branch_code"] == "ALPHA-BR-1"

    # 1b. Total is strictly 1 (cannot infer sibling branch count through total)
    assert data_single["total"] == 1

    # 1c. Sibling branches (ALPHA-HQ, ALPHA-BR-2) do not appear in list
    item_codes = [b["branch_code"] for b in data_single["items"]]
    assert "ALPHA-HQ" not in item_codes
    assert "ALPHA-BR-2" not in item_codes

    # 1d. Cannot access Org Beta branches (403 Forbidden)
    r_beta_access = c_single.get(
        f"/api/v1/organizations/{org_beta.id}/branches", headers=h_single
    )
    assert r_beta_access.status_code == status.HTTP_403_FORBIDDEN

    # 1e. Can read sanitized parent organization profile
    r_org_profile = c_single.get(
        f"/api/v1/organizations/{org_alpha.id}", headers=h_single
    )
    assert r_org_profile.status_code == status.HTTP_200_OK
    assert r_org_profile.json()["registration_number"] is None

    # 2. Multi-Branch Admin assigned to both Branch One and Branch Two in Org Alpha
    c_multi, h_multi, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[
            (RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_alpha1.id),
            (RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_alpha2.id),
        ],
    )
    r_multi = c_multi.get(
        f"/api/v1/organizations/{org_alpha.id}/branches", headers=h_multi
    )
    assert r_multi.status_code == status.HTTP_200_OK
    data_multi = r_multi.json()
    assert len(data_multi["items"]) == 2
    assert data_multi["total"] == 2
    multi_codes = {b["branch_code"] for b in data_multi["items"]}
    assert multi_codes == {"ALPHA-BR-1", "ALPHA-BR-2"}
    assert "ALPHA-HQ" not in multi_codes

    # 3. Volunteer role: No organizational branch directory access
    c_vol, h_vol, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org_alpha.id)],
    )
    r_vol = c_vol.get(f"/api/v1/organizations/{org_alpha.id}/branches", headers=h_vol)
    assert r_vol.status_code == status.HTTP_403_FORBIDDEN

    # 4. NGO HQ Admin: Can view all branches and full total
    c_hq, h_hq, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_alpha.id)],
    )
    r_hq = c_hq.get(f"/api/v1/organizations/{org_alpha.id}/branches", headers=h_hq)
    assert r_hq.status_code == status.HTTP_200_OK
    data_hq = r_hq.json()
    assert len(data_hq["items"]) == 3
    assert data_hq["total"] == 3


def test_organization_summary_scope_and_metrics_isolation(
    api_db: Session, api_app: FastAPI
) -> None:
    """Validate organization summary scope: HQ gets full aggregate, branch admin gets branch-limited metrics."""
    org = Organization(
        name="Global Hope NGO",
        slug="global-hope-ngo",
        registration_number="REG-HOPE-999",
        city="Kolkata",
        address_line1="Park Street",
    )
    other_org = Organization(
        name="Other NGO",
        slug="other-ngo",
    )
    api_db.add_all([org, other_org])
    api_db.commit()

    # Org has 1 active HQ, 1 active branch, 1 standby branch, 1 temporarily closed branch (total = 4)
    b_hq = OrganizationBranch(
        organization_id=org.id,
        name="Hope HQ",
        branch_code="HOPE-HQ",
        is_headquarters=True,
        operational_status="active",
        city="Kolkata",
    )
    b_active = OrganizationBranch(
        organization_id=org.id,
        name="Hope Field Office",
        branch_code="HOPE-FLD",
        is_headquarters=False,
        operational_status="active",
    )
    b_standby = OrganizationBranch(
        organization_id=org.id,
        name="Hope Standby Depot",
        branch_code="HOPE-DEP",
        is_headquarters=False,
        operational_status="standby",
    )
    b_closed = OrganizationBranch(
        organization_id=org.id,
        name="Hope Closed Site",
        branch_code="HOPE-CLS",
        is_headquarters=False,
        operational_status="temporarily_closed",
    )
    api_db.add_all([b_hq, b_active, b_standby, b_closed])
    api_db.commit()

    # 1. Platform Admin gets full organizational summary
    c_plat, h_plat, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)],
    )
    r_plat = c_plat.get(f"/api/v1/organizations/{org.id}/summary", headers=h_plat)
    assert r_plat.status_code == status.HTTP_200_OK
    d_plat = r_plat.json()
    assert d_plat["branch_counts"]["total"] == 4
    assert d_plat["branch_counts"]["active"] == 2
    assert d_plat["branch_counts"]["standby"] == 1
    assert d_plat["branch_counts"]["temporarily_closed"] == 1
    assert d_plat["has_headquarters"] is True
    assert d_plat["headquarters_city"] == "Kolkata"
    assert d_plat["organization"]["registration_number"] == "REG-HOPE-999"

    # 2. NGO HQ Admin gets full organizational summary
    c_hq, h_hq, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )
    r_hq = c_hq.get(f"/api/v1/organizations/{org.id}/summary", headers=h_hq)
    assert r_hq.status_code == status.HTTP_200_OK
    d_hq = r_hq.json()
    assert d_hq["branch_counts"]["total"] == 4
    assert d_hq["branch_counts"]["active"] == 2
    assert d_hq["branch_counts"]["standby"] == 1
    assert d_hq["branch_counts"]["temporarily_closed"] == 1
    assert d_hq["has_headquarters"] is True
    assert d_hq["organization"]["registration_number"] == "REG-HOPE-999"

    # 3. Branch Admin assigned ONLY to b_standby
    c_branch, h_branch, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_standby.id)],
    )
    r_branch = c_branch.get(f"/api/v1/organizations/{org.id}/summary", headers=h_branch)
    assert r_branch.status_code == status.HTTP_200_OK
    d_branch = r_branch.json()
    # Branch counts strictly reflect only the assigned branch
    assert d_branch["branch_counts"]["total"] == 1
    assert d_branch["branch_counts"]["active"] == 0
    assert d_branch["branch_counts"]["standby"] == 1
    assert d_branch["branch_counts"]["temporarily_closed"] == 0
    # Headquarters status is scoped: since assigned branch is not HQ, has_headquarters is False
    assert d_branch["has_headquarters"] is False
    # Parent organization profile is sanitized
    assert d_branch["organization"]["registration_number"] is None

    # 4. Cross-organization Admin: Denied
    c_cross, h_cross, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, other_org.id)],
    )
    r_cross = c_cross.get(f"/api/v1/organizations/{org.id}/summary", headers=h_cross)
    assert r_cross.status_code == status.HTTP_403_FORBIDDEN

    # 5. Volunteer: Denied
    c_vol, h_vol, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org.id)],
    )
    r_vol = c_vol.get(f"/api/v1/organizations/{org.id}/summary", headers=h_vol)
    assert r_vol.status_code == status.HTTP_403_FORBIDDEN


def test_branch_status_transition_matrix_governance(
    api_db: Session, api_app: FastAPI
) -> None:
    """Validate role-based status transition rules, standby action, and WP6-D boundaries."""
    org = Organization(name="Relief Society", slug="relief-soc")
    api_db.add(org)
    api_db.commit()

    b1 = OrganizationBranch(
        organization_id=org.id,
        name="Branch Active",
        branch_code="REL-ACT-1",
        operational_status="active",
    )
    b_sibling = OrganizationBranch(
        organization_id=org.id,
        name="Branch Sibling",
        branch_code="REL-SIB-1",
        operational_status="active",
    )
    api_db.add_all([b1, b_sibling])
    api_db.commit()

    # 1. Branch Admin for b1
    c_branch, h_branch, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b1.id)],
    )

    # Branch admin placing active branch on standby: allowed (200 OK)
    r_standby = c_branch.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "standby"},
        headers=h_branch,
    )
    assert r_standby.status_code == status.HTTP_200_OK
    assert r_standby.json()["operational_status"] == "standby"

    # Branch admin reactivating branch: blocked (403 Forbidden)
    r_reactivate = c_branch.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "active"},
        headers=h_branch,
    )
    assert r_reactivate.status_code == status.HTTP_403_FORBIDDEN

    # Branch admin setting temporarily closed: blocked (403 Forbidden)
    r_close = c_branch.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "temporarily_closed"},
        headers=h_branch,
    )
    assert r_close.status_code == status.HTTP_403_FORBIDDEN

    # Branch admin deactivating branch (inactive): blocked (403 Forbidden)
    r_deact = c_branch.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "inactive"},
        headers=h_branch,
    )
    assert r_deact.status_code == status.HTTP_403_FORBIDDEN

    # Branch admin altering status of sibling branch: blocked (403 Forbidden)
    r_sib = c_branch.patch(
        f"/api/v1/branches/{b_sibling.id}/status",
        json={"operational_status": "standby"},
        headers=h_branch,
    )
    assert r_sib.status_code == status.HTTP_403_FORBIDDEN

    # 2. NGO HQ Admin
    c_hq, h_hq, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org.id)],
    )

    # HQ reactivates standby branch: allowed (200 OK)
    r_hq_react = c_hq.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "active"},
        headers=h_hq,
    )
    assert r_hq_react.status_code == status.HTTP_200_OK
    assert r_hq_react.json()["operational_status"] == "active"

    # HQ transitions to temporarily closed: allowed (200 OK)
    r_hq_temp = c_hq.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "temporarily_closed"},
        headers=h_hq,
    )
    assert r_hq_temp.status_code == status.HTTP_200_OK
    assert r_hq_temp.json()["operational_status"] == "temporarily_closed"

    # HQ reactivates from temporarily closed: allowed (200 OK)
    r_hq_react2 = c_hq.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "active"},
        headers=h_hq,
    )
    assert r_hq_react2.status_code == status.HTTP_200_OK

    # HQ directly deactivating to inactive: blocked (403 Forbidden, reserved for WP6-D)
    r_hq_inact = c_hq.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "inactive"},
        headers=h_hq,
    )
    assert r_hq_inact.status_code == status.HTTP_403_FORBIDDEN

    # 3. Platform Admin can transition to inactive
    c_plat, h_plat, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)],
    )
    r_plat_inact = c_plat.patch(
        f"/api/v1/branches/{b1.id}/status",
        json={"operational_status": "inactive"},
        headers=h_plat,
    )
    assert r_plat_inact.status_code == status.HTTP_200_OK
    assert r_plat_inact.json()["operational_status"] == "inactive"


def test_server_computed_ui_capabilities_matrix(
    api_db: Session, api_app: FastAPI
) -> None:
    """Validate server-computed UI capabilities across the full 7-scenario matrix and enforce direct API rejection."""
    # Setup test organizations:
    # 1. Org Alpha with legal registration_number
    org_with_reg = Organization(
        name="Reg Corp NGO",
        slug="reg-corp-ngo",
        registration_number="REG-ALPHA-1234",
    )
    # 2. Org Beta with registration_number = None (e.g. pending paperwork)
    org_without_reg = Organization(
        name="Pending Reg NGO",
        slug="pending-reg-ngo",
        registration_number=None,
    )
    api_db.add_all([org_with_reg, org_without_reg])
    api_db.commit()

    b_with_reg = OrganizationBranch(
        organization_id=org_with_reg.id,
        name="Reg Branch",
        branch_code="REG-BR-1",
        operational_status="active",
    )
    b_without_reg = OrganizationBranch(
        organization_id=org_without_reg.id,
        name="Pending Branch",
        branch_code="PEND-BR-1",
        operational_status="active",
    )
    b_without_reg_sibling = OrganizationBranch(
        organization_id=org_without_reg.id,
        name="Pending Sibling Branch",
        branch_code="PEND-BR-2",
        operational_status="active",
    )
    api_db.add_all([b_with_reg, b_without_reg, b_without_reg_sibling])
    api_db.commit()

    # =========================================================================
    # SCENARIO 1: HQ Admin with registration_number populated
    # =========================================================================
    c_hq1, h_hq1, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_with_reg.id)],
    )
    r_org1 = c_hq1.get(f"/api/v1/organizations/{org_with_reg.id}", headers=h_hq1)
    assert r_org1.status_code == status.HTTP_200_OK
    caps_org1 = r_org1.json()["capabilities"]
    assert caps_org1["can_view_branches"] is True
    assert caps_org1["can_create_branches"] is True
    assert caps_org1["can_update_profile"] is True
    assert caps_org1["can_view_full_summary"] is True

    # Dedicated capabilities endpoint
    r_org1_caps = c_hq1.get(
        f"/api/v1/organizations/{org_with_reg.id}/capabilities", headers=h_hq1
    )
    assert r_org1_caps.status_code == status.HTTP_200_OK
    assert r_org1_caps.json() == caps_org1

    r_br1 = c_hq1.get(f"/api/v1/branches/{b_with_reg.id}", headers=h_hq1)
    assert r_br1.status_code == status.HTTP_200_OK
    caps_br1 = r_br1.json()["capabilities"]
    assert caps_br1["can_update"] is True
    assert caps_br1["can_manage_structural_fields"] is True
    assert "standby" in caps_br1["allowed_status_transitions"]
    assert "temporarily_closed" in caps_br1["allowed_status_transitions"]

    # =========================================================================
    # SCENARIO 2: HQ Admin whose organization does NOT yet have registration_number
    # Proves permission is NOT inferred from registration_number!
    # =========================================================================
    c_hq2, h_hq2, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[
            (RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_without_reg.id)
        ],
    )
    r_org2 = c_hq2.get(f"/api/v1/organizations/{org_without_reg.id}", headers=h_hq2)
    assert r_org2.status_code == status.HTTP_200_OK
    assert r_org2.json()["registration_number"] is None
    caps_org2 = r_org2.json()["capabilities"]
    assert caps_org2["can_view_branches"] is True
    assert caps_org2["can_create_branches"] is True
    assert caps_org2["can_update_profile"] is True
    assert caps_org2["can_view_full_summary"] is True

    r_br2 = c_hq2.get(f"/api/v1/branches/{b_without_reg.id}", headers=h_hq2)
    assert r_br2.status_code == status.HTTP_200_OK
    caps_br2 = r_br2.json()["capabilities"]
    assert caps_br2["can_update"] is True
    assert caps_br2["can_manage_structural_fields"] is True
    assert "standby" in caps_br2["allowed_status_transitions"]
    assert "temporarily_closed" in caps_br2["allowed_status_transitions"]

    # =========================================================================
    # SCENARIO 3: Branch Admin reading parent organization (sanitized profile)
    # =========================================================================
    c_br_admin, h_br_admin, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_without_reg.id)],
    )
    r_org_sanitized = c_br_admin.get(
        f"/api/v1/organizations/{org_without_reg.id}", headers=h_br_admin
    )
    assert r_org_sanitized.status_code == status.HTTP_200_OK
    caps_sanitized = r_org_sanitized.json()["capabilities"]
    assert caps_sanitized["can_view_branches"] is True
    assert caps_sanitized["can_create_branches"] is False
    assert caps_sanitized["can_update_profile"] is False
    assert caps_sanitized["can_view_full_summary"] is False

    # =========================================================================
    # SCENARIO 4: Branch Admin on assigned branch vs sibling branch
    # =========================================================================
    # On assigned branch:
    r_br_assigned = c_br_admin.get(
        f"/api/v1/branches/{b_without_reg.id}", headers=h_br_admin
    )
    assert r_br_assigned.status_code == status.HTTP_200_OK
    caps_assigned = r_br_assigned.json()["capabilities"]
    assert caps_assigned["can_update"] is True
    assert caps_assigned["can_manage_structural_fields"] is False
    assert caps_assigned["allowed_status_transitions"] == ["standby"]

    # Dedicated branch capabilities endpoint
    r_br_caps_ep = c_br_admin.get(
        f"/api/v1/branches/{b_without_reg.id}/capabilities", headers=h_br_admin
    )
    assert r_br_caps_ep.status_code == status.HTTP_200_OK
    assert r_br_caps_ep.json() == caps_assigned

    # On sibling branch: branch admin is strictly forbidden from viewing details or capabilities
    r_br_sibling = c_br_admin.get(
        f"/api/v1/branches/{b_without_reg_sibling.id}", headers=h_br_admin
    )
    assert r_br_sibling.status_code == status.HTTP_403_FORBIDDEN

    r_br_sibling_caps = c_br_admin.get(
        f"/api/v1/branches/{b_without_reg_sibling.id}/capabilities",
        headers=h_br_admin,
    )
    assert r_br_sibling_caps.status_code == status.HTTP_403_FORBIDDEN

    # =========================================================================
    # SCENARIO 5: Platform Admin
    # =========================================================================
    c_plat, h_plat, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)],
    )
    r_org_plat = c_plat.get(
        f"/api/v1/organizations/{org_without_reg.id}", headers=h_plat
    )
    assert r_org_plat.status_code == status.HTTP_200_OK
    caps_plat_org = r_org_plat.json()["capabilities"]
    assert caps_plat_org["can_view_branches"] is True
    assert caps_plat_org["can_create_branches"] is True
    assert caps_plat_org["can_update_profile"] is True
    assert caps_plat_org["can_view_full_summary"] is True

    r_br_plat = c_plat.get(f"/api/v1/branches/{b_without_reg.id}", headers=h_plat)
    assert r_br_plat.status_code == status.HTTP_200_OK
    caps_plat_br = r_br_plat.json()["capabilities"]
    assert caps_plat_br["can_update"] is True
    assert caps_plat_br["can_manage_structural_fields"] is True
    assert "standby" in caps_plat_br["allowed_status_transitions"]
    assert "temporarily_closed" in caps_plat_br["allowed_status_transitions"]
    assert "inactive" in caps_plat_br["allowed_status_transitions"]

    # =========================================================================
    # SCENARIO 6: Restricted account
    # =========================================================================
    c_restr, h_restr, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[
            (RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_without_reg.id)
        ],
        account_status=AccountStatus.RESTRICTED,
    )
    r_org_restr = c_restr.get(
        f"/api/v1/organizations/{org_without_reg.id}", headers=h_restr
    )
    assert r_org_restr.status_code == status.HTTP_200_OK
    caps_restr = r_org_restr.json()["capabilities"]
    assert caps_restr["can_create_branches"] is False
    assert caps_restr["can_update_profile"] is False

    r_br_restr = c_restr.get(f"/api/v1/branches/{b_without_reg.id}", headers=h_restr)
    assert r_br_restr.status_code == status.HTTP_200_OK
    caps_br_restr = r_br_restr.json()["capabilities"]
    assert caps_br_restr["can_update"] is False
    assert caps_br_restr["can_manage_structural_fields"] is False
    assert caps_br_restr["allowed_status_transitions"] == []

    # =========================================================================
    # SCENARIO 7: User with no privileges / Volunteer
    # =========================================================================
    c_vol, h_vol, _ = _create_authenticated_client(
        api_db,
        api_app,
        role_grants=[(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org_without_reg.id)],
    )
    r_org_vol_caps = c_vol.get(
        f"/api/v1/organizations/{org_without_reg.id}/capabilities", headers=h_vol
    )
    assert r_org_vol_caps.status_code == status.HTTP_200_OK
    caps_vol = r_org_vol_caps.json()
    assert caps_vol["can_view_branches"] is False
    assert caps_vol["can_create_branches"] is False
    assert caps_vol["can_update_profile"] is False
    assert caps_vol["can_view_full_summary"] is False

    # =========================================================================
    # SCENARIO 8: Direct API verification of rejected mutations
    # =========================================================================
    # Branch admin cannot create branches on parent organization (403 Forbidden)
    r_create_denied = c_br_admin.post(
        f"/api/v1/organizations/{org_without_reg.id}/branches",
        json={"name": "Illegal Branch", "branch_code": "ILLEGAL-01"},
        headers=h_br_admin,
    )
    assert r_create_denied.status_code == status.HTTP_403_FORBIDDEN

    # Branch admin cannot transition status to temporarily_closed (403 Forbidden)
    r_temp_denied = c_br_admin.patch(
        f"/api/v1/branches/{b_without_reg.id}/status",
        json={"operational_status": "temporarily_closed"},
        headers=h_br_admin,
    )
    assert r_temp_denied.status_code == status.HTTP_403_FORBIDDEN
