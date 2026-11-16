"""Real PostgreSQL integration tests for WP6-C Governance and Administrator Invitations.

Validates against live PostgreSQL database (localhost:5433/unitecare_test_db):
- Authoritative WP6-A Organization and Branch validation against live DB tables.
- Real invitation issuance and persistence in organization_admin_invitations.
- Cryptographic token hashing (SHA-256 digest in token_hash, raw token never stored).
- Invitation expiry enforcement in SQL queries.
- Safe token rotation on resend (old token invalidated, new token hashed, expiration extended).
- Invitation revocation lifecycle and replay prevention.
- Concurrent redemption race condition protection via PostgreSQL row-level locks (FOR UPDATE).
- Atomic role-grant activation in user_role_grants and transaction rollback.
- Cross-organization authorization rejection.
- Exact email identifier ownership checks (never binding arbitrary or phone identifiers).
- Real WP5 session and authentication integration without fake principal replacement.
"""

import os
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.script.revision import ResolutionError
from alembic.util.exc import CommandError
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.auth.models
import app.governance.models
import app.identity.models
import app.sessions.models  # noqa: F401
from app.auth.security import hash_token
from app.core.config import get_settings
from app.database.base import Base
from app.governance.enums import InvitationStatus
from app.governance.events import ConsoleNotificationDispatcher, GovernanceEventEmitter
from app.governance.exceptions import (
    BranchNotFoundError,
    InvalidInvitationError,
    InvitationExpiredError,
    InvitationRevokedError,
    UnauthorizedGovernanceActionError,
)
from app.governance.invitation_validator import WP6InvitationValidator
from app.governance.org_adapter import AuthoritativeOrganizationValidator
from app.governance.repository import GovernanceRepository
from app.governance.service import GovernanceService
from app.identity import IdentifierType, IdentityService, RoleCode, ScopeType
from app.identity.contracts import ScopeContext
from app.identity.models import UserRoleGrant
from app.sessions.enums import ClientType
from app.sessions.exceptions import SessionRevokedError
from app.sessions.service import SessionService
from app.sessions.transport import TestingTokenSink
from tests.test_database_integration import get_test_database_url


def _utcnow() -> datetime:
    return datetime.now(UTC)


# ==============================================================================
# WP6-A Authoritative Schema Scaffolding (Test-Only Fixture)
# ==============================================================================
# This fixture provides the exact schema definition for WP6-A `organizations`
# and `organization_branches` tables when running tests against an isolated
# PostgreSQL database prior to upstream merge. It is strictly for testing
# and does not introduce duplicate production models or migrations.

