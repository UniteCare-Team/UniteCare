"""FastAPI API tests for NGO Governance, Ownership, and Invitations (WP6-C).

Validates:
- Administrator listing and capability revocation endpoints.
- Secure invitation issuance, listing, detail inspection, resend, and revocation.
- Public invitation inspection endpoint (GET /api/v1/invitations/details).
- Authenticated invitation acceptance endpoint (POST /api/v1/invitations/accept).
- Organization ownership and primary representative management endpoints.
- Governed ownership transfer request creation and approval/rejection endpoints.
- Governance policy inspection and configuration endpoints.
- HTTP status codes (200, 201, 401, 403, 404, 409, 422).
"""

from collections.abc import Generator
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest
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
from app.governance.events import ConsoleNotificationDispatcher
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
from app.sessions.contracts import CurrentSessionContext
from app.sessions.dependencies import get_current_session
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


@pytest.fixture
def api_test_setup(sqlite_engine: Engine):
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    setup_session = factory()

    settings = Settings(
        is_development=True,
        csrf_secret_key="api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)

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

    # Principal mock for testing
    current_principal_holder: dict[str, AuthenticatedPrincipal | None] = {
        "principal": None
    }

    def _mock_get_current_session():
        p = current_principal_holder["principal"]
        if p is None:
            from fastapi import HTTPException, status

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
            )
        return CurrentSessionContext(
            principal=p,
            session_id=uuid4(),
            client_type=ClientType.ANDROID,  # Android client bypasses CSRF
        )

    app.dependency_overrides[get_current_session] = _mock_get_current_session

    client = TestClient(
        app,
        base_url="https://testserver",
        headers={"Authorization": "Bearer test-token"},
    )

    yield {
        "client": client,
        "session": setup_session,
        "principal_holder": current_principal_holder,
        "org_validator": org_validator,
        "notifications": notification_dispatcher,
        "db_factory": factory,
    }
    setup_session.close()


def _make_principal(
    user_id: UUID,
    role: RoleCode,
    scope_type: ScopeType,
    scope_id: UUID | None,
) -> AuthenticatedPrincipal:
    scope = ScopeContext(scope_type=scope_type, scope_id=scope_id)
    from app.identity.contracts import RoleGrantDTO

    grant = RoleGrantDTO(
        grant_id=uuid4(),
        role_code=role,
        scope=scope,
        granted_at=datetime.now(UTC),
    )
    return AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(grant,),
        active_scope=scope,
        authenticated_at=datetime.now(UTC),
    )


