"""Comprehensive backend test suite for WP7 Needs Officer Workspace.

Covers:
- Needs Officer onboarding (Path A invitation + Path B join request approval/rejection)
- Strict authorization (Needs Officer vs NGO Admin without officer role, Volunteer, Independent Reporter, restricted account)
- Cross-NGO tenant isolation & branch-scoped isolation across all 7 screens + attachments
- Submission lifecycle, pagination, filters, private attachments, clarification (Case D), duplicate linking (Case C), follow-up linking (Case E), rejection
- Assessment Groups, non-destructive conflict reporting (Case B — no auto-summing)
- Need Drafts, category-to-skill validation, category change pruning, manpower toggle enforcement
- Approval Queue, NGO approval policy configuration, single-step (Case A) and two-step additional approval (Case F), return for correction, reject
- Approved Need automatic handoff into My Active Needs (while staying private from Need Pool)
- Collaboration Requests (Case G): sanitized Need Pool publication, partner NGO response, review/accept, complete, raise issue, audit history
- Migration 0012 PostgreSQL upgrade -> downgrade -1 -> re-upgrade safety
"""

from __future__ import annotations

import base64
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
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
    ScopeType,
)
from app.main import create_app
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import LocalDiskFileStorage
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
from tests.test_database_integration import get_test_database_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"

# Valid minimal PDF bytes for magic-byte validated private attachment tests
_VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"
# Valid minimal PNG bytes (8-byte signature + minimal IHDR chunk)
_VALID_PNG_BYTES = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test",
        database_url="sqlite:///:memory:",
        csrf_secret_key="test-csrf-secret-key-at-least-32-bytes-long!!",
        csrf_trusted_origins=["https://testserver", "http://testserver"],
        expose_test_tokens=True,
        storage_backend="local",
        local_storage_dir=str(tmp_path / "private_docs"),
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


@pytest.fixture
def client(db_session: Session, test_settings: Settings):
    app = create_app()
    storage = LocalDiskFileStorage(settings=test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_file_storage] = lambda: storage
    with TestClient(app) as tc:
        yield tc


def _create_org_with_branches(
    session: Session,
    *,
    name: str,
    slug: str,
    city: str = "Kolkata",
    state: str = "West Bengal",
) -> tuple[Organization, OrganizationBranch, OrganizationBranch]:
    org = Organization(
        name=name,
        display_name=name,
        slug=slug,
        registration_number=f"REG-{uuid4().hex[:8].upper()}",
        category=OrganizationCategory.DISASTER_RELIEF.value,
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email=f"hq@{slug}.org",
        contact_phone="+919830000100",
        city=city,
        state_province=state,
        country_code="IN",
    )
    session.add(org)
    session.flush()

    hq = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ Branch",
        branch_code=f"{slug[:4].upper()}-HQ",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city=city,
        state_province=state,
        country_code="IN",
        contact_email=f"hq-branch@{slug}.org",
        contact_phone="+919830000101",
    )
    b2 = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} South Branch",
        branch_code=f"{slug[:4].upper()}-S2",
        is_headquarters=False,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Howrah",
        state_province=state,
        country_code="IN",
        contact_email=f"south@{slug}.org",
        contact_phone="+919830000102",
    )
    session.add_all([hq, b2])
    session.flush()
    return org, hq, b2


