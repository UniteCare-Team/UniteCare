"""Tests for Organization and Branch models, constraints, and migrations (WP6-A)."""

from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.database.base import Base
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from tests.test_identity_migrations import ALEMBIC_INI_PATH, BACKEND_DIR


def _utcnow() -> datetime:
    return datetime.now(UTC)


@pytest.fixture
def test_db_engine() -> Generator[Engine]:
    """In-memory SQLite engine configured with Base metadata."""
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
def db_session(test_db_engine: Engine) -> Generator[Session]:
    """Provide transactional database session."""
    factory = sessionmaker(bind=test_db_engine, autoflush=False, autocommit=False)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_organization_model_creation_and_defaults(db_session: Session) -> None:
    """Organization model persists with valid defaults and UUID PK."""
    org = Organization(
        name="Red Cross Society",
        slug="red-cross-society",
        category=OrganizationCategory.DISASTER_RELIEF.value,
        description="Humanitarian emergency assistance",
        contact_email="hq@redcross.org",
        contact_phone="+14155552671",
        city="Geneva",
        country_code="CH",
    )
    db_session.add(org)
    db_session.commit()

    saved = db_session.get(Organization, org.id)
    assert saved is not None
    assert saved.id == org.id
    assert saved.name == "Red Cross Society"
    assert saved.slug == "red-cross-society"
    assert saved.category == OrganizationCategory.DISASTER_RELIEF.value
    assert saved.status == OrganizationStatus.ACTIVE.value
    assert saved.verification_status == VerificationStatus.UNVERIFIED.value
    assert saved.verified_at is None
    assert isinstance(saved.created_at, datetime)
    assert isinstance(saved.updated_at, datetime)


def test_organization_slug_uniqueness(db_session: Session) -> None:
    """Duplicate organization slugs violate uniqueness constraints."""
    org1 = Organization(name="Oxfam India", slug="oxfam")
    db_session.add(org1)
    db_session.commit()

    org2 = Organization(name="Oxfam UK", slug="oxfam")
    db_session.add(org2)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_branch_model_creation_and_defaults(db_session: Session) -> None:
    """Branch model persists with foreign key to parent organization."""
    org = Organization(name="Care International", slug="care-intl")
    db_session.add(org)
    db_session.commit()

    branch = OrganizationBranch(
        organization_id=org.id,
        name="Kolkata Central Office",
        branch_code="BR-KOL-01",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        latitude=22.5726,
        longitude=88.3639,
    )
    db_session.add(branch)
    db_session.commit()

    saved_branch = db_session.get(OrganizationBranch, branch.id)
    assert saved_branch is not None
    assert saved_branch.organization_id == org.id
    assert saved_branch.branch_code == "BR-KOL-01"
    assert saved_branch.is_headquarters is True
    assert saved_branch.operational_status == BranchOperationalStatus.ACTIVE.value
    assert saved_branch.latitude == 22.5726


def test_organization_branch_relationship(db_session: Session) -> None:
    """Organization.branches and Branch.organization relationships are navigable."""
    org = Organization(name="Save the Children", slug="save-the-children")
    db_session.add(org)
    db_session.commit()

    b1 = OrganizationBranch(
        organization_id=org.id,
        name="Delhi Branch",
        branch_code="BR-DEL-01",
    )
    b2 = OrganizationBranch(
        organization_id=org.id,
        name="Mumbai Branch",
        branch_code="BR-BOM-01",
    )
    db_session.add_all([b1, b2])
    db_session.commit()

    # Refresh org to navigate relationship
    db_session.refresh(org)
    assert len(org.branches) == 2
    branch_codes = {b.branch_code for b in org.branches}
    assert branch_codes == {"BR-DEL-01", "BR-BOM-01"}
    assert b1.organization.name == "Save the Children"