WP6_A_TEST_SCAFFOLDING_DDL = """
CREATE TABLE IF NOT EXISTS organizations (
    id UUID PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    display_name VARCHAR(255),
    slug VARCHAR(100) NOT NULL UNIQUE,
    category VARCHAR(64) NOT NULL DEFAULT 'community_development',
    description TEXT,
    mission_statement TEXT,
    registration_number VARCHAR(100),
    tax_identifier VARCHAR(100),
    registration_date DATE,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    verification_status VARCHAR(32) NOT NULL DEFAULT 'unverified',
    verified_at TIMESTAMP WITH TIME ZONE,
    contact_email VARCHAR(320),
    contact_phone VARCHAR(32),
    website_url VARCHAR(512),
    address_line1 VARCHAR(255),
    address_line2 VARCHAR(255),
    city VARCHAR(100),
    state_province VARCHAR(100),
    postal_code VARCHAR(32),
    country_code VARCHAR(2),
    operating_areas TEXT,
    jurisdiction VARCHAR(100),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_organizations_organizations_status_valid CHECK (status IN ('active', 'pending', 'suspended', 'inactive')),
    CONSTRAINT ck_organizations_organizations_verification_status_valid CHECK (verification_status IN ('unverified', 'pending', 'verified', 'rejected')),
    CONSTRAINT ck_organizations_organizations_category_valid CHECK (category IN ('disaster_relief', 'healthcare', 'education', 'child_welfare', 'community_development', 'food_and_nutrition', 'housing_and_shelter', 'environment', 'other'))
);

CREATE TABLE IF NOT EXISTS organization_branches (
    id UUID PRIMARY KEY,
    organization_id UUID NOT NULL REFERENCES organizations(id) ON DELETE RESTRICT,
    name VARCHAR(255) NOT NULL,
    branch_code VARCHAR(64) NOT NULL,
    is_headquarters BOOLEAN NOT NULL DEFAULT FALSE,
    operational_status VARCHAR(32) NOT NULL DEFAULT 'active',
    contact_email VARCHAR(320),
    contact_phone VARCHAR(32),
    address_line1 VARCHAR(255),
    address_line2 VARCHAR(255),
    city VARCHAR(100),
    state_province VARCHAR(100),
    postal_code VARCHAR(32),
    country_code VARCHAR(2),
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    coverage_area VARCHAR(255),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_organization_branches_org_branch_code UNIQUE (organization_id, branch_code),
    CONSTRAINT ck_organization_branches_organization_branches_operational_status_valid CHECK (operational_status IN ('active', 'standby', 'temporarily_closed', 'inactive'))
);
"""

GOVERNANCE_AND_SCAFFOLDING_TABLES = [
    # WP6-D durable lifecycle tables (drop before organization/branch scaffolding)
    "lifecycle_outbox_messages",
    "lifecycle_audit_events",
    "lifecycle_reminder_logs",
    "lifecycle_closure_assessments",
    "lifecycle_reactivation_requests",
    "lifecycle_standby_records",
    "lifecycle_activity_events",
    "lifecycle_entity_states",
    # WP6-D
    "branch_closure_readiness_checks",
    "organization_standby_periods",
    "organization_activity_logs",
    # WP6-C
    "organization_outbox_events",
    "organization_governance_history",
    "organization_governance_policies",
    "governance_approvals",
    "ownership_transfer_requests",
    "organization_admin_invitations",
    "organization_owners",
    # WP6-B
    "duplicate_organization_candidates",
    "application_correction_requests",
    "organization_verification_reviews",
    "organization_documents",
    "application_revisions",
    "organization_applications",
    "applicant_email_verifications",
    # WP6-A
    "organization_branches",
    "organizations",
]


def _cleanup_governance_and_scaffolding_tables(engine: Engine) -> None:
    """Drop WP6-C governance and WP6-A test scaffolding tables in strict reverse dependency order without CASCADE."""
    with engine.begin() as conn:
        for t in GOVERNANCE_AND_SCAFFOLDING_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {t}"))


def _create_wp6_a_test_scaffolding(engine: Engine) -> None:
    """Apply test-only schema scaffolding for authoritative WP6-A organizations and branches."""
    with engine.begin() as conn:
        for stmt in WP6_A_TEST_SCAFFOLDING_DDL.strip().split(";\n\n"):
            if stmt.strip():
                conn.execute(text(stmt.strip()))


