"""Unit tests for NGO Governance, Ownership, and Policy Workflows (WP6-C).

Validates:
- Multiple concurrent owners per NGO.
- Optional primary representative designation.
- Owner appointment and removal restrictions (cannot remove sole owner).
- Ownership history preservation.
- Ownership transfer request state machine and approval workflows.
- Extensible governance approval modes (single approver, quorum, parallel).
- Role and scope compatibility rules.
"""

from collections.abc import Generator
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.governance.enums import (
    ApprovalDecision,
    ApprovalMode,
    OwnerStatus,
    TransferStatus,
)
from app.governance.events import ConsoleNotificationDispatcher, GovernanceEventEmitter
from app.governance.exceptions import (
    CannotRemoveSoleOwnerError,
    InvalidOwnershipTransferError,
    InvalidRoleScopeError,
    OwnerAlreadyExistsError,
    UnauthorizedGovernanceActionError,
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
def governance_setup(db_session: Session):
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
        "notifications": notifications,
        "events": events,
    }


def _create_test_user(
    id_svc: IdentityService, email: str = "test_owner@ngo.org"
) -> tuple:
    return id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        is_verified=True,
        is_primary=True,
    )


# =============================================================================
# Ownership Domain Tests
# =============================================================================


def test_multiple_concurrent_owners(db_session: Session, governance_setup):
    """An NGO can support multiple concurrent owners with distinct user IDs."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    u1, _ = _create_test_user(id_svc, "owner1@ngo.org")
    u2, _ = _create_test_user(id_svc, "owner2@ngo.org")

    # Appoint first owner
    o1 = service.appoint_owner(
        organization_id=org_id,
        target_user_id=u1.id,
        appointed_by_user_id=u1.id,
        is_primary_representative=True,
    )
    assert o1.user_id == u1.id
    assert o1.is_primary_representative is True

    # Appoint second owner
    o2 = service.appoint_owner(
        organization_id=org_id,
        target_user_id=u2.id,
        appointed_by_user_id=u1.id,
        is_primary_representative=False,
    )
    assert o2.user_id == u2.id
    assert o2.is_primary_representative is False

    # List active owners
    owners = service.list_owners(org_id)
    assert len(owners) == 2
    owner_user_ids = {o.user_id for o in owners}
    assert owner_user_ids == {u1.id, u2.id}

    # Verify both have active NGO_OWNER role grants
    u1_grants = id_svc.list_role_grants(u1.id)
    u2_grants = id_svc.list_role_grants(u2.id)
    assert any(
        g.role_code == RoleCode.NGO_OWNER and g.scope.scope_id == org_id
        for g in u1_grants
    )
    assert any(
        g.role_code == RoleCode.NGO_OWNER and g.scope.scope_id == org_id
        for g in u2_grants
    )


def test_primary_representative_designation(db_session: Session, governance_setup):
    """Optional primary representative can be designated and switched among active owners."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    u1, _ = _create_test_user(id_svc, "rep1@ngo.org")
    u2, _ = _create_test_user(id_svc, "rep2@ngo.org")

    service.appoint_owner(
        organization_id=org_id,
        target_user_id=u1.id,
        appointed_by_user_id=u1.id,
        is_primary_representative=True,
    )
    service.appoint_owner(
        organization_id=org_id,
        target_user_id=u2.id,
        appointed_by_user_id=u1.id,
        is_primary_representative=False,
    )

    owners = service.list_owners(org_id)
    p1 = next(o for o in owners if o.user_id == u1.id)
    p2 = next(o for o in owners if o.user_id == u2.id)
    assert p1.is_primary_representative is True
    assert p2.is_primary_representative is False

    # Switch primary representative to u2
    service.set_primary_representative(org_id, u2.id, actor_user_id=u1.id)

    updated_owners = service.list_owners(org_id)
    up1 = next(o for o in updated_owners if o.user_id == u1.id)
    up2 = next(o for o in updated_owners if o.user_id == u2.id)
    assert up1.is_primary_representative is False
    assert up2.is_primary_representative is True


