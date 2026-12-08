"""Comprehensive backend tests for Community Needs, Need Pool, My Active Needs,
Multi-NGO Collaboration, Authorization, Privacy, Dashboard Counts, and Migration 0011.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.governance.enums import OwnerStatus
from app.governance.models import OrganizationOwner
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.identity.models import UserAccount
from app.main import create_app
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite:///:memory:",
        csrf_secret_key="test-csrf-secret-key-at-least-32-bytes-long!!",
        csrf_trusted_origins=["https://testserver", "http://testserver"],
        expose_test_tokens=True,
    )


@pytest.fixture
def db_session(test_settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.ngo_onboarding.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.governance.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.sessions.dependencies.get_settings", lambda: test_settings)

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session: Session, test_settings: Settings) -> TestClient:
    app = create_app()

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app, base_url="https://testserver")


def _issue_bearer(
    session: Session,
    test_settings: Settings,
    user: UserAccount,
    ident,
    *,
    active_scope: ScopeContext | None = None,
    assurance_level: AuthAssuranceLevel = AuthAssuranceLevel.AAL1,
    mfa_verified: bool = False,
) -> str:
    identity_service = IdentityService(session)
    principal = identity_service.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        active_scope=active_scope,
        assurance_level=assurance_level,
        mfa_verified=mfa_verified,
    )
    session_service = SessionService(session=session, settings=test_settings)
    sink = MobileMemoryTokenSink()
    session_service.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return token


def _create_verified_org(
    session: Session,
    *,
    name: str,
    status: OrganizationStatus = OrganizationStatus.ACTIVE,
    verification: VerificationStatus = VerificationStatus.VERIFIED,
) -> tuple[Organization, OrganizationBranch, OrganizationBranch]:
    slug = f"org-{uuid4().hex[:8]}"
    org = Organization(
        name=name,
        display_name=name,
        slug=slug,
        category=OrganizationCategory.DISASTER_RELIEF.value,
        registration_number=f"REG-{uuid4().hex[:6].upper()}",
        status=status.value,
        verification_status=verification.value,
        verified_at=(
            datetime.now(UTC) if verification == VerificationStatus.VERIFIED else None
        ),
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add(org)
    session.flush()

    hq = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ",
        branch_code="HQ",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    regional = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} South Branch",
        branch_code="SOUTH-01",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.STANDBY.value,
        city="Howrah",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add_all([hq, regional])
    session.commit()
    return org, hq, regional


def _create_actor(
    session: Session,
    test_settings: Settings,
    *,
    role: RoleCode | None = None,
    scope_type: ScopeType = ScopeType.PLATFORM,
    scope_id=None,
    account_status: AccountStatus = AccountStatus.ACTIVE,
    make_owner_of_org_id=None,
) -> tuple[UserAccount, str]:
    identity_service = IdentityService(session)
    user, ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"user-{uuid4().hex[:8]}@unitecare.org",
        status=account_status,
        full_name="Test Actor",
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
    if role is not None:
        identity_service.grant_role(
            user_id=user.id,
            role_code=role,
            scope_type=scope_type,
            scope_id=scope_id,
        )
    if make_owner_of_org_id is not None:
        session.add(
            OrganizationOwner(
                organization_id=make_owner_of_org_id,
                user_id=user.id,
                status=OwnerStatus.ACTIVE.value,
                is_primary_representative=True,
            )
        )
    session.commit()
    active_scope = (
        ScopeContext(scope_type=scope_type, scope_id=scope_id)
        if role is not None
        else None
    )
    token = _issue_bearer(
        session,
        test_settings,
        user,
        ident,
        active_scope=active_scope,
        assurance_level=(
            AuthAssuranceLevel.AAL2
            if role == RoleCode.PLATFORM_ADMIN
            else AuthAssuranceLevel.AAL1
        ),
        mfa_verified=role == RoleCode.PLATFORM_ADMIN,
    )
    return user, token


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_alembic_0011_upgrade_downgrade_reupgrade_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify migration 0011 creates and drops community_needs and need_collaborations cleanly."""
    db_file = tmp_path / "needs_migration_test.sqlite3"
    db_url = f"sqlite+pysqlite:///{db_file}"
    sqlite_settings = Settings(database_url=db_url, migration_database_url=db_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: sqlite_settings)
    monkeypatch.setattr(
        "app.database.engine.normalize_database_url",
        lambda raw_url: str(raw_url),
    )

    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))

    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert "community_needs" in tables
    assert "need_collaborations" in tables
    indexes = {idx["name"] for idx in inspector.get_indexes("need_collaborations")}
    assert "uq_need_collaborations_active_org_need" in indexes
    engine.dispose()

    command.downgrade(cfg, "0010_unified_ngo_registration_and_membership")
    engine = create_engine(db_url)
    tables_after_down = set(inspect(engine).get_table_names())
    assert "community_needs" not in tables_after_down
    assert "need_collaborations" not in tables_after_down
    engine.dispose()

    command.upgrade(cfg, "head")
    engine = create_engine(db_url)
    tables_after_reup = set(inspect(engine).get_table_names())
    assert "community_needs" in tables_after_reup
    assert "need_collaborations" in tables_after_reup
    engine.dispose()