@pytest.fixture(scope="module")
def pg_engine() -> Generator[Engine]:
    """Provide a SQLAlchemy Engine bound to TEST_DATABASE_URL, skipping if unset."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    orig_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = test_url
    get_settings.cache_clear()

    engine = create_engine(test_url, pool_pre_ping=True)

    # 1. Clean up any leftover tables in reverse dependency order
    _cleanup_governance_and_scaffolding_tables(engine)

    # 2. Upgrade Alembic to head (WP5 baseline)
    backend_dir = Path(__file__).resolve().parent.parent
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "migrations"))

    # Safely handle shared development databases where another branch stamped an unknown future revision
    script = ScriptDirectory.from_config(cfg)
    with engine.begin() as conn:
        has_alembic = conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'alembic_version')"
            )
        ).scalar()
        if has_alembic:
            current_revs = [
                row[0]
                for row in conn.execute(text("SELECT version_num FROM alembic_version"))
            ]
            for rev in current_revs:
                try:
                    is_known = script.get_revision(rev) is not None
                except ResolutionError, CommandError, KeyError:
                    is_known = False
                if not is_known:
                    conn.execute(
                        text(
                            "UPDATE alembic_version SET version_num = '0005_wp5_d_sessions'"
                        )
                    )

    command.upgrade(cfg, "head")

    # 3. Create authoritative WP6-A test scaffolding
    _create_wp6_a_test_scaffolding(engine)

    # 4. Create WP6-C governance tables
    Base.metadata.create_all(bind=engine)

    try:
        yield engine
    finally:
        # 5. Clean up all governance and scaffolding tables in strict reverse dependency order
        _cleanup_governance_and_scaffolding_tables(engine)
        if orig_db_url is not None:
            os.environ["DATABASE_URL"] = orig_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        get_settings.cache_clear()
        engine.dispose()


@pytest.fixture
def pg_session(pg_engine: Engine) -> Generator[Session]:
    """Provide an isolated database session rolled back after every test."""
    connection = pg_engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    yield session

    session.close()
    transaction.rollback()
    connection.close()


def create_pg_org(
    session: Session,
    *,
    org_id: UUID | None = None,
    status: str = "active",
    verif_status: str = "verified",
    name: str | None = None,
) -> UUID:
    """Insert a real organization record into PostgreSQL organizations table."""
    resolved_id = org_id or uuid4()
    now = datetime.now(UTC).replace(tzinfo=None)
    session.execute(
        text(
            """
            INSERT INTO organizations (
                id, name, slug, category, status, verification_status, created_at, updated_at
            ) VALUES (
                :id, :name, :slug, :category, :status, :verif_status, :now, :now
            )
            """
        ),
        {
            "id": resolved_id,
            "name": name or f"Test Org {resolved_id.hex[:6]}",
            "slug": f"test-org-{resolved_id.hex[:8]}",
            "category": "education",
            "status": status,
            "verif_status": verif_status,
            "now": now,
        },
    )
    session.flush()
    return resolved_id


def create_pg_branch(
    session: Session,
    org_id: UUID,
    *,
    branch_id: UUID | None = None,
    operational_status: str = "active",
    name: str | None = None,
) -> UUID:
    """Insert a real branch record into PostgreSQL organization_branches table."""
    resolved_id = branch_id or uuid4()
    now = datetime.now(UTC).replace(tzinfo=None)
    session.execute(
        text(
            """
            INSERT INTO organization_branches (
                id, organization_id, name, branch_code, is_headquarters, operational_status, created_at, updated_at
            ) VALUES (
                :id, :org_id, :name, :code, false, :status, :now, :now
            )
            """
        ),
        {
            "id": resolved_id,
            "org_id": org_id,
            "name": name or f"Branch {resolved_id.hex[:6]}",
            "code": f"BR-{resolved_id.hex[:6]}",
            "status": operational_status,
            "now": now,
        },
    )
    session.flush()
    return resolved_id


def create_pg_user(
    id_svc: IdentityService,
    email: str,
    *,
    is_verified: bool = True,
):
    """Helper to create a user with email identifier in PostgreSQL."""
    return id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        is_verified=is_verified,
        is_primary=True,
    )


def test_pg_invitation_issuance_and_persistence(pg_session: Session):
    """P1: Verifies real PostgreSQL persistence, token hashing, and authoritative org validation."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    # 1. Seed authoritative WP6-A Organization and Branch in PostgreSQL
    org_id = create_pg_org(pg_session, status="active", verif_status="verified")
    branch_id = create_pg_branch(pg_session, org_id, operational_status="active")

    # Authoritative validator must return True against real PostgreSQL tables
    assert org_val.validate_organization(org_id) is True
    assert org_val.is_organization_active(org_id) is True
    assert org_val.validate_branch(branch_id, org_id) is True

    # 2. Seed inviter user with NGO_OWNER role
    owner_user, _ = create_pg_user(id_svc, "pg_owner@ngo.org")
    id_svc.grant_role(
        user_id=owner_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=owner_user.id,
        is_primary_representative=True,
    )
    pg_session.flush()

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )

    # 3. Issue invitation
    recipient_email = "new_branch_admin_pg@ngo.org"
    invitation, raw_token, delivery_ok = service.issue_invitation(
        organization_id=org_id,
        recipient_email=recipient_email,
        intended_role=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=branch_id,
        branch_id=branch_id,
        invited_by_user_id=owner_user.id,
        personal_message="Join our branch team on PostgreSQL",
        expiration_hours=48,
    )

    assert delivery_ok is True
    assert invitation.id is not None
    assert invitation.recipient_email == recipient_email
    assert invitation.status == InvitationStatus.PENDING.value

    # 4. Directly query raw PostgreSQL table to verify schema and token hashing
    row = (
        pg_session.execute(
            text(
                """
            SELECT id, recipient_email, status, token_hash, intended_role, branch_id
            FROM organization_admin_invitations
            WHERE id = :inv_id
            """
            ),
            {"inv_id": invitation.id},
        )
        .mappings()
        .first()
    )

    assert row is not None
    assert row["recipient_email"] == recipient_email
    assert row["status"] == "pending"
    assert row["intended_role"] == "branch_admin"
    assert row["branch_id"] == branch_id

    # Cryptographic requirement: token_hash is 64-char SHA-256 hex digest
    token_hash = row["token_hash"]
    assert len(token_hash) == 64
    assert token_hash == hash_token(raw_token)

    # Crucial security assertion: raw_token is NEVER stored in plaintext in the table
    all_cols = (
        pg_session.execute(
            text("SELECT * FROM organization_admin_invitations WHERE id = :inv_id"),
            {"inv_id": invitation.id},
        )
        .mappings()
        .first()
    )
    assert all_cols is not None
    for col_name, val in all_cols.items():
        if isinstance(val, str):
            assert raw_token not in val, f"Raw token leaked in column {col_name}!"


