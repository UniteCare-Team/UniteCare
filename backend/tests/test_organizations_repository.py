"""Tests for OrganizationRepository and BranchRepository (WP6-A)."""

from collections.abc import Generator
from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
)
from app.organizations.exceptions import (
    DuplicateBranchCodeError,
    DuplicateOrganizationSlugError,
    HeadquartersAlreadyExistsError,
)
from app.organizations.repository import BranchRepository, OrganizationRepository


@pytest.fixture
def repo_engine() -> Generator[Engine]:
    """Isolated SQLite engine."""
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
def repo_session(repo_engine: Engine) -> Generator[Session]:
    """Provide session for repo testing."""
    factory = sessionmaker(bind=repo_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_create_and_get_organization(repo_session: Session) -> None:
    """Repository creates and retrieves an organization by ID, slug, and reg number."""
    repo = OrganizationRepository(repo_session)
    org = repo.create_organization(
        name="Global Hope Network",
        slug="global-hope",
        category=OrganizationCategory.COMMUNITY_DEVELOPMENT,
        registration_number="REG-GH-2026-001",
        tax_identifier="TAX-998877",
        registration_date=date(2020, 1, 15),
        contact_email="info@globalhope.org",
        contact_phone="+14155551234",
        city="San Francisco",
        state_province="CA",
        country_code="US",
    )
    repo_session.flush()

    assert org.id is not None
    assert org.name == "Global Hope Network"

    by_id = repo.get_by_id(org.id)
    assert by_id is not None
    assert by_id.slug == "global-hope"

    by_slug = repo.get_by_slug("global-hope")
    assert by_slug is not None
    assert by_slug.id == org.id

    by_reg = repo.get_by_registration_number("REG-GH-2026-001")
    assert by_reg is not None
    assert by_reg.id == org.id


def test_duplicate_slug_raises_domain_error(repo_session: Session) -> None:
    """Attempting to create duplicate slug raises DuplicateOrganizationSlugError."""
    repo = OrganizationRepository(repo_session)
    repo.create_organization(name="First Org", slug="unique-slug")
    repo_session.flush()

    with pytest.raises(DuplicateOrganizationSlugError):
        repo.create_organization(name="Second Org", slug="unique-slug")


def test_advisory_duplicate_registration_logging(
    repo_session: Session, caplog: pytest.LogCaptureFixture
) -> None:
    """Duplicate registration numbers trigger advisory audit notice without hard failure across jurisdictions."""
    import logging

    repo = OrganizationRepository(repo_session)
    org1 = repo.create_organization(
        name="Org Alpha",
        slug="org-alpha",
        registration_number="CHARITY-12345",
        jurisdiction="US-CA",
    )
    repo_session.flush()

    with caplog.at_level(logging.WARNING):
        org2 = repo.create_organization(
            name="Org Beta",
            slug="org-beta",
            registration_number="CHARITY-12345",
            jurisdiction="IN-WB",
        )
        repo_session.flush()

    assert org1.id != org2.id
    assert org2.registration_number == "CHARITY-12345"
    # Verify advisory notice was logged without leaking raw credentials/PII
    assert any(
        "Advisory duplicate registration number detected" in r.message
        for r in caplog.records
    )
    assert not any("CHARITY-12345" in r.message for r in caplog.records)


def test_list_and_count_organizations(repo_session: Session) -> None:
    """List organizations supports status, category filtering, search, and pagination."""
    repo = OrganizationRepository(repo_session)
    for i in range(5):
        repo.create_organization(
            name=f"Relief Care {i}",
            slug=f"relief-care-{i}",
            category=OrganizationCategory.DISASTER_RELIEF,
            status=OrganizationStatus.ACTIVE,
        )
    for i in range(3):
        repo.create_organization(
            name=f"Health Clinic {i}",
            slug=f"health-clinic-{i}",
            category=OrganizationCategory.HEALTHCARE,
            status=OrganizationStatus.PENDING,
        )
    repo_session.flush()

    all_orgs = repo.list_organizations(skip=0, limit=20)
    assert len(all_orgs) == 8
    assert repo.count_organizations() == 8

    # Filter by category
    relief_orgs = repo.list_organizations(
        category=OrganizationCategory.DISASTER_RELIEF.value
    )
    assert len(relief_orgs) == 5
    assert (
        repo.count_organizations(category=OrganizationCategory.DISASTER_RELIEF.value)
        == 5
    )

    # Filter by status
    pending_orgs = repo.list_organizations(status=OrganizationStatus.PENDING.value)
    assert len(pending_orgs) == 3

    # Search
    search_results = repo.list_organizations(search="clinic")
    assert len(search_results) == 3


def test_update_organization(repo_session: Session) -> None:
    """Repository updates permitted organization profile fields and timestamps."""
    repo = OrganizationRepository(repo_session)
    org = repo.create_organization(name="Old Name", slug="old-name")
    repo_session.flush()

    updated = repo.update_organization(
        org,
        name="New Legal Name",
        display_name="New Display Name",
        city="Kolkata",
        country_code="IN",
    )
    repo_session.flush()

    assert updated.name == "New Legal Name"
    assert updated.display_name == "New Display Name"
    assert updated.city == "Kolkata"
    assert updated.country_code == "IN"


def test_branch_repository_crud_and_hq(repo_session: Session) -> None:
    """BranchRepository creates, retrieves, and updates branches, enforcing HQ rules."""
    org_repo = OrganizationRepository(repo_session)
    branch_repo = BranchRepository(repo_session)

    org = org_repo.create_organization(name="Habitat Humanity", slug="habitat")
    repo_session.flush()

    # 1. Create Headquarters branch
    hq_branch = branch_repo.create_branch(
        organization_id=org.id,
        name="Main HQ",
        branch_code="HQ",
        is_headquarters=True,
        city="Delhi",
    )
    repo_session.flush()

    assert hq_branch.id is not None
    assert hq_branch.is_headquarters is True

    found_hq = branch_repo.get_headquarters_branch(org.id)
    assert found_hq is not None
    assert found_hq.id == hq_branch.id

    # 2. Creating another HQ branch in same org raises HeadquartersAlreadyExistsError
    with pytest.raises(HeadquartersAlreadyExistsError):
        branch_repo.create_branch(
            organization_id=org.id,
            name="Second HQ",
            branch_code="HQ-2",
            is_headquarters=True,
        )

    # 3. Create regular operational branch
    b2 = branch_repo.create_branch(
        organization_id=org.id,
        name="Mumbai Regional",
        branch_code="BR-MUM-01",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.STANDBY,
    )
    repo_session.flush()

    # 4. Duplicate branch code in same org raises DuplicateBranchCodeError
    with pytest.raises(DuplicateBranchCodeError):
        branch_repo.create_branch(
            organization_id=org.id,
            name="Duplicate Code",
            branch_code="BR-MUM-01",
        )

    # 5. List branches
    branches = branch_repo.list_branches_by_organization(org.id)
    assert len(branches) == 2
    # HQ branch should be ordered first
    assert branches[0].is_headquarters is True

    # 6. Status summary
    summary = branch_repo.get_branch_status_summary(org.id)
    assert summary["total"] == 2
    assert summary[BranchOperationalStatus.ACTIVE.value] == 1
    assert summary[BranchOperationalStatus.STANDBY.value] == 1
    assert summary[BranchOperationalStatus.TEMPORARILY_CLOSED.value] == 0

    # 7. Update branch status
    branch_repo.update_branch_status(b2, BranchOperationalStatus.ACTIVE)
    repo_session.flush()
    assert b2.operational_status == BranchOperationalStatus.ACTIVE.value
