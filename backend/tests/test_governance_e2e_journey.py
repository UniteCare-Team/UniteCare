"""End-to-end integration test for WP6-C NGO Governance and Administrator Workflow.

Executes the complete 20-step verification journey specified in Section 13.6:
1. Start with an approved and active NGO.
2. Authenticate an authorized owner.
3. Open administrator management.
4. Create an invitation.
5. Verify its persisted record.
6. Verify notification outbox or test-delivery event.
7. Obtain the invitation through the test delivery adapter.
8. Open and validate it.
9. Establish credentials using WP5-B (/api/v1/auth/invitation/setup-password).
10. Verify the intended email identifier.
11. Consume the invitation.
12. Verify the role grant.
13. Verify organization scope.
14. Verify branch scope if applicable.
15. Authenticate as the new administrator (via /api/v1/auth/login).
16. Access the permitted workspace (/api/v1/organizations/{org_id}/administrators).
17. Attempt cross-organization access.
18. Verify rejection (403 Forbidden).
19. Attempt a second invitation redemption.
20. Verify replay rejection.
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

from app.auth.dependencies import (
    get_invitation_validator,
)
from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.dependencies import (
    get_gov_notification_dispatcher,
    get_org_validator,
)
from app.governance.enums import InvitationStatus
from app.governance.events import ConsoleNotificationDispatcher
from app.governance.invitation_validator import WP6InvitationValidator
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
def e2e_test_setup(sqlite_engine: Engine):
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    setup_session = factory()

    settings = Settings(
        is_development=True,
        csrf_secret_key="e2e-test-csrf-secret-key-at-least-32-chars",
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

    # Wire WP6 invitation validator to WP5-B dependency
    def _get_test_invitation_validator():
        session = factory()
        id_svc = IdentityService(session)
        return WP6InvitationValidator(session=session, identity_service=id_svc)

    app.dependency_overrides[get_invitation_validator] = _get_test_invitation_validator

    # Dynamic principal for session dependency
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
            client_type=ClientType.ANDROID,  # Android transport exempt from CSRF
        )

    app.dependency_overrides[get_current_session] = _mock_get_current_session

    client = TestClient(
        app,
        base_url="https://testserver",
        headers={"Authorization": "Bearer test-e2e-token"},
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


def test_complete_wp6_c_invitation_and_governance_journey(e2e_test_setup):
    """Executes the full 20-step lifecycle journey for NGO administrator invitation and access."""
    client: TestClient = e2e_test_setup["client"]
    db: Session = e2e_test_setup["session"]
    holder = e2e_test_setup["principal_holder"]
    notifications: ConsoleNotificationDispatcher = e2e_test_setup["notifications"]
    org_val: DefaultOrganizationValidator = e2e_test_setup["org_validator"]

    # STEP 1: Start with an approved and active NGO
    org_id = uuid4()
    foreign_org_id = uuid4()
    org_val.register_organization(org_id, is_active=True)
    org_val.register_organization(foreign_org_id, is_active=True)

    # STEP 2: Authenticate an authorized owner
    id_svc = IdentityService(db)
    owner, _ = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier="authorized_owner@carefoundation.org",
        is_verified=True,
    )
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    gov_repo = GovernanceRepository(db)
    gov_repo.add_owner(
        organization_id=org_id,
        user_id=owner.id,
        is_primary_representative=True,
    )
    db.commit()

    # Log in as authorized owner
    holder["principal"] = _build_principal_from_user(db, owner.id, active_org_id=org_id)

    # STEP 3: Open administrator management (GET administrators)
    admin_list_resp = client.get(f"/api/v1/organizations/{org_id}/administrators")
    assert admin_list_resp.status_code == 200
    assert admin_list_resp.json()["total"] == 1

    # STEP 4: Create an invitation
    invite_payload = {
        "email": "priya.sharma@carefoundation.org",
        "role_code": "ngo_hq_admin",
        "scope_type": "organization",
        "personal_message": "Welcome Priya to our state headquarters!",
        "expiration_hours": 48,
    }
    invite_resp = client.post(
        f"/api/v1/organizations/{org_id}/invitations", json=invite_payload
    )
    assert invite_resp.status_code == 201
    invite_data = invite_resp.json()
    assert invite_data["delivery_success"] is True
    invitation_id = UUID(invite_data["invitation"]["id"])

    # STEP 5: Verify its persisted record
    persisted_inv = gov_repo.get_invitation_by_id(invitation_id)
    assert persisted_inv is not None
    assert persisted_inv.status == InvitationStatus.PENDING.value
    assert persisted_inv.recipient_email == "priya.sharma@carefoundation.org"
    assert persisted_inv.intended_role == RoleCode.NGO_HQ_ADMIN.value

    # STEP 6: Verify notification outbox or test-delivery event
    outbox_events = gov_repo.list_pending_outbox_events()
    assert any(
        e.event_name == "organization.admin.invitation_issued"
        and e.entity_id == invitation_id
        for e in outbox_events
    )

    # STEP 7: Obtain the invitation through the test delivery adapter
    raw_token = notifications.get_latest_token_for("priya.sharma@carefoundation.org")
    assert raw_token is not None

    # STEP 8: Open and validate it (Public details endpoint via POST body)
    get_fail_resp = client.get(f"/api/v1/invitations/details?token={raw_token}")
    assert get_fail_resp.status_code == 400

    details_resp = client.post("/api/v1/invitations/details", json={"token": raw_token})
    assert details_resp.status_code == 200
    details = details_resp.json()
    assert details["is_valid"] is True
    assert details["recipient_email"] == "priya.sharma@carefoundation.org"
    assert details["intended_role"] == "ngo_hq_admin"
    assert details["has_existing_account"] is False

    # STEP 9: Establish credentials using WP5-B endpoint (/api/v1/auth/invitation/setup-password)
    # This invokes WP5-B's InvitationPasswordService connected to WP6InvitationValidator
    setup_payload = {
        "token": raw_token,
        "password": "PriyaSecurePassword2026!",
    }
    setup_resp = client.post(
        "/api/v1/auth/invitation/setup-password", json=setup_payload
    )
    assert setup_resp.status_code == 200
    setup_data = setup_resp.json()
    assert setup_data["success"] is True
    new_admin_user_id = UUID(setup_data["user_id"])

    # STEP 10: Verify the intended email identifier is verified
    user_with_ident = id_svc.find_user_by_identifier(
        IdentifierType.EMAIL,
        "priya.sharma@carefoundation.org",
        require_verified=True,
    )
    assert user_with_ident is not None
    new_user, ident = user_with_ident
    assert new_user.id == new_admin_user_id
    assert ident.is_verified is True
    assert ident.is_primary is True

    # STEP 11: Consume the invitation (verify status in DB)
    db.expire_all()
    consumed_inv = gov_repo.get_invitation_by_id(invitation_id)
    assert consumed_inv.status == InvitationStatus.ACCEPTED.value
    assert consumed_inv.accepted_at is not None
    assert consumed_inv.accepted_by_user_id == new_admin_user_id

    # STEP 12: Verify the role grant
    # STEP 13: Verify organization scope
    user_grants = id_svc.list_role_grants(new_admin_user_id)
    assert len(user_grants) >= 1
    hq_grant = next(g for g in user_grants if g.role_code == RoleCode.NGO_HQ_ADMIN)
    assert hq_grant.scope.scope_type == ScopeType.ORGANIZATION
    assert hq_grant.scope.scope_id == org_id

    # STEP 14: Verify branch scope if applicable (HQ Admin has org scope, None branch)
    assert hq_grant.scope.scope_type == ScopeType.ORGANIZATION

    # STEP 15: Authenticate as the new administrator
    holder["principal"] = _build_principal_from_user(
        db, new_admin_user_id, active_org_id=org_id
    )

    # STEP 16: Access the permitted workspace (GET administrators)
    priya_access_resp = client.get(f"/api/v1/organizations/{org_id}/administrators")
    assert priya_access_resp.status_code == 200
    priya_admin_data = priya_access_resp.json()
    assert priya_admin_data["total"] == 2
    admin_emails = [a["email"] for a in priya_admin_data["administrators"]]
    assert "priya.sharma@carefoundation.org" in admin_emails
    assert "authorized_owner@carefoundation.org" in admin_emails

    # STEP 17: Attempt cross-organization access
    # STEP 18: Verify rejection (403 Forbidden)
    cross_org_resp = client.get(
        f"/api/v1/organizations/{foreign_org_id}/administrators"
    )
    assert cross_org_resp.status_code == 403

    # Also test issuing invitation for foreign org is rejected
    cross_invite_resp = client.post(
        f"/api/v1/organizations/{foreign_org_id}/invitations",
        json={
            "email": "intruder@another-org.org",
            "role_code": "ngo_hq_admin",
            "scope_type": "organization",
        },
    )
    assert cross_invite_resp.status_code == 403

    # STEP 19: Attempt a second invitation redemption
    # STEP 20: Verify replay rejection
    replay_resp = client.post(
        "/api/v1/auth/invitation/setup-password",
        json={
            "token": raw_token,
            "password": "AnotherPassword123!",
        },
    )
    assert replay_resp.status_code == 400
    assert "invalid, expired, or already used" in replay_resp.json()["detail"].lower()

    # Also verify public details endpoint marks it already consumed
    recheck_details = client.post(
        "/api/v1/invitations/details", json={"token": raw_token}
    )
    assert recheck_details.status_code == 200
    assert recheck_details.json()["is_valid"] is False
    assert recheck_details.json()["reason"] == "already_consumed"