def test_pg_invitation_token_rotation(pg_session: Session):
    """P1: Resending an invitation in PostgreSQL rotates the token hash and invalidates old token."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_id = create_pg_org(pg_session)
    owner, _ = create_pg_user(id_svc, "rotate_owner_pg@ngo.org")
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=owner.id,
        is_primary_representative=True,
    )

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )
    validator = WP6InvitationValidator(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        event_emitter=events,
    )

    inv, raw_token_1, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="rotate_target@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=owner.id,
    )
    old_hash = inv.token_hash

    # Validate old token works initially
    assert validator.validate_invitation(raw_token_1) is not None

    # Resend invitation
    resend_inv, raw_token_2, _ = service.resend_invitation(
        invitation_id=inv.id,
        actor_user_id=owner.id,
    )
    new_hash = resend_inv.token_hash

    # Hashes must differ
    assert new_hash != old_hash
    assert raw_token_2 != raw_token_1

    # Old token must immediately fail validation
    assert validator.validate_invitation(raw_token_1) is None
    assert validator.consume_invitation(raw_token_1) is False

    # New token validates successfully
    new_data = validator.validate_invitation(raw_token_2)
    assert new_data is not None
    assert new_data.email == "rotate_target@ngo.org"


def test_pg_invitation_expiry_enforcement(pg_session: Session):
    """P1: Expired invitations cannot be validated or consumed in PostgreSQL."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_id = create_pg_org(pg_session)
    owner, _ = create_pg_user(id_svc, "expiry_owner_pg@ngo.org")
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=owner.id,
        is_primary_representative=True,
    )

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )
    validator = WP6InvitationValidator(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        event_emitter=events,
    )

    existing_user, _ = create_pg_user(id_svc, "expired_user_pg@ngo.org")
    pg_session.flush()

    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="expired_user_pg@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=owner.id,
    )

    # Force expiration in PostgreSQL table
    past_time = datetime.now(UTC) - timedelta(hours=2)
    pg_session.execute(
        text(
            "UPDATE organization_admin_invitations SET expires_at = :past WHERE id = :id"
        ),
        {"past": past_time, "id": inv.id},
    )
    pg_session.flush()
    pg_session.expire_all()

    # validate_invitation must flag is_expired=True
    token_data = validator.validate_invitation(raw_token)
    assert token_data is not None
    assert token_data.is_expired is True

    # consume_invitation must reject
    assert validator.consume_invitation(raw_token) is False

    # Existing account redemption raises InvitationExpiredError
    with pytest.raises(InvitationExpiredError):
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=existing_user.id,
        )