def test_full_multi_ngo_needs_lifecycle_and_dashboard_counts(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Verify Need Pool, privacy/source disclosure, non-exclusive multi-NGO collaboration,
    distinct overall vs NGO contribution statuses, My Active Needs, and real dashboard counts.
    """
    org_a, hq_a, _ = _create_verified_org(db_session, name="Coastal Relief Trust")
    org_b, hq_b, _ = _create_verified_org(db_session, name="Sundarban Care Society")

    _, ngo_a_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
        make_owner_of_org_id=org_a.id,
    )
    _, ngo_b_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_b.id,
        make_owner_of_org_id=org_b.id,
    )
    _, reporter_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.FIELD_REPORTER,
        scope_type=ScopeType.PLATFORM,
    )
    _, admin_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.PLATFORM_ADMIN,
        scope_type=ScopeType.PLATFORM,
    )

    # 1. Field Reporter submits an undisclosed need; NGO A submits a disclosed need
    need_from_reporter_res = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Clean drinking water for Ward 12 flood shelter",
            "description": "Community relief camp requires safe bottled drinking water and ORS packets.",
            "category": "disaster_relief",
            "urgency": "critical",
            "locality": "Ward 12",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "required_resources": [
                {"name": "Drinking Water", "quantity": 500, "unit": "liters"},
                {"name": "ORS Packets", "quantity": 300, "unit": "packs"},
            ],
            "disclose_source": False,
            "timeframe_label": "Within 24 hours",
        },
    )
    assert need_from_reporter_res.status_code == 201, need_from_reporter_res.text
    need_1 = need_from_reporter_res.json()
    need_1_id = need_1["id"]
    assert need_1["status"] == "open"
    assert (
        need_1["source_type"] == "field_reporter"
    )  # undisclosed only to non-admin/non-owner

    need_from_ngo_a_res = client.post(
        "/api/v1/needs",
        headers=_headers(ngo_a_token),
        json={
            "title": "Mobile medical clinic supplies for South 24 Parganas",
            "description": "Primary health checkup kits and essential first-aid consumables required.",
            "category": "healthcare",
            "urgency": "high",
            "locality": "Canning Block",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "required_resources": [
                {"name": "First-Aid Kits", "quantity": 40, "unit": "kits"}
            ],
            "disclose_source": True,
            "target_date": "2026-12-20",
        },
    )
    assert need_from_ngo_a_res.status_code == 201
    need_2_id = need_from_ngo_a_res.json()["id"]

    # 1b. Unverified field reporter need MUST NOT appear in the Verified Need Pool yet
    pre_verify_pool = client.get("/api/v1/needs/pool", headers=_headers(ngo_b_token))
    assert pre_verify_pool.status_code == 200
    pre_ids = {item["id"] for item in pre_verify_pool.json()["items"]}
    assert need_1_id not in pre_ids
    assert need_2_id in pre_ids

    # NGO A verifies legitimacy and releases need_1 into the Verified Need Pool
    verify_res = client.post(
        f"/api/v1/needs/{need_1_id}/verify",
        headers=_headers(ngo_a_token),
        json={
            "decision": "verify",
            "notes": "Confirmed shelter requirement on ground.",
        },
    )
    assert verify_res.status_code == 200, verify_res.text
    release_res = client.post(
        f"/api/v1/needs/{need_1_id}/release",
        headers=_headers(ngo_a_token),
        json={
            "reason": "Verified legitimate; opening to partner NGOs in the verified pool."
        },
    )
    assert release_res.status_code == 200, release_res.text

    # 2. NGO B browses Need Pool -> sees undisclosed source hidden on need_1 and disclosed org name on need_2
    pool_res = client.get("/api/v1/needs/pool", headers=_headers(ngo_b_token))
    assert pool_res.status_code == 200
    pool_data = pool_res.json()
    assert pool_data["total"] == 2
    by_id = {item["id"]: item for item in pool_data["items"]}
    assert by_id[need_1_id]["source_disclosed"] is False
    assert by_id[need_1_id]["source_label"] is None
    assert by_id[need_1_id]["source_type"] is None
    assert by_id[need_2_id]["source_disclosed"] is True
    assert by_id[need_2_id]["submitting_organization_name"] == "Coastal Relief Trust"

    # Search and category filters work cleanly
    filtered_res = client.get(
        "/api/v1/needs/pool",
        headers=_headers(ngo_b_token),
        params={"category": "disaster_relief", "search": "Ward 12"},
    )
    assert filtered_res.status_code == 200
    assert filtered_res.json()["total"] == 1
    assert filtered_res.json()["items"][0]["id"] == need_1_id

    # 3. NGO A requests collaboration on need_1 -> status MUST be 'requested' (NOT auto-approved!)
    collab_a_res = client.post(
        f"/api/v1/needs/{need_1_id}/collaborations",
        headers=_headers(ngo_a_token),
        json={
            "proposed_contribution": "Delivering 250 liters of clean drinking water from HQ depot.",
            "branch_id": str(hq_a.id),
        },
    )
    assert collab_a_res.status_code == 201, collab_a_res.text
    collab_a = collab_a_res.json()
    assert collab_a["status"] == "requested"
    assert collab_a["committed_at"] is None

    # Duplicate collaboration request by NGO A MUST be rejected with 409 Conflict
    dup_res = client.post(
        f"/api/v1/needs/{need_1_id}/collaborations",
        headers=_headers(ngo_a_token),
        json={"proposed_contribution": "Duplicate attempt by NGO A."},
    )
    assert dup_res.status_code == 409

    # Pending 'requested' collaboration MUST NOT appear in My Active Needs!
    active_a_before = client.get("/api/v1/needs/active", headers=_headers(ngo_a_token))
    assert active_a_before.status_code == 200
    assert active_a_before.json()["total"] == 0

    # Dashboard reflects real counts: 2 in pool, 0 active, 1 pending collaboration request, 1 active / 1 standby branch
    dash_a_before = client.get(
        f"/api/v1/organizations/{org_a.id}/dashboard",
        headers=_headers(ngo_a_token),
    )
    assert dash_a_before.status_code == 200
    op_a = dash_a_before.json()["operational_summary"]
    assert op_a["active_branches_count"] == 1
    assert op_a["standby_branches_count"] == 1
    assert op_a["total_branches_count"] == 2
    assert op_a["need_pool_count"] == 2
    assert op_a["active_needs_count"] == 0
    assert op_a["pending_collaboration_requests_count"] == 1
    mod_keys = {m["key"]: m["enabled"] for m in op_a["permitted_modules"]}
    assert mod_keys["need_pool"] is True
    assert mod_keys["active_needs"] is True

    # NGO B MUST NOT see NGO A's pending unapproved collaboration request on need_1
    detail_b = client.get(
        f"/api/v1/needs/{need_1_id}", headers=_headers(ngo_b_token)
    ).json()
    assert detail_b["active_collaborators_count"] == 0
    assert detail_b["incoming_collaboration_requests"] == []

    # 4. Platform Admin approves NGO A's collaboration -> accepted; need moves to partially_committed
    approve_a = client.post(
        f"/api/v1/needs/{need_1_id}/collaborations/{collab_a['id']}/review",
        headers=_headers(admin_token),
        json={"decision": "approve", "decision_reason": "Verified capacity."},
    )
    assert approve_a.status_code == 200
    assert approve_a.json()["status"] == "accepted"

    # 5. NGO B ALSO requests collaboration on the SAME need_1 -> approved -> shared multi-NGO need!
    collab_b_res = client.post(
        f"/api/v1/needs/{need_1_id}/collaborations",
        headers=_headers(ngo_b_token),
        json={
            "proposed_contribution": "Providing 300 ORS packets and 250 liters water.",
            "branch_id": str(hq_b.id),
        },
    )
    assert collab_b_res.status_code == 201
    collab_b = collab_b_res.json()

    approve_b = client.post(
        f"/api/v1/needs/{need_1_id}/collaborations/{collab_b['id']}/review",
        headers=_headers(admin_token),
        json={"decision": "approve", "decision_reason": "Approved for joint relief."},
    )
    assert approve_b.status_code == 200
    assert approve_b.json()["status"] == "accepted"

    # 6. NGO A starts work and updates progress -> overall need status moves to in_progress,
    # while NGO B's own contribution status stays 'accepted' (clear separation!)
    start_a = client.patch(
        f"/api/v1/needs/{need_1_id}/collaborations/{collab_a['id']}",
        headers=_headers(ngo_a_token),
        json={
            "status": "in_progress",
            "progress_percent": 60,
            "progress_notes": "First tanker dispatched to Ward 12.",
        },
    )
    assert start_a.status_code == 200
    assert start_a.json()["status"] == "in_progress"
    assert start_a.json()["progress_percent"] == 60

    active_b = client.get("/api/v1/needs/active", headers=_headers(ngo_b_token))
    assert active_b.status_code == 200
    b_data = active_b.json()
    assert b_data["total"] == 1
    b_item = b_data["items"][0]
    assert b_item["is_shared_need"] is True
    assert b_item["need"]["active_collaborators_count"] == 2
    assert b_item["need"]["status"] == "in_progress"
    assert b_item["collaboration"]["status"] == "accepted"

    # NGO A marks its own contribution completed -> NGO A's status='completed', overall need remains 'in_progress'
    complete_a = client.patch(
        f"/api/v1/needs/{need_1_id}/collaborations/{collab_a['id']}",
        headers=_headers(ngo_a_token),
        json={"status": "completed"},
    )
    assert complete_a.status_code == 200
    assert complete_a.json()["status"] == "completed"
    assert complete_a.json()["progress_percent"] == 100

    need_1_after = client.get(
        f"/api/v1/needs/{need_1_id}", headers=_headers(ngo_a_token)
    ).json()
    assert need_1_after["status"] == "in_progress"

    # Dashboard counts reflect completion for NGO A (active_needs_count back to 0) and active for NGO B (1)
    dash_b = client.get(
        f"/api/v1/organizations/{org_b.id}/dashboard",
        headers=_headers(ngo_b_token),
    ).json()
    assert dash_b["operational_summary"]["active_needs_count"] == 1
    assert dash_b["operational_summary"]["pending_collaboration_requests_count"] == 0


def test_authorization_branch_scoping_anti_self_approval_and_pii_rejection(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Enforce backend authorization, branch boundaries, anti-self-approval, and schema strictness."""
    org_a, hq_a, branch_a2 = _create_verified_org(db_session, name="Alpha Relief")
    org_b, hq_b, _ = _create_verified_org(db_session, name="Beta Relief")
    pending_org, _, _ = _create_verified_org(
        db_session,
        name="Pending Relief",
        status=OrganizationStatus.PENDING,
        verification=VerificationStatus.PENDING,
    )

    _, owner_a_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
        make_owner_of_org_id=org_a.id,
    )
    _, branch_a_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=hq_a.id,
    )
    _, finance_a_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.FINANCE_MANAGER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
    )
    _, restricted_a_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
        account_status=AccountStatus.RESTRICTED,
    )
    _, owner_b_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_b.id,
        make_owner_of_org_id=org_b.id,
    )
    _, pending_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=pending_org.id,
    )
    _, applicant_token = _create_actor(db_session, test_settings, role=None)

    # Unauthenticated blocked
    assert client.get("/api/v1/needs/pool").status_code == 401
    assert client.get("/api/v1/needs/active").status_code == 401

    # Applicant & pending NGO blocked
    assert (
        client.get("/api/v1/needs/pool", headers=_headers(applicant_token)).status_code
        == 403
    )
    assert (
        client.get("/api/v1/needs/pool", headers=_headers(pending_token)).status_code
        == 403
    )
    assert (
        client.get("/api/v1/needs/active", headers=_headers(pending_token)).status_code
        == 403
    )

    # Reject unknown / beneficiary-sensitive extra fields with 422
    pii_attempt = client.post(
        "/api/v1/needs",
        headers=_headers(owner_a_token),
        json={
            "title": "Shelter blankets needed",
            "description": "Winter blankets required for coastal temporary camp.",
            "category": "housing_and_shelter",
            "urgency": "high",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "beneficiary_name": "John Doe",
            "beneficiary_phone": "+919999999999",
        },
    )
    assert pii_attempt.status_code == 422

    # Valid need created by Org A
    need_res = client.post(
        "/api/v1/needs",
        headers=_headers(owner_a_token),
        json={
            "title": "Winter blankets for coastal shelter",
            "description": "Community shelter needs 100 clean thermal blankets.",
            "category": "housing_and_shelter",
            "urgency": "high",
            "locality": "Sector 5",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "disclose_source": True,
        },
    )
    assert need_res.status_code == 201
    need_id = need_res.json()["id"]

    # Finance manager can view pool but CANNOT request collaboration
    fin_pool = client.get("/api/v1/needs/pool", headers=_headers(finance_a_token))
    assert fin_pool.status_code == 200
    assert fin_pool.json()["capabilities"]["can_request_collaboration"] is False
    fin_req = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=_headers(finance_a_token),
        json={"proposed_contribution": "Finance manager should not commit field ops."},
    )
    assert fin_req.status_code == 403

    # Restricted account blocked from mutating
    rest_req = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=_headers(restricted_a_token),
        json={"proposed_contribution": "Restricted account attempt."},
    )
    assert rest_req.status_code == 403

    # Branch admin CANNOT request collaboration under another branch (branch_a2 or hq_b)
    bad_branch_req = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=_headers(branch_a_token),
        json={
            "proposed_contribution": "Trying to commit an unauthorized branch.",
            "branch_id": str(branch_a2.id),
        },
    )
    assert bad_branch_req.status_code == 403

    # Branch admin succeeds for own branch (auto-scoped to hq_a)
    ok_branch_req = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=_headers(branch_a_token),
        json={"proposed_contribution": "HQ branch contributing 50 blankets."},
    )
    assert ok_branch_req.status_code == 201
    collab_a_id = ok_branch_req.json()["id"]
    assert ok_branch_req.json()["branch_id"] == str(hq_a.id)

    # Anti-self-approval: Org A owner CANNOT approve Org A's own collaboration request!
    self_approve = client.post(
        f"/api/v1/needs/{need_id}/collaborations/{collab_a_id}/review",
        headers=_headers(owner_a_token),
        json={"decision": "approve"},
    )
    assert self_approve.status_code == 403

    # Org A CANNOT transition its own 'requested' record directly to 'accepted' or 'in_progress'
    bypass_approve = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_a_id}",
        headers=_headers(owner_a_token),
        json={"status": "accepted"},
    )
    assert bypass_approve.status_code == 409

    # Org B submits request on Org A's need -> Org A CAN approve Org B (partner NGO)!
    collab_b_res = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=_headers(owner_b_token),
        json={
            "proposed_contribution": "Beta Relief providing 50 blankets.",
            "branch_id": str(hq_b.id),
        },
    )
    assert collab_b_res.status_code == 201
    collab_b_id = collab_b_res.json()["id"]

    # Org A cannot mutate Org B's collaboration via PATCH (cross-NGO isolation!)
    cross_org_patch = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_b_id}",
        headers=_headers(owner_a_token),
        json={"status": "withdrawn"},
    )
    assert cross_org_patch.status_code == 403

    # Org A (submitting org) reviews and approves partner Org B's request
    partner_approve = client.post(
        f"/api/v1/needs/{need_id}/collaborations/{collab_b_id}/review",
        headers=_headers(owner_a_token),
        json={"decision": "approve", "decision_reason": "Coordinated blanket split."},
    )
    assert partner_approve.status_code == 200
    assert partner_approve.json()["status"] == "accepted"

    # Org A withdraws its own pending request cleanly, allowing re-request later
    withdraw_a = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_a_id}",
        headers=_headers(owner_a_token),
        json={"status": "withdrawn"},
    )
    assert withdraw_a.status_code == 200
    assert withdraw_a.json()["status"] == "withdrawn"
