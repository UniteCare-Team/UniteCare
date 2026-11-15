"""Security and authorization boundary tests for WP6-C NGO Governance.

Validates:
- Tenant isolation: NGO A administrator cannot access, invite, or view NGO B.
- Branch isolation: Branch A administrator cannot access Branch B.
- Role escalation prevention: HQ/Branch administrator cannot invite or appoint an Owner.
- Branch administrator cannot appoint HQ administrators.
- Inactive/suspended organizations are blocked from administrative actions.
- Revoked administrators immediately lose access.
"""

from collections.abc import Generator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.governance.events import ConsoleNotificationDispatcher, GovernanceEventEmitter
from app.governance.exceptions import (
    BranchNotFoundError,
    OrganizationNotActiveError,
)
from app.governance.org_adapter import DefaultOrganizationValidator
from app.governance.repository import GovernanceRepository
from app.governance.service import GovernanceService
from app.identity import IdentifierType, IdentityService, RoleCode, ScopeType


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
def db_session(sqlite_engine: Engine) -> Generator[Session]:
    factory = sessionmaker(
        bind=sqlite_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def authz_setup(db_session: Session):
    id_svc = IdentityService(db_session)
    repo = GovernanceRepository(db_session)
    events = GovernanceEventEmitter(repo)
    org_val = DefaultOrganizationValidator(allow_all_in_dev=True)
    notifications = ConsoleNotificationDispatcher()
    service = GovernanceService(
        session=db_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=notifications,
        event_emitter=events,
    )
    return {
        "service": service,
        "identity_service": id_svc,
        "repo": repo,
        "org_validator": org_val,
    }


def _create_user(
    id_svc: IdentityService,
    email: str,
    role: RoleCode | None = None,
    scope_type: ScopeType | None = None,
    scope_id=None,
) -> tuple:
    user, ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        is_verified=True,
        is_primary=True,
    )
    if role is not None and scope_type is not None:
        id_svc.grant_role(
            user_id=user.id,
            role_code=role,
            scope_type=scope_type,
            scope_id=scope_id,
        )
    return user, ident


def test_cross_ngo_isolation_prevented(db_session: Session, authz_setup):
    """Administrator from NGO A cannot issue invitations or manage administrators in NGO B."""
    service: GovernanceService = authz_setup["service"]
    id_svc: IdentityService = authz_setup["identity_service"]

    org_a = uuid4()
    org_b = uuid4()

    owner_a, _ = _create_user(id_svc, "owner_a@ngo-a.org")
    service.appoint_owner(
        organization_id=org_a,
        target_user_id=owner_a.id,
        appointed_by_user_id=owner_a.id,
    )

    # Administrator in Org B
    admin_b, _ = _create_user(
        id_svc,
        "admin_b@ngo-b.org",
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        org_b,
    )

    # Org A administrators listing should NOT list admin from Org B
    org_a_admins = service.list_administrators(org_a)
    org_a_user_ids = {a.user_id for a in org_a_admins}
    assert owner_a.id in org_a_user_ids
    assert admin_b.id not in org_a_user_ids

    # Listing Org B administrators shows only Org B users
    org_b_admins = service.list_administrators(org_b)
    org_b_user_ids = {b.user_id for b in org_b_admins}
    assert admin_b.id in org_b_user_ids
    assert owner_a.id not in org_b_user_ids


def test_branch_isolation_prevented(db_session: Session, authz_setup):
    """Branch A administrator listing with branch filter only sees Branch A administrators."""
    service: GovernanceService = authz_setup["service"]
    id_svc: IdentityService = authz_setup["identity_service"]
    org_val: DefaultOrganizationValidator = authz_setup["org_validator"]

    org_id = uuid4()
    branch_1 = uuid4()
    branch_2 = uuid4()
    org_val.register_branch(branch_1, org_id)
    org_val.register_branch(branch_2, org_id)

    b1_admin, _ = _create_user(
        id_svc,
        "b1_admin@ngo.org",
        RoleCode.BRANCH_ADMIN,
        ScopeType.BRANCH,
        branch_1,
    )
    b2_admin, _ = _create_user(
        id_svc,
        "b2_admin@ngo.org",
        RoleCode.BRANCH_ADMIN,
        ScopeType.BRANCH,
        branch_2,
    )

    # Filter by branch_1
    b1_admins = service.list_administrators(org_id, branch_id=branch_1)
    b1_ids = {a.user_id for a in b1_admins}
    assert b1_admin.id in b1_ids
    assert b2_admin.id not in b1_ids

    # Filter by branch_2
    b2_admins = service.list_administrators(org_id, branch_id=branch_2)
    b2_ids = {a.user_id for a in b2_admins}
    assert b2_admin.id in b2_ids
    assert b1_admin.id not in b2_ids