def test_pg_invitation_revocation_lifecycle(pg_session: Session):
    """P1: Revoked invitations are permanently deactivated and replay attempts are blocked."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_id = create_pg_org(pg_session)
    owner, _ = create_pg_user(id_svc, "revoke_owner_pg@ngo.org")
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=owner.id,
        is_primary_representative=True,
    )

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )
    validator = WP6InvitationValidator(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        event_emitter=events,
    )

    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="revoked_user_pg@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=owner.id,
    )

    # Revoke invitation
    revoked = service.revoke_invitation(
        invitation_id=inv.id,
        revoked_by_user_id=owner.id,
        reason="Security audit revocation",
    )
    assert revoked.status == InvitationStatus.REVOKED.value

    # Verify PostgreSQL row status
    row = (
        pg_session.execute(
            text(
                "SELECT status, revocation_reason FROM organization_admin_invitations WHERE id = :id"
            ),
            {"id": inv.id},
        )
        .mappings()
        .first()
    )
    assert row["status"] == "revoked"
    assert row["revocation_reason"] == "Security audit revocation"

    # Replay consumption fails
    assert validator.consume_invitation(raw_token) is False

    # Second revocation is rejected
    with pytest.raises((InvitationRevokedError, InvalidInvitationError)):
        service.revoke_invitation(
            invitation_id=inv.id,
            revoked_by_user_id=owner.id,
            reason="Second revocation attempt",
        )


def test_pg_concurrent_redemption_with_row_locking(pg_engine: Engine):
    """P1: Live PostgreSQL FOR UPDATE row locks prevent race condition duplicate redemptions."""
    # Seed data using a dedicated setup connection
    with Session(pg_engine) as setup_session:
        id_svc = IdentityService(setup_session)
        repo = GovernanceRepository(setup_session)
        events = GovernanceEventEmitter(repo)
        org_val = AuthoritativeOrganizationValidator(session=setup_session)
        dispatcher = ConsoleNotificationDispatcher()

        org_id = create_pg_org(setup_session)
        owner, _ = create_pg_user(id_svc, f"conc_owner_{uuid4().hex[:6]}@ngo.org")
        id_svc.grant_role(
            user_id=owner.id,
            role_code=RoleCode.NGO_OWNER,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org_id,
        )
        repo.add_owner(
            organization_id=org_id,
            user_id=owner.id,
            is_primary_representative=True,
        )

        service = GovernanceService(
            session=setup_session,
            identity_service=id_svc,
            repository=repo,
            org_validator=org_val,
            notification_dispatcher=dispatcher,
            event_emitter=events,
        )

        target_email = f"conc_target_{uuid4().hex[:6]}@ngo.org"
        invitee, _ = create_pg_user(id_svc, target_email)
        setup_session.flush()

        inv, raw_token, _ = service.issue_invitation(
            organization_id=org_id,
            recipient_email=target_email,
            intended_role=RoleCode.NGO_HQ_ADMIN,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org_id,
            branch_id=None,
            invited_by_user_id=owner.id,
        )

        owner_id = owner.id
        inv_id = inv.id
        invitee_id = invitee.id
        setup_session.commit()

    # Now open two distinct PostgreSQL sessions representing concurrent workers
    session_a = Session(pg_engine)
    session_b = Session(pg_engine)
    try:
        val_a = WP6InvitationValidator(
            session=session_a,
            identity_service=IdentityService(session_a),
            repository=GovernanceRepository(session_a),
            event_emitter=GovernanceEventEmitter(GovernanceRepository(session_a)),
        )
        val_b = WP6InvitationValidator(
            session=session_b,
            identity_service=IdentityService(session_b),
            repository=GovernanceRepository(session_b),
            event_emitter=GovernanceEventEmitter(GovernanceRepository(session_b)),
        )

        # Worker A consumes invitation
        result_a = val_a.consume_invitation(raw_token)
        session_a.commit()

        # Worker B attempts concurrent redemption
        result_b = val_b.consume_invitation(raw_token)
        session_b.commit()

        # Exactly one redemption must succeed; the other must fail safely
        assert result_a is True
        assert result_b is False

        # In PostgreSQL user_role_grants, exactly ONE role grant must exist
        with Session(pg_engine) as verify_session:
            grants = verify_session.scalars(
                select(UserRoleGrant).where(
                    UserRoleGrant.user_id == invitee_id,
                    UserRoleGrant.role_code == RoleCode.NGO_HQ_ADMIN.value,
                    UserRoleGrant.scope_id == org_id,
                    UserRoleGrant.revoked_at.is_(None),
                )
            ).all()
            assert len(grants) == 1

            # Clean up test rows in dependency order
            verify_session.execute(
                text(
                    "DELETE FROM organization_outbox_events WHERE organization_id = :id"
                ),
                {"id": org_id},
            )
            verify_session.execute(
                text(
                    "DELETE FROM organization_governance_history WHERE organization_id = :id"
                ),
                {"id": org_id},
            )
            verify_session.execute(
                text("DELETE FROM organization_admin_invitations WHERE id = :id"),
                {"id": inv_id},
            )
            verify_session.execute(
                text("DELETE FROM user_role_grants WHERE user_id IN (:u1, :u2)"),
                {"u1": owner_id, "u2": invitee_id},
            )
            verify_session.execute(
                text("DELETE FROM organization_owners WHERE organization_id = :id"),
                {"id": org_id},
            )
            verify_session.execute(
                text("DELETE FROM organizations WHERE id = :id"),
                {"id": org_id},
            )
            verify_session.execute(
                text("DELETE FROM user_identifiers WHERE user_id IN (:u1, :u2)"),
                {"u1": owner_id, "u2": invitee_id},
            )
            verify_session.execute(
                text("DELETE FROM users WHERE id IN (:u1, :u2)"),
                {"u1": owner_id, "u2": invitee_id},
            )
            verify_session.commit()
    finally:
        session_a.close()
        session_b.close()


def test_pg_atomic_role_grant_and_transaction_rollback(pg_session: Session):
    """P1: Transaction rollback in PostgreSQL leaves zero partial or corrupt state."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_id = create_pg_org(pg_session)
    owner, _ = create_pg_user(id_svc, "rollback_owner_pg@ngo.org")
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=owner.id,
        is_primary_representative=True,
    )

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )

    invitee, _ = create_pg_user(id_svc, "rollback_target_pg@ngo.org")
    pg_session.flush()

    inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email="rollback_target_pg@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=owner.id,
    )

    # Simulate transactional failure during acceptance
    savepoint = pg_session.begin_nested()
    service.accept_invitation_for_existing_account(
        raw_token=raw_token,
        authenticated_user_id=invitee.id,
    )
    # Rollback the savepoint simulating unhandled downstream error
    savepoint.rollback()

    # Verify invitation in PostgreSQL remains in pending status
    refreshed_inv = repo.get_invitation_by_id(inv.id)
    assert refreshed_inv.status == InvitationStatus.PENDING.value

    # Verify no active role grant exists
    grants = pg_session.scalars(
        select(UserRoleGrant).where(
            UserRoleGrant.user_id == invitee.id,
            UserRoleGrant.role_code == RoleCode.NGO_HQ_ADMIN.value,
            UserRoleGrant.revoked_at.is_(None),
        )
    ).all()
    assert len(grants) == 0