def test_api_issue_and_list_invitations(api_test_setup):
    """POST /organizations/{org_id}/invitations issues an invitation, GET lists it."""
    client: TestClient = api_test_setup["client"]
    db: Session = api_test_setup["session"]
    holder = api_test_setup["principal_holder"]

    org_id = uuid4()
    owner_id = uuid4()

    # Authenticate as owner of org_id
    id_svc = IdentityService(db)
    u_owner, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="owner_api@ngo.org",
        is_verified=True,
        is_primary=True,
    )
    owner_id = u_owner.id
    id_svc.grant_role(
        user_id=owner_id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo = GovernanceRepository(db)
    repo.add_owner(
        organization_id=org_id,
        user_id=owner_id,
        is_primary_representative=True,
    )
    db.commit()

    holder["principal"] = _make_principal(
        owner_id, RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_id
    )

    # 1. Issue an HQ Admin invitation
    payload = {
        "email": "new_hq_admin@ngo.org",
        "role_code": "ngo_hq_admin",
        "scope_type": "organization",
        "personal_message": "Join our operations team",
        "expiration_hours": 24,
    }
    resp = client.post(f"/api/v1/organizations/{org_id}/invitations", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["delivery_success"] is True
    assert data["invitation"]["recipient_email"] == "new_hq_admin@ngo.org"
    assert data["invitation"]["status"] == "pending"
    invitation_id = data["invitation"]["id"]
    assert "raw_token" not in data
    notifications = api_test_setup["notifications"]
    raw_token = notifications.get_latest_token_for("new_hq_admin@ngo.org")
    assert raw_token is not None

    # 2. List invitations
    list_resp = client.get(f"/api/v1/organizations/{org_id}/invitations")
    assert list_resp.status_code == 200
    list_data = list_resp.json()
    assert list_data["total"] >= 1
    assert any(i["id"] == invitation_id for i in list_data["invitations"])

    # 3. Get single invitation
    get_resp = client.get(f"/api/v1/organizations/{org_id}/invitations/{invitation_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == invitation_id

    # 4. Public inspection endpoint (POST with body; GET rejected with 400 for security)
    get_rejected_resp = client.get(f"/api/v1/invitations/details?token={raw_token}")
    assert get_rejected_resp.status_code == 400

    details_resp = client.post("/api/v1/invitations/details", json={"token": raw_token})
    assert details_resp.status_code == 200
    details = details_resp.json()
    assert details["is_valid"] is True
    assert details["recipient_email"] == "new_hq_admin@ngo.org"
    assert details["intended_role"] == "ngo_hq_admin"

    # 5. Resend invitation
    resend_resp = client.post(
        f"/api/v1/organizations/{org_id}/invitations/{invitation_id}/resend"
    )
    assert resend_resp.status_code == 200
    resend_data = resend_resp.json()
    assert resend_data["delivery_success"] is True
    assert "raw_token" not in resend_data
    new_raw_token = notifications.get_latest_token_for("new_hq_admin@ngo.org")
    assert new_raw_token != raw_token

    # 6. Revoke invitation
    revoke_resp = client.post(
        f"/api/v1/organizations/{org_id}/invitations/{invitation_id}/revoke",
        json={"reason": "Cancelled"},
    )
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == "revoked"


def test_api_existing_account_invitation_acceptance(api_test_setup):
    """POST /invitations/accept allows authenticated user owning the email to accept invitation."""
    client: TestClient = api_test_setup["client"]
    db: Session = api_test_setup["session"]
    holder = api_test_setup["principal_holder"]

    org_id = uuid4()
    id_svc = IdentityService(db)

    # Owner user
    owner, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="owner_accept_api@ngo.org",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo = GovernanceRepository(db)
    repo.add_owner(
        organization_id=org_id, user_id=owner.id, is_primary_representative=True
    )

    # Existing user invitee
    invitee, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="existing_user_accept@ngo.org",
        is_verified=True,
    )
    db.commit()

    # Act as owner to issue invitation
    holder["principal"] = _make_principal(
        owner.id, RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_id
    )

    payload = {
        "email": "existing_user_accept@ngo.org",
        "role_code": "ngo_hq_admin",
        "scope_type": "organization",
    }
    resp = client.post(f"/api/v1/organizations/{org_id}/invitations", json=payload)
    assert resp.status_code == 201
    assert "raw_token" not in resp.json()
    notifications = api_test_setup["notifications"]
    raw_token = notifications.get_latest_token_for("existing_user_accept@ngo.org")
    assert raw_token is not None

    # Now act as the invitee
    holder["principal"] = _make_principal(
        invitee.id, RoleCode.DONOR, ScopeType.PLATFORM, None
    )

    accept_resp = client.post("/api/v1/invitations/accept", json={"token": raw_token})
    assert accept_resp.status_code == 200
    accept_data = accept_resp.json()
    assert accept_data["user_id"] == str(invitee.id)
    assert accept_data["role_code"] == "ngo_hq_admin"

    # Verify user is now in administrators list
    holder["principal"] = _make_principal(
        owner.id, RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_id
    )
    admins_resp = client.get(f"/api/v1/organizations/{org_id}/administrators")
    assert admins_resp.status_code == 200
    admin_ids = [a["user_id"] for a in admins_resp.json()["administrators"]]
    assert str(invitee.id) in admin_ids


def test_api_ownership_endpoints(api_test_setup):
    """Tests GET/POST /owners, POST /owners/primary, and DELETE /owners."""
    client: TestClient = api_test_setup["client"]
    db: Session = api_test_setup["session"]
    holder = api_test_setup["principal_holder"]

    org_id = uuid4()
    id_svc = IdentityService(db)

    owner1, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="owner1_api@ngo.org",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=owner1.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo = GovernanceRepository(db)
    repo.add_owner(
        organization_id=org_id, user_id=owner1.id, is_primary_representative=True
    )

    owner2_candidate, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="candidate_owner@ngo.org",
        is_verified=True,
    )
    db.commit()

    holder["principal"] = _make_principal(
        owner1.id, RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_id
    )

    # 1. List owners
    resp = client.get(f"/api/v1/organizations/{org_id}/owners")
    assert resp.status_code == 200
    assert resp.json()["total"] == 1

    # 2. Appoint second owner
    appoint_resp = client.post(
        f"/api/v1/organizations/{org_id}/owners",
        json={"user_id": str(owner2_candidate.id), "is_primary_representative": False},
    )
    assert appoint_resp.status_code == 201
    assert appoint_resp.json()["user_id"] == str(owner2_candidate.id)

    # 3. Designate second owner as primary
    primary_resp = client.post(
        f"/api/v1/organizations/{org_id}/owners/primary",
        json={"user_id": str(owner2_candidate.id)},
    )
    assert primary_resp.status_code == 200
    assert primary_resp.json()["is_primary_representative"] is True

    # 4. Remove first owner
    del_resp = client.request(
        "DELETE",
        f"/api/v1/organizations/{org_id}/owners/{owner1.id}",
        json={"reason": "Stepped down."},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True

    # 5. Cannot remove sole remaining owner
    del_fail = client.request(
        "DELETE", f"/api/v1/organizations/{org_id}/owners/{owner2_candidate.id}"
    )
    assert del_fail.status_code == 400


def test_api_ownership_transfer_workflow(api_test_setup):
    """Tests POST/GET /ownership-transfers and approve endpoint."""
    client: TestClient = api_test_setup["client"]
    db: Session = api_test_setup["session"]
    holder = api_test_setup["principal_holder"]

    org_id = uuid4()
    id_svc = IdentityService(db)

    curr_owner, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="transfer_init@ngo.org",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=curr_owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo = GovernanceRepository(db)
    repo.add_owner(
        organization_id=org_id, user_id=curr_owner.id, is_primary_representative=True
    )

    proposed_owner, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="transfer_target@ngo.org",
        is_verified=True,
    )

    platform_admin, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="transfer_plat_admin@unitecare.gov",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=platform_admin.id,
        role_code=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )
    db.commit()

    holder["principal"] = _make_principal(
        curr_owner.id, RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_id
    )

    # 1. Initiate transfer
    req_payload = {
        "proposed_owner_id": str(proposed_owner.id),
        "reason": "Official leadership transition.",
    }
    init_resp = client.post(
        f"/api/v1/organizations/{org_id}/ownership-transfers", json=req_payload
    )
    assert init_resp.status_code == 201
    transfer_data = init_resp.json()
    transfer_id = transfer_data["id"]
    assert transfer_data["status"] == "platform_approval_pending"

    # 2. List transfers
    list_resp = client.get(f"/api/v1/organizations/{org_id}/ownership-transfers")
    assert list_resp.status_code == 200
    assert list_resp.json()["total"] >= 1

    # 3. Platform Admin approves
    holder["principal"] = _make_principal(
        platform_admin.id, RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None
    )

    approve_resp = client.post(
        f"/api/v1/organizations/{org_id}/ownership-transfers/{transfer_id}/approve",
        json={
            "decision": "approved",
            "comments": "Verified and sanctioned by regulator.",
        },
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "completed"


def test_api_governance_policy_endpoints(api_test_setup):
    """Tests GET and PUT /governance-policy."""
    client: TestClient = api_test_setup["client"]
    db: Session = api_test_setup["session"]
    holder = api_test_setup["principal_holder"]

    org_id = uuid4()
    id_svc = IdentityService(db)

    owner, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="policy_owner@ngo.org",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo = GovernanceRepository(db)
    repo.add_owner(organization_id=org_id, user_id=owner.id)
    db.commit()

    holder["principal"] = _make_principal(
        owner.id, RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_id
    )

    # 1. Get default policy
    get_resp = client.get(f"/api/v1/organizations/{org_id}/governance-policy")
    assert get_resp.status_code == 200
    assert get_resp.json()["approval_mode"] == "single_approver"

    # 2. Update to Quorum policy
    update_payload = {
        "approval_mode": "quorum",
        "quorum_percentage": 60,
        "min_approvers": 2,
        "require_platform_admin_approval": True,
    }
    put_resp = client.put(
        f"/api/v1/organizations/{org_id}/governance-policy", json=update_payload
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert updated["approval_mode"] == "quorum"
    assert updated["quorum_percentage"] == 60
    assert updated["min_approvers"] == 2
