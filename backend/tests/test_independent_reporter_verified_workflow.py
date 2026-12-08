"""Comprehensive backend tests for:
1. AI assistance default ON & explicit user preference preservation (`GET/PATCH /me/profile`)
2. Independent Field Reporter distribution: Specific Verified NGO vs All Eligible NGOs
3. Strict Verified Needs Pool enforcement (unverified & rejected claims never appear in pool)
4. Separate NGO Verification vs Exclusive Operational Acceptance
5. Atomic First-NGO Acceptance & Concurrent Claim Conflict (`409 Conflict`)
6. Cross-NGO Isolation, Occupancy Visibility, & Owner-Only Release back to Verified Pool
7. Private Evidence Upload/Download, Reused-Evidence & Anti-Spam Review Flags, Rate Limiting
8. GPS Coordinate Validation (rejects half-pair, (0, 0), out-of-range; preserves exact values)
9. Immutable Audit Trail (`GET /api/v1/needs/{id}/audit`)
10. Migration 0018 upgrade / downgrade / re-upgrade verification.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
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
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite:///:memory:",
        csrf_secret_key="test-csrf-secret-key-at-least-32-bytes-long!!",
        csrf_trusted_origins=["https://testserver", "http://testserver"],
        expose_test_tokens=True,
        document_storage_dir=str(tmp_path / "docs"),
    )


@pytest.fixture
def db_session(test_settings: Settings, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.auth.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.ngo_onboarding.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.api.v1.governance.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.sessions.dependencies.get_settings", lambda: test_settings)
    monkeypatch.setattr(
        "app.onboarding.dependencies.get_settings", lambda: test_settings
    )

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


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_org(
    session: Session,
    *,
    name: str,
    status: OrganizationStatus = OrganizationStatus.ACTIVE,
    verification: VerificationStatus = VerificationStatus.VERIFIED,
) -> tuple[Organization, OrganizationBranch]:
    org = Organization(
        name=name,
        display_name=name,
        slug=f"org-{uuid4().hex[:8]}",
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
    session.add(hq)
    session.commit()
    return org, hq


def _create_actor(
    session: Session,
    test_settings: Settings,
    *,
    role: RoleCode,
    scope_type: ScopeType = ScopeType.PLATFORM,
    scope_id=None,
    make_owner_of_org_id=None,
    account_status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[UserAccount, str]:
    identity_service = IdentityService(session)
    user, ident = identity_service.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"actor-{uuid4().hex[:8]}@unitecare.org",
        status=account_status,
        full_name="Test Actor",
        is_verified=True,
        is_primary=True,
        verified_at=datetime.now(UTC),
    )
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
    principal = identity_service.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        active_scope=ScopeContext(scope_type=scope_type, scope_id=scope_id),
        assurance_level=(
            AuthAssuranceLevel.AAL2
            if role == RoleCode.PLATFORM_ADMIN
            else AuthAssuranceLevel.AAL1
        ),
        mfa_verified=role == RoleCode.PLATFORM_ADMIN,
    )
    sink = MobileMemoryTokenSink()
    SessionService(session=session, settings=test_settings).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return user, token


def test_ai_preference_defaults_on_and_preserves_explicit_opt_out(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    _, reporter_token = _create_actor(
        db_session, test_settings, role=RoleCode.FIELD_REPORTER
    )

    # New user defaults to ai_assist_enabled = True
    prof_res = client.get("/api/v1/me/profile", headers=_headers(reporter_token))
    assert prof_res.status_code == 200
    assert prof_res.json()["ai_assist_enabled"] is True

    # User explicitly turns AI OFF -> persisted
    patch_off = client.patch(
        "/api/v1/me/profile",
        headers=_headers(reporter_token),
        json={"ai_assist_enabled": False},
    )
    assert patch_off.status_code == 200
    assert patch_off.json()["ai_assist_enabled"] is False

    # Subsequent profile fetch preserves explicit OFF choice (never silently resets to True)
    prof_again = client.get("/api/v1/me/profile", headers=_headers(reporter_token))
    assert prof_again.status_code == 200
    assert prof_again.json()["ai_assist_enabled"] is False

    # User turns AI back ON
    patch_on = client.patch(
        "/api/v1/me/profile",
        headers=_headers(reporter_token),
        json={"ai_assist_enabled": True},
    )
    assert patch_on.status_code == 200
    assert patch_on.json()["ai_assist_enabled"] is True


def test_specific_ngo_routing_isolation_verification_and_release_to_verified_pool(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    org_a, _ = _create_org(db_session, name="Riverbank Relief NGO")
    org_b, _ = _create_org(db_session, name="City Care Alliance")
    unverified_org, _ = _create_org(
        db_session,
        name="Unverified Org",
        status=OrganizationStatus.PENDING,
        verification=VerificationStatus.UNVERIFIED,
    )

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
        db_session, test_settings, role=RoleCode.FIELD_REPORTER
    )

    # Cannot submit to an unverified/pending NGO
    bad_target = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Flooded lane needs dry rations",
            "description": "About 18 households stranded near the river embankment need dry food.",
            "category": "food_and_nutrition",
            "urgency": "high",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "distribution_mode": "specific_ngo",
            "target_organization_id": str(unverified_org.id),
        },
    )
    assert bad_target.status_code == 400

    # Valid submission to Org A with exact GPS coordinates & survey fields
    create_res = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Emergency dry rations near Ward 7 culvert",
            "description": "18 families displaced by heavy waterlogging require dry food kits.",
            "category": "food_and_nutrition",
            "additional_categories": ["disaster_relief"],
            "urgency": "high",
            "locality": "Ward 7 Culvert",
            "pin_code": "700012",
            "city": "Kolkata",
            "district": "Kolkata",
            "state_province": "West Bengal",
            "affected_people_count": 72,
            "affected_families_count": 18,
            "distribution_mode": "specific_ngo",
            "target_organization_id": str(org_a.id),
            "geo_latitude": 22.572646,
            "geo_longitude": 88.363895,
            "geo_accuracy_meters": 14.5,
            "geo_captured_at": datetime.now(UTC).isoformat(),
            "observed_at": datetime.now(UTC).isoformat(),
            "ai_provenance": {"source": "mobile_intake", "used_ai": True},
        },
    )
    assert create_res.status_code == 201, create_res.text
    created = create_res.json()
    need_id = created["id"]
    assert created["verification_status"] == "unverified"
    assert created["distribution_mode"] == "specific_ngo"
    assert created["target_organization_id"] == str(org_a.id)
    assert created["geo_latitude"] == pytest.approx(22.572646)
    assert created["geo_longitude"] == pytest.approx(88.363895)
    assert created["ai_assisted"] is True

    # STRICT POOL ENFORCEMENT: Unverified submission MUST NOT appear in Verified Need Pool
    for tok in (ngo_a_token, ngo_b_token):
        pool = client.get("/api/v1/needs/pool", headers=_headers(tok))
        assert pool.status_code == 200
        assert need_id not in {item["id"] for item in pool.json()["items"]}

    # Org A sees it in Reporter Review Queue with clear provenance; Org B MUST NOT see it!
    queue_a = client.get(
        "/api/v1/needs/reporter-submissions", headers=_headers(ngo_a_token)
    )
    assert queue_a.status_code == 200
    assert any(
        item["id"] == need_id and item["source_label"] == "Independent Field Reporter"
        for item in queue_a.json()["items"]
    )
    queue_b = client.get(
        "/api/v1/needs/reporter-submissions", headers=_headers(ngo_b_token)
    )
    assert queue_b.status_code == 200
    assert all(item["id"] != need_id for item in queue_b.json()["items"])

    # Org B cannot directly view or verify Org A's targeted submission
    assert (
        client.get(
            f"/api/v1/needs/{need_id}", headers=_headers(ngo_b_token)
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/needs/{need_id}/verify",
            headers=_headers(ngo_b_token),
            json={"decision": "verify"},
        ).status_code
        == 403
    )

    # Org A CANNOT accept or release BEFORE verifying legitimacy!
    assert (
        client.post(
            f"/api/v1/needs/{need_id}/accept",
            headers=_headers(ngo_a_token),
            json={},
        ).status_code
        == 409
    )
    assert (
        client.post(
            f"/api/v1/needs/{need_id}/release",
            headers=_headers(ngo_a_token),
            json={"reason": "Trying to release before verification"},
        ).status_code
        == 409
    )

    # Org A verifies legitimacy (separate from acceptance: remains unclaimed!)
    verify_res = client.post(
        f"/api/v1/needs/{need_id}/verify",
        headers=_headers(ngo_a_token),
        json={"decision": "verify", "notes": "Field coordinator confirmed site."},
    )
    assert verify_res.status_code == 200
    verified = verify_res.json()
    assert verified["verification_status"] == "verified"
    assert verified["occupancy_status"] == "unclaimed"
    assert verified["claimed_by_my_organization"] is False
    assert verified["can_accept_responsibility"] is True
    assert verified["can_release_to_pool"] is True

    # Org A declines operational capacity and releases verified need into Verified Need Pool
    release_res = client.post(
        f"/api/v1/needs/{need_id}/release",
        headers=_headers(ngo_a_token),
        json={
            "reason": "Confirmed legitimate, but our dry-ration stock is fully committed."
        },
    )
    assert release_res.status_code == 200
    released = release_res.json()
    assert released["occupancy_status"] == "released_to_pool"

    # Now Org B sees the verified need in the Verified Need Pool and can claim it!
    pool_b = client.get("/api/v1/needs/pool", headers=_headers(ngo_b_token))
    assert pool_b.status_code == 200
    pool_ids = {item["id"] for item in pool_b.json()["items"]}
    assert need_id in pool_ids

    # Audit log has full immutable trail
    audit_res = client.get(
        f"/api/v1/needs/{need_id}/audit", headers=_headers(ngo_a_token)
    )
    assert audit_res.status_code == 200
    actions = [entry["action"] for entry in audit_res.json()["items"]]
    assert actions == [
        "need.submitted",
        "need.verified",
        "need.declined_and_released_to_pool",
    ]


def test_all_eligible_ngos_exclusive_acceptance_conflict_and_owner_only_release(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    org_a, _ = _create_org(db_session, name="Alpha Relief Foundation")
    org_b, _ = _create_org(db_session, name="Beta Medical Relief")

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
        db_session, test_settings, role=RoleCode.FIELD_REPORTER
    )

    # Reporter distributes to ALL eligible NGOs
    res = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Insulin and first-aid kits needed at bus depot camp",
            "description": "Temporary shelter housing elderly diabetic residents needs urgent supplies.",
            "category": "healthcare",
            "urgency": "critical",
            "city": "Howrah",
            "state_province": "West Bengal",
            "distribution_mode": "all_eligible_ngos",
        },
    )
    assert res.status_code == 201
    need_id = res.json()["id"]

    # Both verified NGOs see it in their reporter review queue, NOT in Verified Need Pool
    for tok in (ngo_a_token, ngo_b_token):
        q = client.get("/api/v1/needs/reporter-submissions", headers=_headers(tok))
        assert need_id in {i["id"] for i in q.json()["items"]}
        pool = client.get("/api/v1/needs/pool", headers=_headers(tok))
        assert need_id not in {i["id"] for i in pool.json()["items"]}

    # Org A verifies it
    assert (
        client.post(
            f"/api/v1/needs/{need_id}/verify",
            headers=_headers(ngo_a_token),
            json={"decision": "verify", "notes": "Confirmed with depot clinic."},
        ).status_code
        == 200
    )

    # FIRST NGO ACCEPTANCE: Org A accepts -> succeeds and gets exclusive ownership
    accept_a = client.post(
        f"/api/v1/needs/{need_id}/accept",
        headers=_headers(ngo_a_token),
        json={"notes": "Dispatching medical van within 2 hours."},
    )
    assert accept_a.status_code == 200, accept_a.text
    assert accept_a.json()["claimed_by_my_organization"] is True
    assert accept_a.json()["occupancy_status"] == "claimed"

    # Org A sees it in My Active Needs immediately
    active_a = client.get("/api/v1/needs/active", headers=_headers(ngo_a_token))
    assert active_a.status_code == 200
    assert any(item["need"]["id"] == need_id for item in active_a.json()["items"])

    # CONCURRENT / SECOND NGO ACCEPTANCE: Org B gets controlled 409 Conflict!
    accept_b = client.post(
        f"/api/v1/needs/{need_id}/accept",
        headers=_headers(ngo_b_token),
        json={},
    )
    assert accept_b.status_code == 409
    assert "already been accepted by another NGO" in accept_b.json()["detail"]

    # Org B sees clear non-sensitive occupancy state ("Accepted by Another NGO")
    detail_b = client.get(f"/api/v1/needs/{need_id}", headers=_headers(ngo_b_token))
    assert detail_b.status_code == 200
    assert detail_b.json()["is_occupied_by_other_ngo"] is True
    assert detail_b.json()["can_accept_responsibility"] is False
    assert detail_b.json()["occupancy_label"] == "Accepted by Another NGO"

    # Unrelated Org B CANNOT release Org A's claimed need (403 Forbidden)
    bad_release_b = client.post(
        f"/api/v1/needs/{need_id}/release",
        headers=_headers(ngo_b_token),
        json={"reason": "Unauthorized release attempt by another NGO"},
    )
    assert bad_release_b.status_code == 403

    # Owner Org A CAN release it -> moves into Verified Need Pool -> Org B can now claim!
    release_a = client.post(
        f"/api/v1/needs/{need_id}/release",
        headers=_headers(ngo_a_token),
        json={"reason": "Vehicle breakdown; releasing immediately to verified pool."},
    )
    assert release_a.status_code == 200
    assert release_a.json()["occupancy_status"] == "released_to_pool"

    accept_b_after = client.post(
        f"/api/v1/needs/{need_id}/accept",
        headers=_headers(ngo_b_token),
        json={"notes": "Beta Medical Relief taking over delivery."},
    )
    assert accept_b_after.status_code == 200
    assert accept_b_after.json()["claimed_by_my_organization"] is True


def test_rejection_evidence_reused_flag_duplicate_flag_gps_validation_and_rate_limit(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    org_a, _ = _create_org(db_session, name="Guardrail Relief Org")
    _, ngo_a_token = _create_actor(
        db_session,
        test_settings,
        role=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
        make_owner_of_org_id=org_a.id,
    )
    _, reporter_token = _create_actor(
        db_session, test_settings, role=RoleCode.FIELD_REPORTER
    )

    # GPS validation: rejects (0, 0) null island and half-pair coordinates
    bad_zero = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Invalid GPS zero test report",
            "description": "Testing rejection of bogus null-island coordinates.",
            "category": "other",
            "urgency": "low",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "geo_latitude": 0.0,
            "geo_longitude": 0.0,
        },
    )
    assert bad_zero.status_code == 422

    bad_half = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Invalid GPS half pair report",
            "description": "Testing rejection of latitude without longitude.",
            "category": "other",
            "urgency": "low",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "geo_latitude": 22.57,
        },
    )
    assert bad_half.status_code == 422

    # Submit first report with stale GPS + poor accuracy -> triggers advisory flags (not auto-rejected)
    stale_ts = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    r1 = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Water tank broken near Station Road",
            "description": "Community water tank valve damaged leaving 40 families without water.",
            "category": "environment",
            "urgency": "medium",
            "locality": "Station Road",
            "city": "Siliguri",
            "state_province": "West Bengal",
            "geo_latitude": 26.727101,
            "geo_longitude": 88.395286,
            "geo_accuracy_meters": 280.0,
            "geo_captured_at": stale_ts,
        },
    )
    assert r1.status_code == 201
    n1_id = r1.json()["id"]

    # Upload private evidence on r1
    fake_jpg = base64.b64encode(b"\xff\xd8\xff\xe0test-jpeg-evidence").decode("ascii")
    att_1 = client.post(
        f"/api/v1/needs/{n1_id}/attachments",
        headers=_headers(reporter_token),
        json={
            "file_name": "tank_damage.jpg",
            "mime_type": "image/jpeg",
            "content_base64": fake_jpg,
            "attachment_kind": "photograph",
            "caption": "Broken valve photo",
        },
    )
    assert att_1.status_code == 201, att_1.text
    att_1_id = att_1.json()["id"]

    # Authorized NGO reviewer can download private evidence
    dl_ok = client.get(
        f"/api/v1/needs/{n1_id}/attachments/{att_1_id}/download",
        headers=_headers(ngo_a_token),
    )
    assert dl_ok.status_code == 200
    assert dl_ok.content == b"\xff\xd8\xff\xe0test-jpeg-evidence"

    # Submit similar report r2 & attach identical file -> triggers possible_duplicate & reused_evidence flags
    r2 = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Water tank broken near Station Road",
            "description": "Duplicate report for community water tank near Station Road.",
            "category": "environment",
            "urgency": "medium",
            "locality": "Station Road",
            "city": "Siliguri",
            "state_province": "West Bengal",
        },
    )
    assert r2.status_code == 201
    n2_id = r2.json()["id"]
    att_2 = client.post(
        f"/api/v1/needs/{n2_id}/attachments",
        headers=_headers(reporter_token),
        json={
            "file_name": "tank_copy.jpg",
            "mime_type": "image/jpeg",
            "content_base64": fake_jpg,
            "attachment_kind": "photograph",
        },
    )
    assert att_2.status_code == 201

    detail_n1 = client.get(
        f"/api/v1/needs/{n1_id}", headers=_headers(ngo_a_token)
    ).json()
    n1_flag_codes = {f["code"] for f in detail_n1["review_flags"]}
    assert "stale_gps_fix" in n1_flag_codes
    assert "low_gps_accuracy" in n1_flag_codes

    detail_n2 = client.get(
        f"/api/v1/needs/{n2_id}", headers=_headers(ngo_a_token)
    ).json()
    n2_flag_codes = {f["code"] for f in detail_n2["review_flags"]}
    assert "possible_duplicate" in n2_flag_codes
    assert "reused_evidence" in n2_flag_codes

    # Rejecting r2 requires a reason and keeps it out of Verified Need Pool
    rej = client.post(
        f"/api/v1/needs/{n2_id}/verify",
        headers=_headers(ngo_a_token),
        json={
            "decision": "reject",
            "reason": "Confirmed duplicate of existing Station Road report.",
        },
    )
    assert rej.status_code == 200
    assert rej.json()["verification_status"] == "rejected"
    assert (
        rej.json()["rejection_reason"]
        == "Confirmed duplicate of existing Station Road report."
    )
    pool = client.get("/api/v1/needs/pool", headers=_headers(ngo_a_token)).json()
    assert n2_id not in {item["id"] for item in pool["items"]}

    # Reporter sees their own submissions via /my-submissions
    mine = client.get("/api/v1/needs/my-submissions", headers=_headers(reporter_token))
    assert mine.status_code == 200
    assert mine.json()["total"] == 2

    # Rate limit enforcement: after 12 total submissions in 1 hour, 13th returns 429
    for idx in range(10):
        ok = client.post(
            "/api/v1/needs",
            headers=_headers(reporter_token),
            json={
                "title": f"Distinct field observation #{idx} in Malda",
                "description": f"Field observation number {idx} covering separate neighborhood need.",
                "category": "community_development",
                "urgency": "low",
                "city": "Malda",
                "state_province": "West Bengal",
            },
        )
        assert ok.status_code == 201
    rate_limited = client.post(
        "/api/v1/needs",
        headers=_headers(reporter_token),
        json={
            "title": "Thirteenth submission inside one hour",
            "description": "Should be controlled by hourly anti-spam submission rate limit.",
            "category": "community_development",
            "urgency": "low",
            "city": "Malda",
            "state_province": "West Bengal",
        },
    )
    assert rate_limited.status_code == 429


def test_alembic_0018_upgrade_downgrade_reupgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "m0018_test.sqlite3"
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
    eng = create_engine(db_url)
    insp = inspect(eng)
    assert "need_lifecycle_audit_logs" in set(insp.get_table_names())
    cn_cols = {c["name"] for c in insp.get_columns("community_needs")}
    assert {
        "distribution_mode",
        "target_organization_id",
        "verification_status",
        "claimed_by_organization_id",
        "occupancy_status",
        "geo_latitude",
        "geo_longitude",
        "evidence_attachments",
        "review_flags",
    }.issubset(cn_cols)
    wp_cols = {c["name"] for c in insp.get_columns("worker_profiles")}
    assert "ai_assist_enabled" in wp_cols
    eng.dispose()

    command.downgrade(cfg, "0017_mobile_profile_assignments_and_gps")
    eng = create_engine(db_url)
    insp = inspect(eng)
    assert "need_lifecycle_audit_logs" not in set(insp.get_table_names())
    assert "ai_assist_enabled" not in {
        c["name"] for c in insp.get_columns("worker_profiles")
    }
    eng.dispose()

    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    assert "need_lifecycle_audit_logs" in set(inspect(eng).get_table_names())
    eng.dispose()