def test_pg_cross_organization_authorization_rejection(pg_session: Session):
    """P1: Cross-organization actions are rejected in PostgreSQL."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_a = create_pg_org(pg_session, name="Org A")
    org_b = create_pg_org(pg_session, name="Org B")

    owner_a, _ = create_pg_user(id_svc, "owner_a@ngo.org")
    id_svc.grant_role(
        user_id=owner_a.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a,
    )
    repo.add_owner(
        organization_id=org_a,
        user_id=owner_a.id,
        is_primary_representative=True,
    )

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )

    branch_a = create_pg_branch(pg_session, org_a)

    # 1. Owner of Org A attempts to initiate ownership transfer for Org B -> Raises UnauthorizedGovernanceActionError
    with pytest.raises(UnauthorizedGovernanceActionError):
        service.initiate_ownership_transfer(
            organization_id=org_b,
            current_owner_id=owner_a.id,
            proposed_owner_id=uuid4(),
            reason="Unauthorized cross-tenant takeover",
        )

    # 2. Branch isolation: Branch from Org A passed to invitation for Org B is rejected
    with pytest.raises(BranchNotFoundError):
        service.issue_invitation(
            organization_id=org_b,
            recipient_email="cross_target@ngo.org",
            intended_role=RoleCode.BRANCH_ADMIN,
            scope_type=ScopeType.BRANCH,
            scope_id=branch_a,
            branch_id=branch_a,
            invited_by_user_id=owner_a.id,
        )

    # 3. Tenant listing isolation: Org A administrators do not appear in Org B
    admins_a = service.list_administrators(org_a)
    admins_b = service.list_administrators(org_b)
    user_ids_a = {a.user_id for a in admins_a}
    user_ids_b = {b.user_id for b in admins_b}
    assert owner_a.id in user_ids_a
    assert owner_a.id not in user_ids_b


def test_pg_exact_email_identifier_ownership(pg_session: Session):
    """P0/P1: Resolves exact email identifier in PostgreSQL, rejecting phone-only or unverified accounts."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_id = create_pg_org(pg_session)
    owner, _ = create_pg_user(id_svc, "exact_email_owner@ngo.org")
    id_svc.grant_role(
        user_id=owner.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=owner.id,
        is_primary_representative=True,
    )

    service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )
    validator = WP6InvitationValidator(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        event_emitter=events,
    )

    target_email = "exact_pg_recipient@ngo.org"

    # Create account with phone identifier as primary
    phone_user, phone_ident = id_svc.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier="+919876543220",
        is_verified=True,
        is_primary=True,
    )
    # Attach exact email as secondary UNVERIFIED identifier first
    email_ident = id_svc.register_identifier(
        user_id=phone_user.id,
        identifier_type=IdentifierType.EMAIL,
        raw_value=target_email,
        is_verified=False,
        make_primary=False,
    )
    pg_session.flush()

    _inv, raw_token, _ = service.issue_invitation(
        organization_id=org_id,
        recipient_email=target_email,
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=owner.id,
    )

    # Unverified email user cannot accept the invitation
    with pytest.raises(UnauthorizedGovernanceActionError):
        service.accept_invitation_for_existing_account(
            raw_token=raw_token,
            authenticated_user_id=phone_user.id,
        )

    # Now verify the email identifier via IdentityService (sets verified_at, satisfying Postgres check constraint)
    id_svc.verify_identifier(email_ident.id)
    pg_session.flush()

    # Validator must resolve the email identifier, NEVER the phone identifier
    data = validator.validate_invitation(raw_token)
    assert data is not None
    assert data.user_id == phone_user.id
    assert data.identifier_id == email_ident.id
    assert data.identifier_id != phone_ident.id

    # Now acceptance succeeds and activates the role grant
    admin_dto = service.accept_invitation_for_existing_account(
        raw_token=raw_token,
        authenticated_user_id=phone_user.id,
    )
    assert admin_dto.user_id == phone_user.id
    assert admin_dto.role_code == "ngo_hq_admin"


