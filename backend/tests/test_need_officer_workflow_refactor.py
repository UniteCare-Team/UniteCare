"""Backend tests for the simplified Need Officer workflow refactor.

Covers:
1. Field Submissions preserve all original reports and include linked assessment_groups.
2. Assessment Groups support extensible category filtering, Critical-first priority sorting,
   and accurate confirmed vs pending duplicate counts.
3. Assistive AI draft synthesis (`POST /api/v1/needs-officer/drafts/assist`) synthesizes
   strictly non-PII operational fields, surfaces unverified/conflict warnings without
   auto-summing, logs `draft.ai_assisted`, and enforces org/role permissions.
4. Drafts save `ai_provenance` & officer-overridden `required_resources` without auto-submitting,
   then flow cleanly through Submit -> Approval -> NGO Active Needs.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.identity import (
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.needs_officer.models import NeedsOfficerAuditLog
from app.organizations.enums import (
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink
from tests.test_needs_officer_workspace_upgrade import (
    _setup_org_and_officer,
    client,  # noqa: F401
    db_session,  # noqa: F401
    test_settings,  # noqa: F401
)


def _create_other_org_officer_headers(
    session: Session, settings: Settings
) -> dict[str, str]:
    other_org = Organization(
        name="Other NGO Relief",
        display_name="Other NGO",
        slug=f"other-ngo-{uuid4().hex[:6]}",
        registration_number=f"REG-{uuid4().hex[:8].upper()}",
        category=OrganizationCategory.HEALTHCARE.value,
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="other@other-ngo.org",
        contact_phone="+919830099900",
        city="Howrah",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add(other_org)
    session.flush()
    identity = IdentityService(session)
    user, ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"other-officer-{uuid4().hex[:6]}@other-ngo.org",
        full_name="Other Officer",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=other_org.id,
    )
    session.commit()
    principal = identity.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    sink = MobileMemoryTokenSink()
    SessionService(session=session, settings=settings).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return {"Authorization": f"Bearer {token}"}


def test_groups_priority_sorting_category_filtering_and_duplicate_counts(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Assessment Groups sort Critical-first, filter by category, and track duplicate state accurately."""
    _, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    # Create two Food reports (Ward 4: critical) and one Medical report (Ward 9: medium)
    food_primary = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Ward 4 Flood Dry Ration Shortage",
            "description": "30 families isolated in Ward 4 require emergency dry rations.",
            "branch_id": str(hq.id),
            "locality": "Ward 4",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "food_and_nutrition",
            "urgency": "critical",
            "affected_families_count": 30,
            "affected_people_count": 120,
            "beneficiary_contact_name": "Secret Beneficiary Name",
            "beneficiary_contact_phone": "+919900112233",
            "beneficiary_contact_email": "private-beneficiary@example.org",
        },
    )
    assert food_primary.status_code == 201, food_primary.text
    food_1_id = food_primary.json()["id"]

    food_follow_up = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Ward 4 Additional Household List",
            "description": "45 families reported in neighboring Ward 4 lane.",
            "branch_id": str(hq.id),
            "locality": "Ward 4",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "food_and_nutrition",
            "urgency": "high",
            "affected_families_count": 45,
            "affected_people_count": 180,
        },
    )
    assert food_follow_up.status_code == 201, food_follow_up.text
    food_2_id = food_follow_up.json()["id"]

    med_res = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Ward 9 Mobile ORS & Fever Kits",
            "description": "Clinic outpost requesting pediatric ORS and basic first aid.",
            "branch_id": str(hq.id),
            "locality": "Ward 9",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "healthcare",
            "urgency": "medium",
            "affected_people_count": 20,
        },
    )
    assert med_res.status_code == 201, med_res.text
    med_id = med_res.json()["id"]

    # Create Medical group first, then Food group
    med_group_res = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer_headers,
        json={
            "title": "Ward 9 Medical Triage",
            "locality": "Ward 9",
            "branch_id": str(hq.id),
            "submission_ids": [med_id],
        },
    )
    assert med_group_res.status_code == 201, med_group_res.text

    food_group_res = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer_headers,
        json={
            "title": "Ward 4 Food Relief Cluster",
            "locality": "Ward 4",
            "branch_id": str(hq.id),
            "submission_ids": [food_1_id, food_2_id],
        },
    )
    assert food_group_res.status_code == 201, food_group_res.text
    food_group_id = food_group_res.json()["id"]

    # Default priority sorting puts Critical Food group ahead of Medium Medical group
    groups_all = client.get(
        "/api/v1/needs-officer/groups?sort_by=priority",
        headers=officer_headers,
    )
    assert groups_all.status_code == 200, groups_all.text
    items = groups_all.json()["items"]
    assert len(items) == 2
    assert items[0]["id"] == food_group_id
    assert items[0]["highest_urgency"] == "critical"
    assert items[0]["primary_category"] == "food_and_nutrition"
    assert items[0]["submission_count"] == 2
    assert items[0]["confirmed_duplicate_count"] == 0

    # Category filter returns only matching domain
    groups_med = client.get(
        "/api/v1/needs-officer/groups?category=healthcare",
        headers=officer_headers,
    )
    assert groups_med.status_code == 200
    assert len(groups_med.json()["items"]) == 1
    assert groups_med.json()["items"][0]["primary_category"] == "healthcare"

    # Active incoming Field Submissions queue excludes grouped submissions,
    # while progressed/history view preserves them with clickable group linkage
    active_list = client.get(
        "/api/v1/needs-officer/submissions",
        headers=officer_headers,
    )
    assert active_list.status_code == 200
    assert all(s["id"] != food_1_id for s in active_list.json()["items"])

    subs_list = client.get(
        "/api/v1/needs-officer/submissions?queue_scope=progressed",
        headers=officer_headers,
    )
    assert subs_list.status_code == 200
    subs_by_id = {s["id"]: s for s in subs_list.json()["items"]}
    assert subs_by_id[food_1_id]["assessment_groups"][0]["id"] == food_group_id
    assert subs_by_id[food_2_id]["assessment_groups"][0]["id"] == food_group_id


