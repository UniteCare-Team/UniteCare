"""End-to-end backend tests for Need Officer Need Requests Intake & Complete Workflow.

Covers:
1. Urgency-ranked Need Requests list (Critical -> High -> Moderate -> Low, oldest unresolved first)
2. Status tabs (All, Pending Review, Inquiry Requested, Accepted, Invalid / Rejected)
3. Strict authorization, cross-NGO isolation (`specific_ngo`), restricted accounts, branch scoping
4. Request Inquiry + Independent Field Reporter reply + subsequent acceptance
5. Mark Invalid with category + reason, exclusion from Verified Pool / Active Needs, conflict on accept
6. Atomic exclusive acceptance -> ONE FieldSubmission (no premature My Active Needs), attachment carry-over,
   409 Conflict for concurrent second NGO, immutable `original_submission_snapshot`
7. Full downstream pipeline: Accept Request -> Field Submission -> Correct/Verify -> Assessment Group ->
   Finalize -> Generate Need Draft -> Human Approval -> My Active Needs
8. Alembic Migration 0019 upgrade / downgrade / re-upgrade safety.
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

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
    ScopeType,
)
from app.main import create_app
from app.needs.enums import (
    NeedDistributionMode,
    NeedVerificationStatus,
)
from app.needs.models import CommunityNeed, NeedCollaboration
from app.needs_officer.models import FieldSubmission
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

BACKEND_DIR = Path(__file__).resolve().parents[1]
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"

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
        document_storage_dir=str(tmp_path / "docs"),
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
def client(db_session: Session, test_settings: Settings):
    app = create_app()
    storage = LocalDiskFileStorage(settings=test_settings)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_file_storage] = lambda: storage
    with TestClient(app, base_url="https://testserver") as tc:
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
    if account_status != AccountStatus.ACTIVE:
        user.status = account_status.value
        session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return {"Authorization": f"Bearer {token}"}, user


def _create_reporter_need(
    client: TestClient,
    reporter_headers: dict[str, str],
    *,
    title: str,
    urgency: str = "medium",
    category: str = "food_and_nutrition",
    distribution_mode: str = NeedDistributionMode.ALL_ELIGIBLE_NGOS.value,
    target_organization_id: str | None = None,
    locality: str = "Ward 14",
    city: str = "Kolkata",
) -> str:
    payload: dict[str, object] = {
        "title": title,
        "description": f"Detailed field observation for {title}",
        "category": category,
        "urgency": urgency,
        "locality": locality,
        "city": city,
        "district": "Kolkata",
        "state_province": "West Bengal",
        "affected_families_count": 12,
        "affected_people_count": 48,
        "distribution_mode": distribution_mode,
        "target_organization_id": target_organization_id,
    }
    resp = client.post("/api/v1/needs", headers=reporter_headers, json=payload)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


def test_need_requests_ranking_filtering_and_permissions(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    org_a, hq_a, b2_a = _create_org_with_branches(
        db_session, name="Relief Alpha", slug="relief-alpha"
    )
    org_b, _, _ = _create_org_with_branches(
        db_session, name="Relief Beta", slug="relief-beta"
    )

    officer_a_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer.a@alpha.org",
        full_name="Officer Alpha",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id)],
    )
    branch_officer_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="branch.officer@alpha.org",
        full_name="Branch Alpha",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.BRANCH, hq_a.id)],
    )
    officer_b_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer.b@beta.org",
        full_name="Officer Beta",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_b.id)],
    )
    plain_admin_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="admin.plain@alpha.org",
        full_name="Plain Admin",
        grants=[(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_a.id)],
        owner_org_id=org_a.id,
    )
    reporter_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="reporter.one@field.org",
        full_name="Field Reporter One",
        grants=[(RoleCode.FIELD_REPORTER, ScopeType.PLATFORM, None)],
    )
    restricted_officer_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="suspended.officer@alpha.org",
        full_name="Suspended Officer",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id)],
        account_status=AccountStatus.SUSPENDED,
    )

    # Authorization checks
    assert (
        client.get(
            "/api/v1/needs-officer/requests", headers=reporter_headers
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/needs-officer/requests", headers=plain_admin_headers
        ).status_code
        == 403
    )
    assert client.get(
        "/api/v1/needs-officer/requests", headers=restricted_officer_headers
    ).status_code in (401, 403)

    # Create requests with varying urgencies & timestamps
    low_id = _create_reporter_need(
        client, reporter_headers, title="Low School Books", urgency="low"
    )
    med_id = _create_reporter_need(
        client, reporter_headers, title="Moderate Ration Packs", urgency="medium"
    )
    high_older_id = _create_reporter_need(
        client, reporter_headers, title="High Water Pump Older", urgency="high"
    )
    high_newer_id = _create_reporter_need(
        client, reporter_headers, title="High Water Pump Newer", urgency="high"
    )
    crit_id = _create_reporter_need(
        client, reporter_headers, title="Critical Cyclone Shelter", urgency="critical"
    )
    specific_a_id = _create_reporter_need(
        client,
        reporter_headers,
        title="Targeted Alpha Oxygen",
        urgency="critical",
        distribution_mode=NeedDistributionMode.SPECIFIC_NGO.value,
        target_organization_id=str(org_a.id),
    )

    # Explicit timestamps so oldest-first tiebreaker is deterministic
    now = datetime.now(UTC)
    times = {
        low_id: now - timedelta(hours=10),
        med_id: now - timedelta(hours=8),
        high_older_id: now - timedelta(hours=6),
        high_newer_id: now - timedelta(hours=4),
        crit_id: now - timedelta(hours=2),
        specific_a_id: now - timedelta(hours=3),
    }
    for nid, ts in times.items():
        row = db_session.get(CommunityNeed, UUID(nid))
        assert row is not None
        row.created_at = ts
    db_session.commit()

    # Check urgency ranking for Alpha: Critical (older first) -> High (older first) -> Medium -> Low
    list_a = client.get(
        "/api/v1/needs-officer/requests?status=pending_review",
        headers=officer_a_headers,
    )
    assert list_a.status_code == 200, list_a.text
    items_a = list_a.json()["items"]
    ids_a = [item["id"] for item in items_a]
    assert ids_a == [
        specific_a_id,
        crit_id,
        high_older_id,
        high_newer_id,
        med_id,
        low_id,
    ]

    # Cross-NGO isolation: Beta must NOT see specific_ngo targeted at Alpha
    list_b = client.get("/api/v1/needs-officer/requests", headers=officer_b_headers)
    assert list_b.status_code == 200
    ids_b = [item["id"] for item in list_b.json()["items"]]
    assert specific_a_id not in ids_b
    assert (
        client.get(
            f"/api/v1/needs-officer/requests/{specific_a_id}", headers=officer_b_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/needs-officer/requests/{specific_a_id}/accept",
            headers=officer_b_headers,
            json={},
        ).status_code
        == 403
    )

    # Search and urgency filter work cleanly
    filtered = client.get(
        "/api/v1/needs-officer/requests?urgency=high&search=Older",
        headers=officer_a_headers,
    )
    assert filtered.status_code == 200
    assert [i["id"] for i in filtered.json()["items"]] == [high_older_id]

    # Branch-scoped officer cannot accept into an unassigned branch (b2_a)
    bad_branch_resp = client.post(
        f"/api/v1/needs-officer/requests/{low_id}/accept",
        headers=branch_officer_headers,
        json={"branch_id": str(b2_a.id)},
    )
    assert bad_branch_resp.status_code == 403

    # Branch-scoped officer succeeds with assigned branch (hq_a)
    ok_branch_resp = client.post(
        f"/api/v1/needs-officer/requests/{low_id}/accept",
        headers=branch_officer_headers,
        json={"branch_id": str(hq_a.id)},
    )
    assert ok_branch_resp.status_code == 200, ok_branch_resp.text


def test_inquiry_reply_invalid_exclusion_and_full_pipeline_e2e(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    org_a, _, _ = _create_org_with_branches(
        db_session, name="Janaseva Trust", slug="janaseva-trust"
    )
    org_b, _, _ = _create_org_with_branches(
        db_session, name="Sahayata Mission", slug="sahayata-mission"
    )

    officer_a_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer@janaseva.org",
        full_name="Officer Janaseva",
        grants=[
            (RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id),
            (RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_a.id),
        ],
        owner_org_id=org_a.id,
    )
    officer_a2_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer2@janaseva.org",
        full_name="Second Approver Janaseva",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_a.id)],
    )
    officer_b_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="officer@sahayata.org",
        full_name="Officer Sahayata",
        grants=[(RoleCode.NEEDS_OFFICER, ScopeType.ORGANIZATION, org_b.id)],
    )
    reporter_headers, _ = _make_auth_headers(
        db_session,
        test_settings,
        email="reporter.field@community.org",
        full_name="Anita Devi",
        grants=[(RoleCode.FIELD_REPORTER, ScopeType.PLATFORM, None)],
    )

    # 1. Invalid workflow: mark spam/invalid -> excluded from Verified Pool & Active Needs
    spam_id = _create_reporter_need(
        client, reporter_headers, title="Unverified Rumor Need", urgency="medium"
    )
    bad_invalid = client.post(
        f"/api/v1/needs-officer/requests/{spam_id}/invalid",
        headers=officer_a_headers,
        json={"invalid_category": "spam", "reason": "no"},
    )
    assert bad_invalid.status_code == 422

    mark_invalid = client.post(
        f"/api/v1/needs-officer/requests/{spam_id}/invalid",
        headers=officer_a_headers,
        json={
            "invalid_category": "fabricated",
            "reason": "Cross-check with ward office confirmed no flood shelter exists at this location.",
        },
    )
    assert mark_invalid.status_code == 200, mark_invalid.text
    invalid_data = mark_invalid.json()
    assert invalid_data["verification_status"] == NeedVerificationStatus.REJECTED.value
    assert invalid_data["invalid_category"] == "fabricated"

    # Filtered into 'invalid' bucket, NOT in verified pool or active needs, and cannot be accepted
    assert [
        i["id"]
        for i in client.get(
            "/api/v1/needs-officer/requests?status=invalid", headers=officer_a_headers
        ).json()["items"]
    ] == [spam_id]
    assert [
        i["id"]
        for i in client.get("/api/v1/needs/pool", headers=officer_a_headers).json()[
            "items"
        ]
    ] == []
    assert (
        client.post(
            f"/api/v1/needs-officer/requests/{spam_id}/accept",
            headers=officer_a_headers,
            json={},
        ).status_code
        == 409
    )

    # 2. Create real reporter need with private PNG evidence attachment
    need_id = _create_reporter_need(
        client,
        reporter_headers,
        title="Ward 14 Flood Emergency Food & Medical Support",
        urgency="critical",
        category="food_and_nutrition",
        locality="Ward 14 Riverside",
    )
    ev_resp = client.post(
        f"/api/v1/needs/{need_id}/attachments",
        headers=reporter_headers,
        json={
            "file_name": "flood-camp.png",
            "mime_type": "image/png",
            "content_base64": base64.b64encode(_VALID_PNG_BYTES).decode("ascii"),
            "attachment_kind": "photograph",
            "caption": "Community camp at Ward 14 school",
        },
    )
    assert ev_resp.status_code in (200, 201), ev_resp.text

    # 3. Officer requests Inquiry -> status becomes inquiry_requested & Overview reflects it
    inq_resp = client.post(
        f"/api/v1/needs-officer/requests/{need_id}/inquire",
        headers=officer_a_headers,
        json={
            "message": "Please confirm exact landmark and whether infant formula is needed."
        },
    )
    assert inq_resp.status_code == 200, inq_resp.text
    assert inq_resp.json()["verification_status"] == "inquiry_requested"

    ov = client.get("/api/v1/needs-officer/overview", headers=officer_a_headers).json()
    assert ov["counts"]["need_requests_inquiry_count"] >= 1

    # Reporter sees inquiry & replies via POST /needs/{id}/inquiry-response
    rep_view = client.get(f"/api/v1/needs/{need_id}", headers=reporter_headers)
    assert rep_view.status_code == 200
    assert (
        rep_view.json()["inquiry_message"]
        == "Please confirm exact landmark and whether infant formula is needed."
    )

    reply_resp = client.post(
        f"/api/v1/needs/{need_id}/inquiry-response",
        headers=reporter_headers,
        json={
            "response_message": "Near Netaji Primary School gate; 9 infants need formula and ORS.",
            "additional_context": "Approximately 15 families affected near the east embankment.",
        },
    )
    assert reply_resp.status_code == 200, reply_resp.text
    assert reply_resp.json()["verification_status"] == "under_verification"
    assert (
        "Near Netaji Primary School gate; 9 infants need formula and ORS."
        in reply_resp.json()["inquiry_response"]
    )
    assert "Approximately 15 families affected" in reply_resp.json()["inquiry_response"]

    # 4. Officer accepts request -> atomically creates ONE FieldSubmission, NO premature Active Need
    accept_resp = client.post(
        f"/api/v1/needs-officer/requests/{need_id}/accept",
        headers=officer_a_headers,
        json={"notes": "Claiming for immediate assessment & dispatch intake."},
    )
    assert accept_resp.status_code == 200, accept_resp.text
    accept_body = accept_resp.json()
    submission_id = accept_body["field_submission_id"]
    assert accept_body["request"]["accepted_field_submission_id"] == submission_id
    assert accept_body["request"]["occupancy_status"] == "claimed"

    # Premature check: NO NeedCollaboration & NOT in My Active Needs yet!
    assert (
        db_session.query(NeedCollaboration)
        .filter(NeedCollaboration.need_id == UUID(need_id))
        .count()
        == 0
    )
    assert (
        client.get("/api/v1/needs-officer/approved", headers=officer_a_headers).json()[
            "items"
        ]
        == []
    )
    assert (
        client.get("/api/v1/needs/active", headers=officer_a_headers).json()["items"]
        == []
    )

    # Concurrency/Exclusivity check: Second NGO gets 409 Conflict!
    conflict_b = client.post(
        f"/api/v1/needs-officer/requests/{need_id}/accept",
        headers=officer_b_headers,
        json={},
    )
    assert conflict_b.status_code == 409

    # Same NGO re-accepting returns conflict cleanly without creating duplicate FieldSubmission
    assert (
        client.post(
            f"/api/v1/needs-officer/requests/{need_id}/accept",
            headers=officer_a_headers,
            json={},
        ).status_code
        == 409
    )
    assert (
        db_session.query(FieldSubmission)
        .filter(FieldSubmission.source_community_need_id == UUID(need_id))
        .count()
        == 1
    )

    # 5. Inspect created FieldSubmission: provenance, immutable snapshot, copied downloadable attachment
    sub_detail = client.get(
        f"/api/v1/needs-officer/submissions/{submission_id}", headers=officer_a_headers
    )
    assert sub_detail.status_code == 200, sub_detail.text
    sub_json = sub_detail.json()
    assert sub_json["source_community_need_id"] == need_id
    assert sub_json["intake_provenance"]["origin"] == "independent_reporter_request"
    assert (
        sub_json["original_submission_snapshot"]["title"]
        == "Ward 14 Flood Emergency Food & Medical Support"
    )
    assert len(sub_json["attachments"]) == 1
    att_id = sub_json["attachments"][0]["id"]
    dl_att = client.get(
        f"/api/v1/needs-officer/submissions/{submission_id}/attachments/{att_id}/download",
        headers=officer_a_headers,
    )
    assert dl_att.status_code == 200
    assert dl_att.content == _VALID_PNG_BYTES

    # Correct/complete missing fields via PATCH /correct without overwriting original snapshot
    corr_resp = client.patch(
        f"/api/v1/needs-officer/submissions/{submission_id}/correct",
        headers=officer_a_headers,
        json={
            "landmark": "Netaji Primary School Gate",
            "pin_code": "700014",
            "affected_people_count": 60,
            "correction_reason": "Added verified landmark and PIN code from reporter inquiry.",
        },
    )
    assert corr_resp.status_code == 200, corr_resp.text
    assert corr_resp.json()["landmark"] == "Netaji Primary School Gate"
    assert (
        corr_resp.json()["original_submission_snapshot"]["title"]
        == "Ward 14 Flood Emergency Food & Medical Support"
    )

    # 6. Downstream Pipeline: Group -> Finalize -> Generate Draft -> Submit -> Approve -> My Active Needs
    grp_resp = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer_a_headers,
        json={
            "title": "Ward 14 Riverside Relief Group",
            "locality": "Ward 14 Riverside",
            "submission_ids": [submission_id],
        },
    )
    assert grp_resp.status_code in (200, 201), grp_resp.text
    group_id = grp_resp.json()["id"]

    fin_resp = client.post(
        f"/api/v1/needs-officer/groups/{group_id}/finalize",
        headers=officer_a_headers,
        json={"notes": "Verified single-need relief intake ready for drafting."},
    )
    assert fin_resp.status_code == 200, fin_resp.text

    draft_resp = client.post(
        f"/api/v1/needs-officer/groups/{group_id}/generate-draft",
        headers=officer_a_headers,
    )
    assert draft_resp.status_code in (200, 201), draft_resp.text
    draft_id = draft_resp.json()["id"]

    patch_draft = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_id}",
        headers=officer_a_headers,
        json={
            "contact_name": "Ward 14 Relief Coordinator",
            "contact_phone": "+919830000111",
        },
    )
    assert patch_draft.status_code == 200, patch_draft.text

    submit_draft = client.post(
        f"/api/v1/needs-officer/drafts/{draft_id}/submit",
        headers=officer_a_headers,
    )
    assert submit_draft.status_code == 200, submit_draft.text

    # Before approval, STILL must not appear in My Active Needs!
    assert (
        client.get("/api/v1/needs-officer/approved", headers=officer_a_headers).json()[
            "items"
        ]
        == []
    )

    # Human Final Approval -> appears in My Active Needs (/needs-officer/approved)
    approve_resp = client.post(
        f"/api/v1/needs-officer/approvals/{draft_id}/decision",
        headers=officer_a_headers,
        json={
            "decision": "approved",
            "reason": "Verified urgent shelter relief request.",
        },
    )
    assert approve_resp.status_code == 200, approve_resp.text

    # Critical urgency triggers second-approver policy; confirm second officer completes approval
    if approve_resp.json()["workflow_status"] == "awaiting_additional_approval":
        approve_resp_2 = client.post(
            f"/api/v1/needs-officer/approvals/{draft_id}/decision",
            headers=officer_a2_headers,
            json={"decision": "approved", "reason": "Second human sign-off completed."},
        )
        assert approve_resp_2.status_code == 200, approve_resp_2.text
        assert approve_resp_2.json()["workflow_status"] == "approved"

    approved_list = client.get(
        "/api/v1/needs-officer/approved", headers=officer_a_headers
    ).json()
    assert [item["id"] for item in approved_list["items"]] == [draft_id]


def test_alembic_0019_upgrade_downgrade_reupgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "m0019_test.sqlite3"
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
    cn_cols = {c["name"] for c in insp.get_columns("community_needs")}
    fs_cols = {c["name"] for c in insp.get_columns("field_submissions")}
    assert {
        "inquiry_message",
        "inquiry_requested_at",
        "inquiry_response",
        "invalid_category",
        "accepted_field_submission_id",
    }.issubset(cn_cols)
    assert "source_community_need_id" in fs_cols
    eng.dispose()

    command.downgrade(cfg, "0018_reporter_distribution_verification_pool")
    eng = create_engine(db_url)
    insp = inspect(eng)
    assert "accepted_field_submission_id" not in {
        c["name"] for c in insp.get_columns("community_needs")
    }
    assert "source_community_need_id" not in {
        c["name"] for c in insp.get_columns("field_submissions")
    }
    eng.dispose()

    command.upgrade(cfg, "head")
    eng = create_engine(db_url)
    assert "accepted_field_submission_id" in {
        c["name"] for c in inspect(eng).get_columns("community_needs")
    }
    eng.dispose()
