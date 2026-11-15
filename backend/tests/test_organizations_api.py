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
    email: str = "admin@unitecare.org",
    account_status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[TestClient, dict[str, str], UUID]:
    """Helper creating user, granting roles, issuing Android session, returning (client, auth_headers, user_id)."""
    id_svc = IdentityService(db)
    user, identifier = id_svc.create_user_with_identifier(
        IdentifierType.EMAIL,
        email,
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
        json={"name": "Hacked Name"},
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

    update_payload = {
        "display_name": "Friendly Display Name",
        "contact_email": "updated@org.com",
        "contact_phone": "+14155554321",
        "city": "Kolkata",
        "country_code": "IN",
        # Attempt to forge protected fields:
        "registration_number": "FORGED-REG-999",
        "verification_status": "unverified",
        "status": "suspended",
    }

    resp = client.patch(
        f"/api/v1/organizations/{org.id}", json=update_payload, headers=headers
    )
    assert resp.status_code == status.HTTP_200_OK
    data = resp.json()

    # Permitted fields are updated
    assert data["display_name"] == "Friendly Display Name"
    assert data["contact_email"] == "updated@org.com"
    assert data["contact_phone"] == "+14155554321"
    assert data["city"] == "Kolkata"
    assert data["country_code"] == "IN"

    # Protected fields remain strictly unaltered
    assert data["registration_number"] == "REG-PROTECTED-123"
    assert data["verification_status"] == VerificationStatus.VERIFIED.value
    assert data["status"] == OrganizationStatus.ACTIVE.value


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

    # 3. Change status of assigned branch -> 200 OK
    r_status = client.patch(
        f"/api/v1/branches/{b_assigned.id}/status",
        json={"operational_status": "temporarily_closed"},
        headers=headers,
    )
    assert r_status.status_code == status.HTTP_200_OK
    assert r_status.json()["operational_status"] == "temporarily_closed"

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
        json={"name": "Branch Admin Cannot Change This"},
        headers=headers,
    )
    assert r_update_org.status_code == status.HTTP_403_FORBIDDEN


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