def test_ai_assist_non_pii_warnings_permissions_and_approval_handoff(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """AI Assist synthesizes non-PII data, flags unverified conflicts, logs audit, and allows edit -> approve."""
    _, hq, officer_headers, vol_headers, _admin_headers = _setup_org_and_officer(
        db_session, test_settings
    )
    other_officer_headers = _create_other_org_officer_headers(db_session, test_settings)

    s1 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Gosaba Ward 2 Ration Request",
            "description": "20 families need dry ration kits after embankment breach.",
            "branch_id": str(hq.id),
            "locality": "Gosaba Ward 2",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "food_and_nutrition",
            "urgency": "critical",
            "affected_families_count": 20,
            "affected_people_count": 85,
            "beneficiary_contact_name": "Confidential Household Lead",
            "beneficiary_contact_phone": "+919876543210",
            "beneficiary_contact_email": "secret-lead@example.org",
        },
    ).json()

    s2 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Gosaba Ward 2 Second Count",
            "description": "Different volunteer counted 35 families in Ward 2 school.",
            "branch_id": str(hq.id),
            "locality": "Gosaba Ward 2",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "food_and_nutrition",
            "urgency": "high",
            "affected_families_count": 35,
        },
    ).json()

    group = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer_headers,
        json={
            "title": "Gosaba Ward 2 Food Assessment",
            "locality": "Gosaba Ward 2",
            "branch_id": str(hq.id),
            "submission_ids": [s1["id"], s2["id"]],
        },
    ).json()

    # Volunteer role must be rejected
    vol_deny = client.post(
        "/api/v1/needs-officer/drafts/assist",
        headers=vol_headers,
        json={"assessment_group_id": group["id"]},
    )
    assert vol_deny.status_code == 403

    # Cross-NGO officer must be denied (403/404 scoped out)
    cross_org_deny = client.post(
        "/api/v1/needs-officer/drafts/assist",
        headers=other_officer_headers,
        json={"assessment_group_id": group["id"]},
    )
    assert cross_org_deny.status_code in (403, 404)

    # Authorized officer triggers AI Assist
    assist_res = client.post(
        "/api/v1/needs-officer/drafts/assist",
        headers=officer_headers,
        json={"assessment_group_id": group["id"]},
    )
    assert assist_res.status_code == 200, assist_res.text
    payload = assist_res.json()

    # Non-PII guarantee: beneficiary contacts must NOT appear anywhere in AI output or provenance
    serialized = str(payload)
    assert "Confidential Household Lead" not in serialized
    assert "+919876543210" not in serialized
    assert "secret-lead@example.org" not in serialized

    assert payload["category"] == "food_and_nutrition"
    assert payload["urgency"] == "critical"
    assert len(payload["recommended_resources"]) >= 1
    assert any(
        "Conflicting" in w or "not been verified" in w
        for w in payload["verification_warnings"]
    )
    assert "urgency" in payload["uncertain_fields"]
    assert payload["ai_provenance"]["pii_excluded"] is True
    assert len(payload["source_report_references"]) == 2

    # Verify draft.ai_assisted audit entry recorded
    audit_rows = (
        db_session.execute(
            select(NeedsOfficerAuditLog).where(
                NeedsOfficerAuditLog.action == "draft.ai_assisted"
            )
        )
        .scalars()
        .all()
    )
    assert len(audit_rows) == 1
    assert audit_rows[0].entity_id == UUID(group["id"])

    # Officer overrides quantity & creates Need Draft (does NOT auto-submit)
    draft_res = client.post(
        "/api/v1/needs-officer/drafts",
        headers=officer_headers,
        json={
            "title": payload["suggested_title"],
            "description": payload["problem_summary"],
            "branch_id": str(hq.id),
            "assessment_group_id": group["id"],
            "source_submission_ids": [s1["id"], s2["id"]],
            "locality": payload["locality"],
            "city": payload["city"],
            "state_province": payload["state_province"],
            "country_code": "IN",
            "category": payload["category"],
            "urgency": "high",  # Officer overrides urgency from critical -> high
            "required_resources": [
                {"name": "Dry Ration Kit", "quantity": 28, "unit": "kits"}
            ],
            "contact_name": "Ananya Bose",
            "contact_phone": "+919830000101",
            "ai_provenance": {
                **payload["ai_provenance"],
                "beneficiary_contact_phone": "SHOULD_BE_STRIPPED",
            },
        },
    )
    assert draft_res.status_code == 201, draft_res.text
    draft = draft_res.json()
    assert draft["workflow_status"] == "draft"
    assert draft["urgency"] == "high"
    assert draft["required_resources"][0]["quantity"] == 28
    assert "beneficiary_contact_phone" not in (draft.get("ai_provenance") or {})

    # Submit Draft -> Approve -> Lands in Approved Needs / NGO Active Needs
    submit_res = client.post(
        f"/api/v1/needs-officer/drafts/{draft['id']}/submit",
        headers=officer_headers,
    )
    assert submit_res.status_code == 200, submit_res.text
    assert submit_res.json()["workflow_status"] == "pending_approval"

    approve_res = client.post(
        f"/api/v1/needs-officer/approvals/{draft['id']}/decision",
        headers=officer_headers,
        json={"decision": "approved", "reason": "Verified counts and quantities."},
    )
    assert approve_res.status_code == 200, approve_res.text
    assert approve_res.json()["workflow_status"] == "approved"

    approved_list = client.get(
        "/api/v1/needs-officer/approved",
        headers=officer_headers,
    )
    assert approved_list.status_code == 200
    assert any(item["id"] == draft["id"] for item in approved_list.json()["items"])