def _make_auth_headers(
    session: Session,
    settings: Settings,
    *,
    email: str,
    full_name: str,
    grants: list[tuple[RoleCode, ScopeType, object | None]],
    owner_org_id=None,
    account_status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[dict[str, str], object]:
    identity = IdentityService(session)
    user, ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        full_name=full_name,
        is_verified=True,
        is_primary=True,
    )
    if account_status != AccountStatus.ACTIVE:
        user.status = account_status.value
    for role_code, scope_type, scope_id in grants:
        identity.grant_role(
            user_id=user.id,
            role_code=role_code,
            scope_type=scope_type,
            scope_id=scope_id,
        )
    if owner_org_id is not None:
        session.add(
            OrganizationOwner(
                organization_id=owner_org_id,
                user_id=user.id,
                is_primary_representative=True,
                status=OwnerStatus.ACTIVE.value,
            )
        )
    session.commit()

    principal = identity.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    session_svc = SessionService(session=session, settings=settings)
    sink = MobileMemoryTokenSink()
    session_svc.issue_session(
        principal,
        client_type=ClientType.ANDROID,
        transport_sink=sink,
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return {"Authorization": f"Bearer {token}"}, user


# =============================================================================
# 1. Access Control, Onboarding (Path A & B), Cross-NGO & Branch Isolation
# =============================================================================


def test_authorization_cross_ngo_and_branch_isolation(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Enforce officer-only workspace access, NGO isolation, branch scoping, and restricted denial."""
    org_a, a_hq, a_south = _create_org_with_branches(
        db_session, name="Riverine Relief", slug="riverine"
    )
    org_b, _b_hq, _ = _create_org_with_branches(
        db_session, name="Hillside Care", slug="hillside", city="Siliguri"
    )

    admin_a_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="admin.a@riverine.org",
        full_name="Admin A",
        grants=[(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_a.id)],
        owner_org_id=org_a.id,
    )
    hq_officer_a_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer.hq@riverine.org",
        full_name="HQ Officer A",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id)],
    )
    branch1_officer_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer.b1@riverine.org",
        full_name="Branch 1 Officer",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.BRANCH, a_hq.id)],
    )
    restricted_officer_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer.restricted@riverine.org",
        full_name="Restricted Officer",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id)],
        account_status=AccountStatus.RESTRICTED,
    )
    volunteer_a_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="vol.a@riverine.org",
        full_name="Volunteer A",
        grants=[(RoleCode.VOLUNTEER, ScopeType.BRANCH, a_hq.id)],
    )
    independent_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="indep@field.org",
        full_name="Independent Reporter",
        grants=[(RoleCode.FIELD_REPORTER, ScopeType.PLATFORM, None)],
    )
    officer_b_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer.b@hillside.org",
        full_name="Officer B",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_b.id)],
    )

    # Dedicated Needs Officer can fetch sanitized /organizations/me (no legal registration_number)
    me_resp = client.get("/api/v1/organizations/me", headers=hq_officer_a_hdrs)
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == str(org_a.id)
    assert me_resp.json()["registration_number"] is None

    # NGO Admin WITHOUT needs_officer role is denied officer workspace endpoints
    assert (
        client.get("/api/v1/needs-officer/overview", headers=admin_a_hdrs).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/needs-officer/submissions", headers=admin_a_hdrs
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/needs-officer/drafts", headers=admin_a_hdrs).status_code
        == 403
    )

    # Volunteer & Independent Reporter are denied officer workspace
    assert (
        client.get(
            "/api/v1/needs-officer/overview", headers=volunteer_a_hdrs
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/needs-officer/overview", headers=independent_hdrs
        ).status_code
        == 403
    )
    # Independent reporter cannot even submit an NGO-internal Field Submission
    assert (
        client.post(
            "/api/v1/needs-officer/submissions",
            headers=independent_hdrs,
            json={
                "title": "Independent attempt",
                "description": "Independent reporter attempting NGO internal submission",
                "city": "Kolkata",
                "state_province": "West Bengal",
            },
        ).status_code
        == 403
    )

    # Volunteer A submits a branch-1 submission; HQ officer submits a branch-2 submission
    s1 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=volunteer_a_hdrs,
        json={
            "title": "Ward 4 Drinking Water Shortage",
            "description": "Tube wells submerged after storm surge in Ward 4.",
            "branch_id": str(a_hq.id),
            "locality": "Ward 4",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "address_line": "14 River Lane (Private)",
            "affected_families_count": 25,
            "urgency": "high",
        },
    )
    assert s1.status_code == 201
    s1_id = s1.json()["id"]

    s2 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=hq_officer_a_hdrs,
        json={
            "title": "Howrah Shelter Roof Damage",
            "description": "Tarpaulin sheets needed for damaged shelter roof in Howrah.",
            "branch_id": str(a_south.id),
            "locality": "Shibpur",
            "city": "Howrah",
            "state_province": "West Bengal",
            "affected_families_count": 12,
            "urgency": "medium",
        },
    )
    assert s2.status_code == 201
    s2_id = s2.json()["id"]

    # Upload private PDF attachment to s1
    att_resp = client.post(
        f"/api/v1/needs-officer/submissions/{s1_id}/attachments",
        headers=volunteer_a_hdrs,
        json={
            "file_name": "ward4_form.pdf",
            "mime_type": "application/pdf",
            "file_content_base64": base64.b64encode(_VALID_PDF_BYTES).decode(),
            "attachment_kind": "form_document",
        },
    )
    assert att_resp.status_code == 201
    att_id = att_resp.json()["id"]

    # Branch 1 officer sees ONLY s1, CANNOT access s2 or filter by South Branch
    b1_list = client.get(
        "/api/v1/needs-officer/submissions", headers=branch1_officer_hdrs
    )
    assert b1_list.status_code == 200
    assert [i["id"] for i in b1_list.json()["items"]] == [s1_id]
    assert b1_list.json()["items"][0]["attachment_count"] == 1
    assert (
        client.get(
            f"/api/v1/needs-officer/submissions/{s2_id}", headers=branch1_officer_hdrs
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/needs-officer/submissions?branch_id={a_south.id}",
            headers=branch1_officer_hdrs,
        ).status_code
        == 403
    )

    # Cross-NGO officer B CANNOT see s1 or download its attachment
    assert (
        client.get(
            f"/api/v1/needs-officer/submissions/{s1_id}", headers=officer_b_hdrs
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/needs-officer/submissions/{s1_id}/attachments/{att_id}/download",
            headers=officer_b_hdrs,
        ).status_code
        == 403
    )

    # Authorized officer downloads private PDF successfully
    dl = client.get(
        f"/api/v1/needs-officer/submissions/{s1_id}/attachments/{att_id}/download",
        headers=branch1_officer_hdrs,
    )
    assert dl.status_code == 200
    assert dl.content == _VALID_PDF_BYTES
    assert "private, no-store" in dl.headers.get("cache-control", "")

    # Restricted Needs Officer is blocked from mutations (403)
    assert (
        client.post(
            f"/api/v1/needs-officer/submissions/{s1_id}/actions/start-review",
            headers=restricted_officer_hdrs,
            json={},
        ).status_code
        == 403
    )


def test_needs_officer_onboarding_path_a_invitation_and_path_b_join_request(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Verify Path A (NGO Admin invitation) and Path B (join request approval/rejection) for Needs Officer."""
    org, hq, _ = _create_org_with_branches(
        db_session, name="Beacon Relief", slug="beacon"
    )
    admin_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="owner@beacon.org",
        full_name="Beacon Owner",
        grants=[(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org.id)],
        owner_org_id=org.id,
    )

    # Path A: Admin invites a branch-scoped Needs Officer
    inv_resp = client.post(
        f"/api/v1/organizations/{org.id}/invitations",
        headers=admin_hdrs,
        json={
            "recipient_name": "Invited Officer",
            "recipient_email": "invited.officer@beacon.org",
            "role_code": "needs_officer",
            "scope_type": "branch",
            "branch_id": str(hq.id),
        },
    )
    assert inv_resp.status_code == 201
    assert inv_resp.json()["invitation"]["intended_role"] == "needs_officer"
    assert inv_resp.json()["invitation"]["scope_type"] == "branch"

    # Path B: Applicant requests to join as Needs Officer
    applicant_hdrs, _applicant_user = _make_auth_headers(
        db_session,
        test_settings,
        email="joiner@beacon.org",
        full_name="Joining Officer",
        grants=[],
    )
    # Before approval -> denied officer workspace
    assert (
        client.get("/api/v1/needs-officer/overview", headers=applicant_hdrs).status_code
        == 403
    )

    req_resp = client.post(
        "/api/v1/onboarding/membership-requests",
        headers=applicant_hdrs,
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Joining Officer",
            "applicant_email": "joiner@beacon.org",
            "requested_role": "needs_officer",
            "message": "Experienced disaster needs coordinator",
        },
    )
    assert req_resp.status_code == 201
    req_id = req_resp.json()["id"]
    assert req_resp.json()["requested_role"] == "needs_officer"

    # NGO Admin approves join request
    approve_resp = client.post(
        f"/api/v1/organizations/{org.id}/membership-requests/{req_id}/approve",
        headers=admin_hdrs,
        json={"assigned_role": "needs_officer"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "approved"

    # Refresh principal/session -> now has Needs Officer workspace access!
    ov = client.get("/api/v1/needs-officer/overview", headers=applicant_hdrs)
    assert ov.status_code == 200
    assert ov.json()["counts"]["new_submissions_awaiting_review"] == 0

    # Rejected join request grants ZERO officer access
    rejected_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="rejected@beacon.org",
        full_name="Rejected Applicant",
        grants=[],
    )
    req2 = client.post(
        "/api/v1/onboarding/membership-requests",
        headers=rejected_hdrs,
        json={
            "organization_id": str(org.id),
            "applicant_full_name": "Rejected Applicant",
            "applicant_email": "rejected@beacon.org",
            "requested_role": "needs_officer",
        },
    )
    assert req2.status_code == 201
    rej_resp = client.post(
        f"/api/v1/organizations/{org.id}/membership-requests/{req2.json()['id']}/reject",
        headers=admin_hdrs,
        json={"decision_reason": "Unable to verify credentials."},
    )
    assert rej_resp.status_code == 200
    assert (
        client.get("/api/v1/needs-officer/overview", headers=rejected_hdrs).status_code
        == 403
    )


# =============================================================================
# 2. Full Workflow Cases A, B, C, D, E, F, G + Validation + Audit
# =============================================================================


def test_complete_workflows_cases_a_through_g(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """End-to-end validation of Cases A–G, form validations, policies, handoff, and Need Pool."""
    org_a, a_hq, _ = _create_org_with_branches(
        db_session, name="Delta Relief Trust", slug="delta-relief"
    )
    org_b, _b_hq, _ = _create_org_with_branches(
        db_session, name="Partner Aid Network", slug="partner-aid", city="Durgapur"
    )

    admin_a_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="admin@delta.org",
        full_name="Delta Admin",
        grants=[(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_a.id)],
        owner_org_id=org_a.id,
    )
    officer1_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer1@delta.org",
        full_name="Officer One",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id)],
    )
    volunteer_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="fieldworker@delta.org",
        full_name="Field Worker",
        grants=[(RoleCode.VOLUNTEER, ScopeType.BRANCH, a_hq.id)],
    )
    partner_hdrs, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="admin@partner.org",
        full_name="Partner Admin",
        grants=[(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, org_b.id)],
        owner_org_id=org_b.id,
    )

    # --- Create 3 related submissions with differing family counts (Case B) + 1 duplicate (Case C) ---
    subs = []
    for label, fam_count, urg in [
        ("Report A - East Embankment", 25, "high"),
        ("Report B - East Embankment North", 18, "medium"),
        ("Report C - East Embankment South", 30, "high"),
        ("Duplicate Report A copy", 25, "high"),
    ]:
        r = client.post(
            "/api/v1/needs-officer/submissions",
            headers=volunteer_hdrs,
            json={
                "title": label,
                "description": f"Field verification details for {label} after cyclone flooding.",
                "branch_id": str(a_hq.id),
                "locality": "Gosaba Block",
                "city": "Kolkata",
                "state_province": "West Bengal",
                "affected_families_count": fam_count,
                "urgency": urg,
            },
        )
        assert r.status_code == 201
        subs.append(r.json())

    # Upload geo-tagged photo attachment on subs[0]
    geo_att = client.post(
        f"/api/v1/needs-officer/submissions/{subs[0]['id']}/attachments",
        headers=volunteer_hdrs,
        json={
            "file_name": "site_photo.png",
            "mime_type": "image/png",
            "file_content_base64": base64.b64encode(_VALID_PNG_BYTES).decode(),
            "attachment_kind": "geo_tagged_photograph",
            "geo_latitude": 22.165,
            "geo_longitude": 88.807,
            "geo_location_label": "Gosaba Jetty",
        },
    )
    assert geo_att.status_code == 201
    assert geo_att.json()["attachment_kind"] == "geo_tagged_photograph"

    # --- Case C: Mark subs[3] as duplicate of subs[0] ---
    dup_resp = client.post(
        f"/api/v1/needs-officer/submissions/{subs[3]['id']}/actions/mark-duplicate",
        headers=officer1_hdrs,
        json={
            "original_submission_id": subs[0]["id"],
            "reason": "Identical photo and location submitted twice.",
        },
    )
    assert dup_resp.status_code == 200
    assert dup_resp.json()["status"] == "duplicate_linked"
    assert dup_resp.json()["duplicate_of_submission_id"] == subs[0]["id"]

    # --- Case D: Clarification request & submitter response ---
    clar_req = client.post(
        f"/api/v1/needs-officer/submissions/{subs[1]['id']}/actions/request-clarification",
        headers=officer1_hdrs,
        json={"reason": "Please confirm exact safe drinking water storage capacity."},
    )
    assert clar_req.status_code == 200
    assert clar_req.json()["status"] == "clarification_required"

    # Overview reflects clarification count
    ov = client.get("/api/v1/needs-officer/overview", headers=officer1_hdrs)
    assert ov.status_code == 200
    assert ov.json()["counts"]["submissions_requiring_clarification"] == 1

    # Submitter responds -> returns to under_review
    clar_ans = client.post(
        f"/api/v1/needs-officer/submissions/{subs[1]['id']}/actions/respond-clarification",
        headers=volunteer_hdrs,
        json={"response_notes": "Confirmed 18 families at primary school shelter."},
    )
    assert clar_ans.status_code == 200
    assert clar_ans.json()["status"] == "under_review"

    # --- Case B: Assessment Group with explicit conflicting figures (NO auto-sum!) ---
    grp_resp = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer1_hdrs,
        json={
            "title": "Gosaba Cyclone Relief Cluster",
            "locality": "Gosaba Block",
            "branch_id": str(a_hq.id),
            "submission_ids": [
                subs[0]["id"],
                subs[1]["id"],
                subs[2]["id"],
                subs[3]["id"],
            ],
        },
    )
    assert grp_resp.status_code == 201
    grp_data = grp_resp.json()
    assert grp_data["has_conflicts"] is True
    fam_conflict = next(
        c for c in grp_data["conflicts"] if c["field_name"] == "affected_families_count"
    )
    # Duplicate subs[3] excluded; 3 distinct values listed separately (25, 18, 30) — NOT summed!
    reported_vals = [v["value"] for v in fam_conflict["values"]]
    assert reported_vals == ["25 families", "18 families", "30 families"]

    # Removing a submission from group preserves original submission
    rem = client.delete(
        f"/api/v1/needs-officer/groups/{grp_data['id']}/submissions/{subs[3]['id']}",
        headers=officer1_hdrs,
    )
    assert rem.status_code == 200
    assert (
        client.get(
            f"/api/v1/needs-officer/submissions/{subs[3]['id']}", headers=officer1_hdrs
        ).status_code
        == 200
    )

    # --- Screen D: Formal Need Draft creation, Category-to-Skill & Manpower Validation ---
    # 1. Invalid skill for category rejected (400)
    bad_skill = client.post(
        "/api/v1/needs-officer/drafts",
        headers=officer1_hdrs,
        json={
            "title": "Invalid Skill Draft",
            "category": "disaster_relief",
            "required_skills": [{"skill_code": "medical_doctor", "min_people": 2}],
        },
    )
    assert bad_skill.status_code == 400

    # 2. Save incomplete draft (manpower_required=False clears min_manpower_required)
    draft_resp = client.post(
        "/api/v1/needs-officer/drafts",
        headers=officer1_hdrs,
        json={
            "title": "Gosaba Emergency Water & Shelter Need",
            "description": "Verified need for clean drinking water and shelter support.",
            "branch_id": str(a_hq.id),
            "assessment_group_id": grp_data["id"],
            "source_submission_ids": [subs[0]["id"], subs[1]["id"], subs[2]["id"]],
            "address_line": "Gosaba Primary School, Ward 4 (Private)",
            "locality": "Gosaba Block",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "urgency": "high",
            "category": "disaster_relief",
            "required_skills": [{"skill_code": "relief_distribution", "min_people": 4}],
            "manpower_required": False,
            "min_manpower_required": 99,  # Must be sanitized to None!
        },
    )
    assert draft_resp.status_code == 201
    draft_id = draft_resp.json()["id"]
    assert draft_resp.json()["min_manpower_required"] is None
    assert "contact_details" in draft_resp.json()["missing_required_fields"]

    # Submitting while contact_details missing -> 400
    assert (
        client.post(
            f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=officer1_hdrs
        ).status_code
        == 400
    )

    # Changing category prunes old invalid skills instead of silently preserving them
    cat_change = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_id}",
        headers=officer1_hdrs,
        json={"category": "healthcare"},
    )
    assert cat_change.status_code == 200
    assert cat_change.json()["required_skills"] == []

    # Complete draft under disaster_relief with valid skill, manpower=True, and contact details
    upd_draft = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_id}",
        headers=officer1_hdrs,
        json={
            "category": "disaster_relief",
            "required_skills": [
                {"skill_code": "relief_distribution", "min_people": 4},
                {"skill_code": "shelter_setup", "min_people": 3},
            ],
            "manpower_required": True,
            "min_manpower_required": 10,
            "contact_name": "Officer One",
            "contact_phone": "+919830000101",
            "contact_email": "officer1@delta.org",
        },
    )
    assert upd_draft.status_code == 200
    assert upd_draft.json()["missing_required_fields"] == []

    # Submit for approval -> pending_approval (ordinary need -> 1 approver)
    sub_draft = client.post(
        f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=officer1_hdrs
    )
    assert sub_draft.status_code == 200
    assert sub_draft.json()["workflow_status"] == "pending_approval"
    assert sub_draft.json()["required_approvals_count"] == 1

    # Return for correction (requires reason), then resubmit
    ret_resp = client.post(
        f"/api/v1/needs-officer/approvals/{draft_id}/decision",
        headers=officer1_hdrs,
        json={
            "decision": "returned_for_correction",
            "reason": "Clarify drinking water distribution schedule.",
        },
    )
    assert ret_resp.status_code == 200
    assert ret_resp.json()["workflow_status"] == "returned_for_correction"

    resubmit = client.post(
        f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=officer1_hdrs
    )
    assert resubmit.status_code == 200

    # --- Case A: Approve ordinary Need -> automatically enters My Active Needs, stays OUT of Need Pool ---
    approve_need = client.post(
        f"/api/v1/needs-officer/approvals/{draft_id}/decision",
        headers=officer1_hdrs,
        json={"decision": "approved"},
    )
    assert approve_need.status_code == 200
    assert approve_need.json()["workflow_status"] == "approved"

    # Must NOT appear in public Need Pool!
    pool_check = client.get("/api/v1/needs/pool", headers=partner_hdrs)
    assert pool_check.status_code == 200
    assert all(n["id"] != draft_id for n in pool_check.json()["items"])
    # Partner NGO CANNOT directly read internal Need detail!
    assert (
        client.get(f"/api/v1/needs/{draft_id}", headers=partner_hdrs).status_code == 403
    )

    # MUST appear in originating NGO's My Active Needs!
    active_needs = client.get("/api/v1/needs/active", headers=officer1_hdrs)
    assert active_needs.status_code == 200
    assert any(item["need"]["id"] == draft_id for item in active_needs.json()["items"])

    # Approved Needs screen lists it with live status
    approved_list = client.get("/api/v1/needs-officer/approved", headers=officer1_hdrs)
    assert approved_list.status_code == 200
    assert any(item["id"] == draft_id for item in approved_list.json()["items"])

    # --- Case E: Follow-up report linked to approved Need (no duplicate Need created) ---
    followup = client.post(
        "/api/v1/needs-officer/submissions",
        headers=volunteer_hdrs,
        json={
            "title": "Follow-up: Embankment water receding slowly",
            "description": "Water level dropped 1ft; drinking water still needed for 2 more days.",
            "branch_id": str(a_hq.id),
            "city": "Kolkata",
            "state_province": "West Bengal",
            "urgency": "high",
        },
    ).json()
    link_resp = client.post(
        f"/api/v1/needs-officer/submissions/{followup['id']}/actions/link-need",
        headers=officer1_hdrs,
        json={"need_id": draft_id, "is_follow_up": True},
    )
    assert link_resp.status_code == 200
    fu_apply = client.post(
        f"/api/v1/needs-officer/approved/{draft_id}/follow-up-update",
        headers=officer1_hdrs,
        json={
            "follow_up_submission_id": followup["id"],
            "update_summary": "Extended drinking water distribution window by 48 hours.",
            "updated_min_manpower": 12,
        },
    )
    assert fu_apply.status_code == 200
    assert fu_apply.json()["min_manpower_required"] == 12

    # --- Case F: Additional Approval Policy (Critical / High-Impact Need) ---
    # Needs Officer cannot modify NGO approval policy; NGO Admin can
    assert (
        client.put(
            "/api/v1/needs-officer/policy",
            headers=officer1_hdrs,
            json={
                "ordinary_required_approvers": 1,
                "sensitive_required_approvers": 2,
                "require_additional_approval_for_critical": True,
                "high_manpower_threshold": 25,
                "allow_ngo_admin_additional_approval": True,
                "allow_self_approval_ordinary": True,
            },
        ).status_code
        == 403
    )
    pol_upd = client.put(
        "/api/v1/needs-officer/policy",
        headers=admin_a_hdrs,
        json={
            "ordinary_required_approvers": 1,
            "sensitive_required_approvers": 2,
            "require_additional_approval_for_critical": True,
            "high_manpower_threshold": 25,
            "allow_ngo_admin_additional_approval": True,
            "allow_self_approval_ordinary": True,
        },
    )
    assert pol_upd.status_code == 200

    crit_draft = client.post(
        "/api/v1/needs-officer/drafts",
        headers=officer1_hdrs,
        json={
            "title": "Critical Medical Evacuation Support",
            "description": "Urgent medical team and transport needed for isolated island clinic.",
            "branch_id": str(a_hq.id),
            "address_line": "Island Clinic Block B",
            "locality": "Sagar Island",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "urgency": "critical",
            "category": "healthcare",
            "required_skills": [{"skill_code": "medical_doctor", "min_people": 2}],
            "manpower_required": False,
            "contact_name": "Officer One",
            "contact_phone": "+919830000101",
            "is_sensitive_or_high_impact": True,
        },
    )
    assert crit_draft.status_code == 201
    crit_id = crit_draft.json()["id"]
    sub_crit = client.post(
        f"/api/v1/needs-officer/drafts/{crit_id}/submit", headers=officer1_hdrs
    )
    assert sub_crit.status_code == 200
    assert sub_crit.json()["required_approvals_count"] == 2

    # Officer 1 approves Step 1 -> awaits additional approval
    step1 = client.post(
        f"/api/v1/needs-officer/approvals/{crit_id}/decision",
        headers=officer1_hdrs,
        json={"decision": "approved"},
    )
    assert step1.status_code == 200
    assert step1.json()["workflow_status"] == "awaiting_additional_approval"
    assert step1.json()["completed_approvals_count"] == 1

    # Officer 1 CANNOT self-approve Step 2!
    assert (
        client.post(
            f"/api/v1/needs-officer/approvals/{crit_id}/decision",
            headers=officer1_hdrs,
            json={"decision": "approved"},
        ).status_code
        == 403
    )

    # NGO Admin completes Step 2 additional approval (permitted by policy!)
    step2 = client.post(
        f"/api/v1/needs-officer/approvals/{crit_id}/decision",
        headers=admin_a_hdrs,
        json={
            "decision": "approved",
            "reason": "Confirmed medical resource availability.",
        },
    )
    assert step2.status_code == 200
    assert step2.json()["workflow_status"] == "approved"
    assert len(step2.json()["approval_history"]) == 2

    # --- Case G: Collaboration Request published to Need Pool (Sanitized!) ---
    cr_resp = client.post(
        "/api/v1/needs-officer/collaborations",
        headers=officer1_hdrs,
        json={
            "source_need_id": draft_id,
            "title": "Partner Support: 200 Water Filtration Kits",
            "assistance_sought": "Seeking partner NGO to supply and transport 200 water filtration kits.",
            "assistance_type": "resource",
            "requested_resources": [
                {"name": "Water Filtration Kit", "quantity": 200, "unit": "kits"}
            ],
            "urgency": "high",
            "publish_immediately": False,
        },
    )
    assert cr_resp.status_code == 201
    cr_id = cr_resp.json()["id"]
    assert cr_resp.json()["status"] == "draft"
    assert cr_resp.json()["pool_need_id"] is None

    pub_resp = client.post(
        f"/api/v1/needs-officer/collaborations/{cr_id}/publish", headers=officer1_hdrs
    )
    assert pub_resp.status_code == 200
    pool_need_id = pub_resp.json()["pool_need_id"]
    assert pool_need_id is not None
    assert pool_need_id != draft_id  # Separate public coordination object!

    # Partner NGO B discovers it in existing Need Pool (no private address_line exposed!)
    pool_after = client.get("/api/v1/needs/pool", headers=partner_hdrs)
    assert pool_after.status_code == 200
    matched_pool = next(
        (n for n in pool_after.json()["items"] if n["id"] == pool_need_id), None
    )
    assert matched_pool is not None
    assert "address_line" not in matched_pool

    # Partner NGO B responds via existing Need Pool collaboration workflow
    partner_req = client.post(
        f"/api/v1/needs/{pool_need_id}/collaborations",
        headers=partner_hdrs,
        json={
            "proposed_contribution": "We can dispatch 200 filtration kits from Durgapur warehouse.",
            "contributed_resources": [
                {"name": "Water Filtration Kit", "quantity": 200, "unit": "kits"}
            ],
        },
    )
    assert partner_req.status_code == 201
    collab_id = partner_req.json()["id"]

    # Originating NGO officer sees partner response & accepts it
    accept_resp = client.post(
        f"/api/v1/needs-officer/collaborations/{cr_id}/responses/{collab_id}/review",
        headers=officer1_hdrs,
        json={"decision": "approve"},
    )
    assert accept_resp.status_code == 200
    assert accept_resp.json()["status"] == "accepted"
    assert "Partner Aid Network" in accept_resp.json()["accepted_ngo_names"]

    # Raise issue & mark completed audited
    issue_resp = client.post(
        f"/api/v1/needs-officer/collaborations/{cr_id}/raise-issue",
        headers=officer1_hdrs,
        json={"reason": "Ferry delay postponed kit handoff by 6 hours."},
    )
    assert issue_resp.status_code == 200
    assert issue_resp.json()["status"] == "issue_raised"

    comp_resp = client.post(
        f"/api/v1/needs-officer/collaborations/{cr_id}/complete",
        headers=officer1_hdrs,
        json={"completion_notes": "All 200 kits received and verified."},
    )
    assert comp_resp.status_code == 200
    assert comp_resp.json()["status"] == "completed"
    assert len(comp_resp.json()["audit_history"]) >= 5