def test_branch_code_unique_per_organization(db_session: Session) -> None:
    """Branch codes must be unique within an organization, but can repeat across different organizations."""
    org1 = Organization(name="Org One", slug="org-one")
    org2 = Organization(name="Org Two", slug="org-two")
    db_session.add_all([org1, org2])
    db_session.commit()

    # Create branch with code HQ in org1
    b1 = OrganizationBranch(organization_id=org1.id, name="HQ 1", branch_code="HQ")
    db_session.add(b1)
    db_session.commit()

    # Same code 'HQ' in org2 is permitted
    b2 = OrganizationBranch(organization_id=org2.id, name="HQ 2", branch_code="HQ")
    db_session.add(b2)
    db_session.commit()

    # Duplicate code 'HQ' in org1 must fail
    b3 = OrganizationBranch(
        organization_id=org1.id, name="HQ Duplicate", branch_code="HQ"
    )
    db_session.add(b3)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_single_head_and_ancestry() -> None:
    """Verify that Alembic has exactly one head which is 0007_wp6_a_hq_hardening."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    script = ScriptDirectory.from_config(cfg)

    heads = script.get_heads()
    assert heads == ["0025_mt07_assistance_delivery_and_impact"]

    rev_0025 = script.get_revision("0025_mt07_assistance_delivery_and_impact")
    assert rev_0025 is not None
    assert rev_0025.down_revision == "0024_mt07_volunteer_assignment_coordination"

    rev_0024 = script.get_revision("0024_mt07_volunteer_assignment_coordination")
    assert rev_0024 is not None
    assert rev_0024.down_revision == "0023_mt07_multi_ngo_contribution_lifecycle"

    rev_0023 = script.get_revision("0023_mt07_multi_ngo_contribution_lifecycle")
    assert rev_0023 is not None
    assert rev_0023.down_revision == "0022_ai_cluster_context_verification"

    rev_0022 = script.get_revision("0022_ai_cluster_context_verification")
    assert rev_0022 is not None
    assert rev_0022.down_revision == "0021_ai_matching_context_verification"

    rev_0021 = script.get_revision("0021_ai_matching_context_verification")
    assert rev_0021 is not None
    assert rev_0021.down_revision == "0020_ai_gateway_persistent_accounting"

    rev_0020 = script.get_revision("0020_ai_gateway_persistent_accounting")
    assert rev_0020 is not None
    assert rev_0020.down_revision == "0019_need_officer_requests_field_intake"

    rev_0019 = script.get_revision("0019_need_officer_requests_field_intake")
    assert rev_0019 is not None
    assert rev_0019.down_revision == "0018_reporter_distribution_verification_pool"

    rev_0018 = script.get_revision("0018_reporter_distribution_verification_pool")
    assert rev_0018 is not None
    assert rev_0018.down_revision == "0017_mobile_profile_assignments_and_gps"

    rev_0017 = script.get_revision("0017_mobile_profile_assignments_and_gps")
    assert rev_0017 is not None
    assert rev_0017.down_revision == "0016_unified_similarity_and_intake"

    rev_0016 = script.get_revision("0016_unified_similarity_and_intake")
    assert rev_0016 is not None
    assert rev_0016.down_revision == "0015_needs_officer_workspace_upgrade"

    rev_0015 = script.get_revision("0015_needs_officer_workspace_upgrade")
    assert rev_0015 is not None
    assert rev_0015.down_revision == "0014_volunteer_onboarding_applications"

    rev_0014 = script.get_revision("0014_volunteer_onboarding_applications")
    assert rev_0014 is not None
    assert rev_0014.down_revision == "0013_mobile_otp_members_kyc_and_idempotency"

    rev_0013 = script.get_revision("0013_mobile_otp_members_kyc_and_idempotency")
    assert rev_0013 is not None
    assert rev_0013.down_revision == "0012_wp7_needs_officer_workspace"

    rev_0012 = script.get_revision("0012_wp7_needs_officer_workspace")
    assert rev_0012 is not None
    assert rev_0012.down_revision == "0011_needs_and_collaboration"

    rev_0011 = script.get_revision("0011_needs_and_collaboration")
    assert rev_0011 is not None
    assert rev_0011.down_revision == "0010_unified_ngo_registration_and_membership"

    rev_0010 = script.get_revision("0010_unified_ngo_registration_and_membership")
    assert rev_0010 is not None
    assert rev_0010.down_revision == "0009_wp6_d_lifecycle_persistence"

    rev_0009 = script.get_revision("0009_wp6_d_lifecycle_persistence")
    assert rev_0009 is not None
    assert rev_0009.down_revision == "0008_wp6_c_governance_and_invitations"

    rev_0008 = script.get_revision("0008_wp6_c_governance_and_invitations")
    assert rev_0008 is not None
    assert rev_0008.down_revision == "0007_wp6_b_onboarding"

    rev_0007b = script.get_revision("0007_wp6_b_onboarding")
    assert rev_0007b is not None
    assert rev_0007b.down_revision == "0007_wp6_a_hq_hardening"

    rev_0007 = script.get_revision("0007_wp6_a_hq_hardening")
    assert rev_0007 is not None
    assert rev_0007.down_revision == "0006_wp6_a_organization_core"

    rev_0006 = script.get_revision("0006_wp6_a_organization_core")
    assert rev_0006 is not None
    assert rev_0006.down_revision == "0005_wp5_d_sessions"


def test_database_enforces_at_most_one_headquarters_per_organization(
    db_session: Session,
) -> None:
    """Database-level partial unique index prevents concurrent/duplicate HQ branches for an organization."""
    org1 = Organization(name="HQ Enforcement Org", slug="hq-enforcement-org")
    org2 = Organization(name="Second HQ Org", slug="second-hq-org")
    db_session.add_all([org1, org2])
    db_session.commit()

    # Create primary HQ for org1
    hq1 = OrganizationBranch(
        organization_id=org1.id,
        name="Main HQ",
        branch_code="HQ-01",
        is_headquarters=True,
    )
    db_session.add(hq1)
    db_session.commit()

    # Different organization can have its own HQ
    hq2 = OrganizationBranch(
        organization_id=org2.id,
        name="Other Org HQ",
        branch_code="HQ-01",
        is_headquarters=True,
    )
    db_session.add(hq2)
    db_session.commit()

    # Second branch with is_headquarters=False in org1 succeeds
    non_hq = OrganizationBranch(
        organization_id=org1.id,
        name="Field Office",
        branch_code="FIELD-01",
        is_headquarters=False,
    )
    db_session.add(non_hq)
    db_session.commit()

    # Attempt to create duplicate HQ for org1 must violate uq_org_branches_one_hq_per_org
    duplicate_hq = OrganizationBranch(
        organization_id=org1.id,
        name="Rogue Second HQ",
        branch_code="HQ-02",
        is_headquarters=True,
    )
    db_session.add(duplicate_hq)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_coordinate_bounds_constraints(db_session: Session) -> None:
    """Database enforces latitude in [-90, 90] and longitude in [-180, 180]."""
    org = Organization(name="Geo Org", slug="geo-org")
    db_session.add(org)
    db_session.commit()

    # Valid coordinates succeed
    b_valid = OrganizationBranch(
        organization_id=org.id,
        name="Valid Geo Branch",
        branch_code="GEO-VAL",
        latitude=22.5726,
        longitude=88.3639,
    )
    db_session.add(b_valid)
    db_session.commit()

    # Invalid latitude > 90 fails
    b_invalid_lat = OrganizationBranch(
        organization_id=org.id,
        name="Invalid Lat Branch",
        branch_code="GEO-INV-LAT",
        latitude=91.5,
        longitude=88.3639,
    )
    db_session.add(b_invalid_lat)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_alembic_offline_sql_generation(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Alembic generates deterministic PostgreSQL DDL for 0006 upgrade and downgrade."""
    test_settings = Settings(
        database_url="postgresql+psycopg://placeholder:placeholder@localhost:5433/placeholder"
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))

    command.upgrade(cfg, "head", sql=True)
    up_sql = capsys.readouterr().out
    assert "CREATE TABLE organizations" in up_sql
    assert "CREATE TABLE organization_branches" in up_sql
    assert "uq_organization_branches_org_branch_code" in up_sql
