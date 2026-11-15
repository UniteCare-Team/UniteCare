"""Tests for OrganizationService domain workflows (WP6-A)."""

from collections.abc import Generator
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.identity.contracts import AuthenticatedPrincipal, RoleGrantDTO, ScopeContext
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    RoleCode,
    ScopeType,
)
from app.organizations.enums import (
    BranchOperationalStatus,
)
from app.organizations.exceptions import (
    BranchNotFoundError,
    OrganizationNotFoundError,
)
from app.organizations.schemas import (
    BranchCreate,
    OrganizationCreate,
)
from app.organizations.service import OrganizationService


def _utcnow() -> datetime:
    return datetime.now(UTC)


@pytest.fixture
def service_engine() -> Generator[Engine]:
    """In-memory SQLite database for domain service tests."""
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
def service_session(service_engine: Engine) -> Generator[Session]:
    """Provide session for service testing."""
    factory = sessionmaker(bind=service_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_organization_slug_generation_and_collision(service_session: Session) -> None:
    """Service automatically slugifies name and resolves collisions with numeric suffixes."""
    service = OrganizationService(service_session)

    org1 = service.create_organization(
        OrganizationCreate(name="Doctors Without Borders")
    )
    service_session.flush()
    assert org1.slug == "doctors-without-borders"

    # Second organization with identical name gets suffix -1
    org2 = service.create_organization(
        OrganizationCreate(name="Doctors Without Borders")
    )
    service_session.flush()
    assert org2.slug == "doctors-without-borders-1"

    # Third organization gets suffix -2
    org3 = service.create_organization(
        OrganizationCreate(name="Doctors Without Borders")
    )
    service_session.flush()
    assert org3.slug == "doctors-without-borders-2"


def test_organization_summary_with_and_without_branches(
    service_session: Session,
) -> None:
    """Organization summary provides accurate branch counts and HQ status even with zero branches."""
    service = OrganizationService(service_session)

    org = service.create_organization(
        OrganizationCreate(
            name="Community Care Foundation",
            city="Pune",
            address_line1="123 Care Street",
        )
    )
    service_session.flush()

    # 1. Summary with zero branches
    summary_empty = service.get_organization_summary(org.id)
    assert summary_empty.organization.id == org.id
    assert summary_empty.branch_counts.total == 0
    assert summary_empty.branch_counts.active == 0
    assert summary_empty.has_headquarters is True  # Resolved via org address
    assert summary_empty.headquarters_city == "Pune"

    # 2. Add branches: 1 HQ active, 1 standby, 1 temporarily closed
    service.create_branch(
        org.id,
        BranchCreate(
            name="Pune Central HQ",
            branch_code="HQ-PUN",
            is_headquarters=True,
            city="Pune",
            operational_status=BranchOperationalStatus.ACTIVE,
        ),
    )
    service.create_branch(
        org.id,
        BranchCreate(
            name="Nashik Sub-center",
            branch_code="BR-NSK",
            is_headquarters=False,
            city="Nashik",
            operational_status=BranchOperationalStatus.STANDBY,
        ),
    )
    service.create_branch(
        org.id,
        BranchCreate(
            name="Nagpur Outreach",
            branch_code="BR-NAG",
            is_headquarters=False,
            city="Nagpur",
            operational_status=BranchOperationalStatus.TEMPORARILY_CLOSED,
        ),
    )
    service_session.flush()

    summary_populated = service.get_organization_summary(org.id)
    assert summary_populated.branch_counts.total == 3
    assert summary_populated.branch_counts.active == 1
    assert summary_populated.branch_counts.standby == 1
    assert summary_populated.branch_counts.temporarily_closed == 1
    assert summary_populated.branch_counts.inactive == 0
    assert summary_populated.has_headquarters is True
    assert summary_populated.headquarters_city == "Pune"


def test_get_user_primary_organization(service_session: Session) -> None:
    """Resolves caller's organization from NGO_HQ_ADMIN or BRANCH_ADMIN grants."""
    service = OrganizationService(service_session)

    org = service.create_organization(OrganizationCreate(name="Relief Org"))
    service_session.flush()

    branch = service.create_branch(
        org.id,
        BranchCreate(name="Branch A", branch_code="BR-A"),
    )
    service_session.flush()

    # Case A: NGO Admin with organization scope
    admin_grant = RoleGrantDTO(
        grant_id=uuid4(),
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org.id),
        granted_at=_utcnow(),
    )
    principal_admin = AuthenticatedPrincipal(
        user_id=uuid4(),
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.SESSION,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=None,
        grants=(admin_grant,),
        active_scope=None,
        authenticated_at=_utcnow(),
    )
    resolved_org = service.get_user_primary_organization(principal_admin)
    assert resolved_org is not None
    assert resolved_org.id == org.id

    # Case B: Branch Admin with branch scope
    branch_grant = RoleGrantDTO(
        grant_id=uuid4(),
        role_code=RoleCode.BRANCH_ADMIN,
        scope=ScopeContext(scope_type=ScopeType.BRANCH, scope_id=branch.id),
        granted_at=_utcnow(),
    )
    principal_branch_admin = AuthenticatedPrincipal(
        user_id=uuid4(),
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.SESSION,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=None,
        grants=(branch_grant,),
        active_scope=None,
        authenticated_at=_utcnow(),
    )
    resolved_branch_org = service.get_user_primary_organization(principal_branch_admin)
    assert resolved_branch_org is not None
    assert resolved_branch_org.id == org.id


def test_invalid_references_raise_not_found(service_session: Session) -> None:
    """Nonexistent organization or branch UUIDs raise domain NotFound errors."""
    service = OrganizationService(service_session)
    non_existent_id = uuid4()

    with pytest.raises(OrganizationNotFoundError):
        service.get_organization(non_existent_id)

    with pytest.raises(OrganizationNotFoundError):
        service.get_organization_by_slug("does-not-exist")

    with pytest.raises(BranchNotFoundError):
        service.get_branch(non_existent_id)

    with pytest.raises(OrganizationNotFoundError):
        service.create_branch(
            non_existent_id,
            BranchCreate(name="Ghost Branch", branch_code="BR-GHOST"),
        )