# =============================================================================
# 3. Live PostgreSQL Migration 0012 Verification (upgrade -> downgrade -> re-upgrade)
# =============================================================================


def test_alembic_0012_upgrade_downgrade_reupgrade_postgresql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify migration 0012 cleanly creates, rolls back, and re-creates WP7 tables on PostgreSQL."""
    db_url = get_test_database_url()
    if not db_url:
        pytest.skip("PostgreSQL TEST_DATABASE_URL not configured.")

    test_settings = Settings(database_url=db_url, migration_database_url=db_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))

    engine = create_engine(db_url)
    wp7_tables = [
        "needs_officer_audit_logs",
        "need_collaboration_requests",
        "need_approval_records",
        "need_source_submissions",
        "assessment_group_submissions",
        "assessment_groups",
        "field_submission_attachments",
        "field_submissions",
        "ngo_need_approval_policies",
    ]
    try:
        # Ensure clean baseline from 0011 if previously left dirty
        command.upgrade(cfg, "head")
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        for tbl in wp7_tables:
            assert tbl in tables, f"Expected table '{tbl}' after upgrade to 0012"
        need_cols = {c["name"] for c in insp.get_columns("community_needs")}
        assert "visibility_scope" in need_cols
        assert "workflow_status" in need_cols
        assert "required_skills" in need_cols
        assert "manpower_required" in need_cols

        # Downgrade to 0011 (rolling back 0013 and 0012 cleanly)
        command.downgrade(cfg, "0011_needs_and_collaboration")
        insp_down = inspect(engine)
        tables_down = set(insp_down.get_table_names())
        for tbl in wp7_tables:
            assert tbl not in tables_down, f"Expected '{tbl}' dropped after downgrade"
        need_cols_down = {c["name"] for c in insp_down.get_columns("community_needs")}
        assert "visibility_scope" not in need_cols_down

        # Re-upgrade cleanly to head
        command.upgrade(cfg, "head")
        insp_reup = inspect(engine)
        tables_reup = set(insp_reup.get_table_names())
        for tbl in wp7_tables:
            assert tbl in tables_reup
        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            assert ver == "0018_reporter_distribution_verification_pool"
    finally:
        engine.dispose()