def test_cannot_remove_sole_owner(db_session: Session, governance_setup):
    """Removing the sole owner of an NGO is strictly prohibited."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    u1, _ = _create_test_user(id_svc, "sole_owner@ngo.org")
    service.appoint_owner(
        organization_id=org_id,
        target_user_id=u1.id,
        appointed_by_user_id=u1.id,
    )

    with pytest.raises(CannotRemoveSoleOwnerError):
        service.remove_owner(
            organization_id=org_id,
            target_user_id=u1.id,
            removed_by_user_id=u1.id,
            reason="Attempting to remove only owner",
        )


def test_remove_owner_with_multiple_owners(db_session: Session, governance_setup):
    """When multiple owners exist, removing an owner revokes their role and preserves history."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    u1, _ = _create_test_user(id_svc, "owner_stay@ngo.org")
    u2, _ = _create_test_user(id_svc, "owner_leave@ngo.org")

    service.appoint_owner(
        organization_id=org_id, target_user_id=u1.id, appointed_by_user_id=u1.id
    )
    service.appoint_owner(
        organization_id=org_id, target_user_id=u2.id, appointed_by_user_id=u1.id
    )

    assert len(service.list_owners(org_id)) == 2

    # Remove u2
    removed = service.remove_owner(
        organization_id=org_id,
        target_user_id=u2.id,
        removed_by_user_id=u1.id,
        reason="Resignation",
    )
    assert removed.status == OwnerStatus.REMOVED.value
    assert removed.removed_at is not None

    # Active owners list only has u1
    active_owners = service.list_owners(org_id, include_historical=False)
    assert len(active_owners) == 1
    assert active_owners[0].user_id == u1.id

    # Historical owners list has both
    all_owners = service.list_owners(org_id, include_historical=True)
    assert len(all_owners) == 2

    # u2's role grant should be revoked
    u2_grants = id_svc.list_role_grants(u2.id)
    assert not any(
        g.role_code == RoleCode.NGO_OWNER and g.scope.scope_id == org_id
        for g in u2_grants
    )


def test_appoint_duplicate_owner_rejected(db_session: Session, governance_setup):
    """Appointing an already active owner raises OwnerAlreadyExistsError."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    u1, _ = _create_test_user(id_svc, "dup_owner@ngo.org")
    service.appoint_owner(
        organization_id=org_id, target_user_id=u1.id, appointed_by_user_id=u1.id
    )

    with pytest.raises(OwnerAlreadyExistsError):
        service.appoint_owner(
            organization_id=org_id, target_user_id=u1.id, appointed_by_user_id=u1.id
        )


# =============================================================================
# Ownership Transfer Workflow Tests
# =============================================================================


def test_ownership_transfer_single_owner_flow(db_session: Session, governance_setup):
    """Transfer initiated by sole owner goes directly to platform admin approval, then completes."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    curr_owner, _ = _create_test_user(id_svc, "curr_owner@ngo.org")
    new_owner, _ = _create_test_user(id_svc, "new_owner@ngo.org")
    platform_admin, _ = _create_test_user(id_svc, "admin@unitecare.gov")
    id_svc.grant_role(platform_admin.id, RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)

    service.appoint_owner(
        organization_id=org_id,
        target_user_id=curr_owner.id,
        appointed_by_user_id=curr_owner.id,
    )

    # Initiate transfer
    transfer = service.initiate_ownership_transfer(
        organization_id=org_id,
        current_owner_id=curr_owner.id,
        proposed_owner_id=new_owner.id,
        reason="Retirement and legal handover.",
    )
    assert transfer.status == TransferStatus.PLATFORM_APPROVAL_PENDING.value

    # Current owner should still have active ownership while pending!
    assert len(service.list_owners(org_id)) == 1
    assert service.list_owners(org_id)[0].user_id == curr_owner.id

    # Platform Admin approves
    approved_transfer = service.record_transfer_approval(
        transfer_id=transfer.id,
        approver_user_id=platform_admin.id,
        decision=ApprovalDecision.APPROVED,
        comments="Legal documentation verified.",
        is_platform_admin=True,
    )
    assert approved_transfer.status == TransferStatus.COMPLETED.value
    assert approved_transfer.completed_at is not None

    # New owner now has active owner record and role grant
    active_owners = service.list_owners(org_id)
    assert len(active_owners) == 1
    assert active_owners[0].user_id == new_owner.id

    new_grants = id_svc.list_role_grants(new_owner.id)
    assert any(
        g.role_code == RoleCode.NGO_OWNER and g.scope.scope_id == org_id
        for g in new_grants
    )

    # Old owner's role is revoked
    old_grants = id_svc.list_role_grants(curr_owner.id)
    assert not any(
        g.role_code == RoleCode.NGO_OWNER and g.scope.scope_id == org_id
        for g in old_grants
    )