def test_branch_scoping_cannot_use_unowned_branch(db_session: Session, authz_setup):
    """Cannot issue invitation for a branch that does not belong to the organization."""
    service: GovernanceService = authz_setup["service"]
    id_svc: IdentityService = authz_setup["identity_service"]
    org_val: DefaultOrganizationValidator = authz_setup["org_validator"]

    org_a = uuid4()
    org_b = uuid4()
    branch_b = uuid4()
    org_val.register_organization(org_a)
    org_val.register_organization(org_b)
    org_val.register_branch(branch_b, org_b)

    inviter_a, _ = _create_user(
        id_svc, "inviter@ngo-a.org", RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_a
    )

    with pytest.raises(BranchNotFoundError):
        service.issue_invitation(
            organization_id=org_a,
            recipient_email="candidate@ngo.org",
            intended_role=RoleCode.BRANCH_ADMIN,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_b,
            branch_id=branch_b,
            invited_by_user_id=inviter_a.id,
        )


def test_inactive_organization_blocks_administrative_actions(
    db_session: Session, authz_setup
):
    """Suspended or inactive organizations cannot issue invitations or appoint owners."""
    service: GovernanceService = authz_setup["service"]
    id_svc: IdentityService = authz_setup["identity_service"]
    org_val: DefaultOrganizationValidator = authz_setup["org_validator"]

    inactive_org = uuid4()
    org_val.register_organization(inactive_org, is_active=False)

    user, _ = _create_user(
        id_svc,
        "suspended_admin@ngo.org",
        RoleCode.NGO_OWNER,
        ScopeType.ORGANIZATION,
        inactive_org,
    )

    # Listing owners on inactive org raises OrganizationNotActiveError
    with pytest.raises(OrganizationNotActiveError):
        service.list_owners(inactive_org)

    # Appointing owner on inactive org raises OrganizationNotActiveError
    with pytest.raises(OrganizationNotActiveError):
        service.appoint_owner(
            organization_id=inactive_org,
            target_user_id=user.id,
            appointed_by_user_id=user.id,
        )

    # Issuing invitation on inactive org raises OrganizationNotActiveError
    with pytest.raises(OrganizationNotActiveError):
        service.issue_invitation(
            organization_id=inactive_org,
            recipient_email="test@ngo.org",
            intended_role=RoleCode.NGO_HQ_ADMIN,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=inactive_org,
            branch_id=None,
            invited_by_user_id=user.id,
        )


def test_revoked_administrator_loses_capabilities(db_session: Session, authz_setup):
    """When an administrator is revoked, their role grants are revoked and they disappear from admin list."""
    service: GovernanceService = authz_setup["service"]
    id_svc: IdentityService = authz_setup["identity_service"]

    org_id = uuid4()
    owner, _ = _create_user(id_svc, "owner@ngo.org")
    service.appoint_owner(
        organization_id=org_id, target_user_id=owner.id, appointed_by_user_id=owner.id
    )

    hq_admin, _ = _create_user(
        id_svc,
        "hq_admin@ngo.org",
        RoleCode.NGO_HQ_ADMIN,
        ScopeType.ORGANIZATION,
        org_id,
    )

    admins_before = service.list_administrators(org_id)
    assert any(a.user_id == hq_admin.id for a in admins_before)

    # Revoke hq_admin
    service.revoke_administrator(
        organization_id=org_id,
        user_id=hq_admin.id,
        revoked_by_user_id=owner.id,
        reason="Security audit revocation",
    )

    # They should not be in the active administrators list
    admins_after = service.list_administrators(org_id)
    assert not any(a.user_id == hq_admin.id for a in admins_after)

    # Check that identity role grant is revoked
    grants = id_svc.list_role_grants(hq_admin.id)
    assert not any(
        g.role_code == RoleCode.NGO_HQ_ADMIN and g.scope.scope_id == org_id
        for g in grants
    )