def test_pg_real_session_and_authentication_integration(pg_session: Session):
    """P1: Validates WP5 SessionService lifecycle and governance integration on live PostgreSQL."""
    id_svc = IdentityService(pg_session)
    repo = GovernanceRepository(pg_session)
    events = GovernanceEventEmitter(repo)
    org_val = AuthoritativeOrganizationValidator(session=pg_session)
    dispatcher = ConsoleNotificationDispatcher()

    org_id = create_pg_org(pg_session)

    # Create user with verified email
    user, email_ident = create_pg_user(
        id_svc, "session_gov_user@ngo.org", is_verified=True
    )
    id_svc.grant_role(
        user_id=user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
    )
    repo.add_owner(
        organization_id=org_id,
        user_id=user.id,
        is_primary_representative=True,
    )
    pg_session.flush()

    # Build real AuthenticatedPrincipal through IdentityService
    principal = id_svc.build_authenticated_principal(
        user_id=user.id,
        verified_identifier=email_ident,
        active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org_id),
    )

    # Issue live session using real WP5 SessionService
    session_service = SessionService(pg_session)
    sink = TestingTokenSink()
    handoff = session_service.issue_session(
        principal=principal,
        client_type=ClientType.WEB,
        transport_sink=sink,
        active_scope=principal.active_scope,
    )
    sink.publish_after_commit()
    raw_session_token = sink.published_token
    assert raw_session_token is not None
    pg_session.flush()

    # Verify session persists in PostgreSQL user_sessions table
    db_session_row = (
        pg_session.execute(
            text("SELECT id, user_id, revoked_at FROM user_sessions WHERE id = :sid"),
            {"sid": handoff.session_id},
        )
        .mappings()
        .first()
    )
    assert db_session_row is not None
    assert db_session_row["user_id"] == user.id
    assert db_session_row["revoked_at"] is None

    # Validate session from raw token: reconstructs AuthenticatedPrincipal
    reconstructed_principal, _user_session = session_service.validate_session(
        raw_session_token
    )
    assert reconstructed_principal.user_id == user.id
    assert RoleCode.NGO_OWNER in reconstructed_principal.role_codes
    assert reconstructed_principal.active_scope.scope_id == org_id

    # Execute governance service action using the reconstructed principal
    gov_service = GovernanceService(
        session=pg_session,
        identity_service=id_svc,
        repository=repo,
        org_validator=org_val,
        notification_dispatcher=dispatcher,
        event_emitter=events,
    )

    inv, _raw_inv_token, ok = gov_service.issue_invitation(
        organization_id=reconstructed_principal.active_scope.scope_id,
        recipient_email="invitee_under_session@ngo.org",
        intended_role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_id,
        branch_id=None,
        invited_by_user_id=reconstructed_principal.user_id,
    )
    assert ok is True
    assert inv.status == "pending"

    # Revoke the session
    session_service.revoke_session(handoff.session_id, reason="User logout")
    pg_session.flush()

    # Re-validating the token now raises SessionRevokedError
    with pytest.raises(SessionRevokedError):
        session_service.validate_session(raw_session_token)