def test_ownership_transfer_quorum_policy_flow(db_session: Session, governance_setup):
    """Under quorum policy with 3 owners, 2 must approve before advancing to platform admin."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    o1, _ = _create_test_user(id_svc, "q_owner1@ngo.org")
    o2, _ = _create_test_user(id_svc, "q_owner2@ngo.org")
    o3, _ = _create_test_user(id_svc, "q_owner3@ngo.org")
    proposed, _ = _create_test_user(id_svc, "q_target@ngo.org")
    platform_admin, _ = _create_test_user(id_svc, "q_admin@unitecare.gov")
    id_svc.grant_role(platform_admin.id, RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)

    service.appoint_owner(
        organization_id=org_id, target_user_id=o1.id, appointed_by_user_id=o1.id
    )
    service.appoint_owner(
        organization_id=org_id, target_user_id=o2.id, appointed_by_user_id=o1.id
    )
    service.appoint_owner(
        organization_id=org_id, target_user_id=o3.id, appointed_by_user_id=o1.id
    )

    # Set quorum policy: 50% of 3 owners = 2 approvals needed
    service.repository.upsert_policy(
        organization_id=org_id,
        approval_mode=ApprovalMode.QUORUM,
        quorum_percentage=50,
        min_approvers=2,
    )

    # o1 initiates transfer (1 approval registered automatically from o1)
    transfer = service.initiate_ownership_transfer(
        organization_id=org_id,
        current_owner_id=o1.id,
        proposed_owner_id=proposed.id,
        reason="Board resolution to transfer control.",
    )
    assert transfer.status == TransferStatus.ORGANIZATION_APPROVAL_PENDING.value
    assert transfer.current_approval_count == 1
    assert transfer.required_approvals == 2

    # Non-owner cannot approve
    random_user, _ = _create_test_user(id_svc, "random@ngo.org")
    with pytest.raises(UnauthorizedGovernanceActionError):
        service.record_transfer_approval(
            transfer_id=transfer.id,
            approver_user_id=random_user.id,
            decision=ApprovalDecision.APPROVED,
        )

    # o2 approves -> reaches required 2 approvals, moves to PLATFORM_APPROVAL_PENDING
    updated = service.record_transfer_approval(
        transfer_id=transfer.id,
        approver_user_id=o2.id,
        decision=ApprovalDecision.APPROVED,
        comments="Approved by o2.",
    )
    assert updated.status == TransferStatus.PLATFORM_APPROVAL_PENDING.value
    assert updated.current_approval_count == 2

    # Platform Admin approves -> completes transfer
    final_transfer = service.record_transfer_approval(
        transfer_id=transfer.id,
        approver_user_id=platform_admin.id,
        decision=ApprovalDecision.APPROVED,
        is_platform_admin=True,
    )
    assert final_transfer.status == TransferStatus.COMPLETED.value


def test_ownership_transfer_rejection_by_owner(db_session: Session, governance_setup):
    """If an owner rejects a transfer, the request transitions to REJECTED."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    o1, _ = _create_test_user(id_svc, "rej_owner1@ngo.org")
    o2, _ = _create_test_user(id_svc, "rej_owner2@ngo.org")
    proposed, _ = _create_test_user(id_svc, "rej_proposed@ngo.org")

    service.appoint_owner(
        organization_id=org_id, target_user_id=o1.id, appointed_by_user_id=o1.id
    )
    service.appoint_owner(
        organization_id=org_id, target_user_id=o2.id, appointed_by_user_id=o1.id
    )

    transfer = service.initiate_ownership_transfer(
        organization_id=org_id,
        current_owner_id=o1.id,
        proposed_owner_id=proposed.id,
        reason="Transfer request",
    )

    rejected = service.record_transfer_approval(
        transfer_id=transfer.id,
        approver_user_id=o2.id,
        decision=ApprovalDecision.REJECTED,
        comments="Against NGO bylaws.",
    )
    assert rejected.status == TransferStatus.REJECTED.value

    # Trying to approve already rejected transfer fails
    with pytest.raises(InvalidOwnershipTransferError):
        service.record_transfer_approval(
            transfer_id=transfer.id,
            approver_user_id=o2.id,
            decision=ApprovalDecision.APPROVED,
        )


def test_invalid_role_and_scope_combinations(db_session: Session, governance_setup):
    """Ensures incompatible role and scope combinations are rejected."""
    service: GovernanceService = governance_setup["service"]
    id_svc: IdentityService = governance_setup["identity_service"]

    org_id = uuid4()
    branch_id = uuid4()
    governance_setup["org_validator"].register_branch(branch_id, org_id)

    inviter, _ = _create_test_user(id_svc, "inviter@ngo.org")

    # NGO_OWNER cannot have branch scope
    with pytest.raises(InvalidRoleScopeError):
        service.issue_invitation(
            organization_id=org_id,
            recipient_email="bad_scope1@ngo.org",
            intended_role=RoleCode.NGO_OWNER,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_id,
            branch_id=branch_id,
            invited_by_user_id=inviter.id,
        )

    # BRANCH_ADMIN cannot have organization scope
    with pytest.raises(InvalidRoleScopeError):
        service.issue_invitation(
            organization_id=org_id,
            recipient_email="bad_scope2@ngo.org",
            intended_role=RoleCode.BRANCH_ADMIN,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org_id,
            branch_id=None,
            invited_by_user_id=inviter.id,
        )
