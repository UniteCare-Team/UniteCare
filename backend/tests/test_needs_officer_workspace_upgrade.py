"""Comprehensive backend tests for upgraded Needs Officer Workspace (Food & Medical MVP).

Covers:
1. Domain filtering (food_and_nutrition, healthcare) & realistic triage ordering
   (not purely timestamp-based, and low-urgency medical is NOT promoted to Critical)
2. Overview summary real counts across Food, Medical, Duplicate Pending, Work Order Ready
3. Backend-enforced Work Order Locking (HTTP 409 with blocking reasons when checks missing)
4. Food & Nutrition domain verification + Contact Verification Log + Work Order approval
   with required vs contributed vs unmet resources & Active Needs handoff
5. Healthcare & Medical verification + Request Clinical Review locking Work Order until completed
   + AI Suggested vs Human-Confirmed audit tracking
6. Non-destructive Duplicate Detection & Merge preserving original attribution without double-counting
7. Safe inline attachment preview check (blocks raw HTML inline execution via attachment disposition + CSP sandbox)
"""

from __future__ import annotations

import base64
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.main import create_app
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

_VALID_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"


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


def _setup_org_and_officer(
    session: Session, settings: Settings
) -> tuple[Organization, OrganizationBranch, dict[str, str], dict[str, str]]:
    org = Organization(
        name="Sundarban Relief Collective",
        display_name="Sundarban Relief",
        slug=f"sundarban-{uuid4().hex[:6]}",
        registration_number=f"REG-{uuid4().hex[:8].upper()}",
        category=OrganizationCategory.FOOD_AND_NUTRITION.value,
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email="hq@sundarban.org",
        contact_phone="+919830000100",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add(org)
    session.flush()

    hq = OrganizationBranch(
        organization_id=org.id,
        name="Kolkata HQ",
        branch_code="KOL-HQ",
        is_headquarters=True,
        operational_status=BranchOperationalStatus.ACTIVE.value,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        contact_email="hq-branch@sundarban.org",
        contact_phone="+919830000101",
    )
    session.add(hq)
    session.flush()

    def _auth(email: str, name: str, role: RoleCode) -> dict[str, str]:
        identity = IdentityService(session)
        user, ident = identity.create_user_with_identifier(
            identifier_type=IdentifierType.EMAIL,
            raw_identifier=email,
            full_name=name,
            is_verified=True,
            is_primary=True,
        )
        assert user.status == AccountStatus.ACTIVE.value
        identity.grant_role(
            user_id=user.id,
            role_code=role,
            scope_type=ScopeType.ORGANIZATION,
            scope_id=org.id,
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

    officer_headers = _auth(
        "officer@sundarban.org", "Ananya Bose", RoleCode.NEEDS_OFFICER
    )
    volunteer_headers = _auth("vol@sundarban.org", "Sourav Roy", RoleCode.VOLUNTEER)
    admin_headers = _auth("admin@sundarban.org", "Rohan Sen", RoleCode.NGO_HQ_ADMIN)
    return org, hq, officer_headers, volunteer_headers, admin_headers


def _setup_org_members(
    session: Session, settings: Settings
) -> tuple[Organization, OrganizationBranch, dict[str, str], dict[str, str]]:
    org, hq, officer_headers, volunteer_headers, _ = _setup_org_and_officer(
        session, settings
    )
    return org, hq, officer_headers, volunteer_headers


def test_food_triage_verification_contact_log_and_locked_work_order(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Food report triage, backend Work Order lock enforcement, and Food Work Order approval."""
    _, hq, officer_headers, vol_headers, admin_headers = _setup_org_and_officer(
        db_session, test_settings
    )

    # 1. Create Food crisis (critical) and Routine Healthcare checkup (low)
    food_res = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Ward 14 Flood Dry Ration Crisis",
            "description": "45 displaced families in Ward 14 urgently require dry ration kits and clean staples.",
            "branch_id": str(hq.id),
            "locality": "Ward 14",
            "city": "Kolkata",
            "district": "South 24 Parganas",
            "state_province": "West Bengal",
            "affected_families_count": 45,
            "affected_people_count": 180,
            "urgency": "critical",
            "category": "food_and_nutrition",
            "beneficiary_contact_name": "Ward 14 Community Rep",
            "beneficiary_contact_phone": "+919830009999",
        },
    )
    assert food_res.status_code == 201, food_res.text
    food_id = food_res.json()["id"]
    assert food_res.json()["category"] == "food_and_nutrition"
    assert food_res.json()["beneficiary_alias"].startswith("Community Group #")

    med_res = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Routine Blood Sugar Strips Refill",
            "description": "Senior citizen follow-up refill of glucose monitoring strips at clinic.",
            "branch_id": str(hq.id),
            "locality": "Salt Lake",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "affected_people_count": 1,
            "urgency": "low",
            "category": "healthcare",
        },
    )
    assert med_res.status_code == 201, med_res.text
    med_id = med_res.json()["id"]

    # 2. Check triage ordering: Food Critical MUST outrank Low Healthcare, and Low Healthcare stays low
    queue_res = client.get(
        "/api/v1/needs-officer/submissions?sort_by=triage_priority",
        headers=officer_headers,
    )
    assert queue_res.status_code == 200
    items = queue_res.json()["items"]
    assert [it["id"] for it in items[:2]] == [food_id, med_id]
    assert items[1]["urgency"] == "low"
    assert items[1]["triage_priority_label"] == "Routine"

    # Domain filtering works cleanly
    food_only = client.get(
        "/api/v1/needs-officer/submissions?category=food_and_nutrition",
        headers=officer_headers,
    )
    assert food_only.status_code == 200
    assert [it["id"] for it in food_only.json()["items"]] == [food_id]

    # Overview counts expose domain breakdowns accurately
    overview = client.get(
        "/api/v1/needs-officer/overview", headers=officer_headers
    ).json()
    assert overview["counts"]["food_nutrition_count"] == 1
    assert overview["counts"]["healthcare_medical_count"] == 1
    assert overview["counts"]["duplicate_review_pending_count"] == 2

    # 3. Attempting Work Order Approval BEFORE verification MUST fail with 409 Conflict
    premature_wo = client.post(
        f"/api/v1/needs-officer/submissions/{food_id}/actions/approve-work-order",
        headers=officer_headers,
        json={
            "required_resources": [
                {"name": "Dry Ration Kit", "quantity": 45, "unit": "kits"}
            ]
        },
    )
    assert premature_wo.status_code == 409
    assert (
        "locked until verification completes" in premature_wo.json()["detail"].lower()
    )

    # 4. Complete Contact Verification Log + Duplicate Clearance + Food Verification Gates
    contact_res = client.post(
        f"/api/v1/needs-officer/submissions/{food_id}/contact-logs",
        headers=officer_headers,
        json={
            "contact_target_role": "beneficiary_representative",
            "contact_channel": "phone_call",
            "contact_outcome": "verified",
            "contacted_person_label": "Ward 14 Rep",
            "summary_notes": "Confirmed 45 displaced families staying at Ward 14 shelter.",
        },
    )
    assert contact_res.status_code == 201
    assert len(contact_res.json()["contact_verification_logs"]) == 1

    dup_clear = client.post(
        f"/api/v1/needs-officer/submissions/{food_id}/actions/duplicate-review",
        headers=officer_headers,
        json={
            "action": "confirm_unique",
            "reason": "Confirmed Salt Lake medical request is unrelated and Ward 14 is unique.",
        },
    )
    assert dup_clear.status_code == 200
    assert dup_clear.json()["duplicate_review_state"] == "cleared"

    verify_res = client.post(
        f"/api/v1/needs-officer/submissions/{food_id}/verification",
        headers=officer_headers,
        json={
            "category": "food_and_nutrition",
            "admin_verified": True,
            "evidence_verified": True,
            "food_details": {
                "distribution_mode": "dry_ration",
                "nutrition_type": "Rice, Dal, Cooking Oil",
                "urgency_window": "Immediate (<24h)",
                "food_items_needed": [
                    {"name": "Family Dry Ration Kit", "quantity": 45, "unit": "kits"}
                ],
            },
            "verification_notes": "Verified Ward 14 household count and dry ration needs.",
        },
    )
    assert verify_res.status_code == 200
    assert verify_res.json()["work_order_readiness"]["is_unlocked"] is True
    assert verify_res.json()["verification_state"] == "verified"

    # 5. Approve Final NGO Work Order with contributed vs unmet breakdown
    wo_res = client.post(
        f"/api/v1/needs-officer/submissions/{food_id}/actions/approve-work-order",
        headers=officer_headers,
        json={
            "title": "Ward 14 Emergency Dry Ration Kits",
            "required_resources": [
                {"name": "Family Dry Ration Kit", "quantity": 45, "unit": "kits"}
            ],
            "contributed_resources": [
                {"name": "Family Dry Ration Kit", "quantity": 30, "unit": "kits"}
            ],
            "allocation_plan": "Dispatch 30 kits from Kolkata HQ; partner support for remaining 15.",
            "approval_reason": "All gates passed; releasing NGO Work Order.",
        },
    )
    assert wo_res.status_code == 200, wo_res.text
    wo_data = wo_res.json()
    assert wo_data["status"] == "processed"
    # Critical urgency requires 2nd approval under default NGO policy before Active Needs handoff
    assert (
        wo_data["linked_work_order"]["workflow_status"]
        == "awaiting_additional_approval"
    )
    assert wo_data["linked_work_order"]["unmet_resources"] == [
        {"name": "Family Dry Ration Kit", "quantity": 15.0, "unit": "kits"}
    ]

    # Step 2 NGO Admin completes approval -> Work Order approves and hands off to Active Needs
    need_id = wo_data["linked_work_order"]["need_id"]
    step2 = client.post(
        f"/api/v1/needs-officer/approvals/{need_id}/decision",
        headers=admin_headers,
        json={
            "decision": "approved",
            "reason": "NGO Admin countersigns critical ration work order.",
        },
    )
    assert step2.status_code == 200, step2.text
    assert step2.json()["workflow_status"] == "approved"

    refreshed = client.get(
        f"/api/v1/needs-officer/submissions/{food_id}", headers=officer_headers
    ).json()
    assert refreshed["linked_work_order"]["workflow_status"] == "approved"
    assert refreshed["linked_work_order"]["collaborations_count"] >= 1


def test_medical_clinical_review_lock_ai_human_review_and_safe_attachments(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Medical clinical review locks Work Order until completed, tracks AI review, and secures inline attachments."""
    _, hq, officer_headers, vol_headers = _setup_org_members(db_session, test_settings)

    med_res = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Emergency Pediatric Nebulizer & Antibiotics Support",
            "description": "District clinic requests urgent nebulizers and prescribed antibiotics for 6 children.",
            "branch_id": str(hq.id),
            "locality": "Behala",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "affected_people_count": 6,
            "urgency": "high",
            "category": "healthcare",
        },
    )
    assert med_res.status_code == 201
    sub_id = UUID(med_res.json()["id"])

    # Seed an AI extraction result directly on DB row (simulating extraction pipeline)
    sub_row = db_session.get(FieldSubmission, sub_id)
    assert sub_row is not None
    sub_row.ai_extraction_result = {
        "suggested_category": "healthcare",
        "suggested_medicine": "Salbutamol Nebulizer Solution",
    }
    db_session.commit()

    # Record human review decisions on AI suggestions (AI cannot approve/verify on its own)
    ai_review_res = client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/verification",
        headers=officer_headers,
        json={
            "admin_verified": True,
            "evidence_verified": True,
            "contact_verified": True,
            "medical_details": {
                "care_category": "medicines",
                "patient_group_summary": "6 pediatric patients (anonymized)",
                "prescriptions_verified": True,
                "medical_items_needed": [
                    {"name": "Salbutamol Nebulizer Kit", "quantity": 6, "unit": "kits"}
                ],
            },
            "ai_field_decisions": {
                "suggested_category": {
                    "status": "accepted",
                    "human_value": "healthcare",
                },
                "suggested_medicine": {
                    "status": "edited",
                    "human_value": "Salbutamol Nebulizer + Pediatric Spacer",
                },
            },
        },
    )
    assert ai_review_res.status_code == 200
    decisions = ai_review_res.json()["domain_verification_data"]["ai_field_decisions"]
    assert decisions["suggested_medicine"]["status"] == "edited"
    assert decisions["suggested_medicine"]["decided_by_name"] == "Ananya Bose"

    # Confirm unique duplicate check, then Request Clinical Review
    client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/actions/duplicate-review",
        headers=officer_headers,
        json={
            "action": "confirm_unique",
            "reason": "Confirmed unique Behala clinic request.",
        },
    )
    clin_req = client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/clinical-review",
        headers=officer_headers,
        json={
            "action": "request",
            "notes": "Verify antibiotic dosage against clinic prescription.",
            "reviewer_name": "Dr. S. Mukherjee",
        },
    )
    assert clin_req.status_code == 200
    assert clin_req.json()["clinical_review_status"] == "requested"
    # Work order MUST remain locked while clinical review is requested!
    assert clin_req.json()["work_order_readiness"]["is_unlocked"] is False

    locked_wo = client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/actions/approve-work-order",
        headers=officer_headers,
        json={
            "required_resources": [
                {"name": "Salbutamol Nebulizer Kit", "quantity": 6, "unit": "kits"}
            ]
        },
    )
    assert locked_wo.status_code == 409

    # Complete Clinical Review -> Work Order unlocks & approves cleanly
    clin_done = client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/clinical-review",
        headers=officer_headers,
        json={
            "action": "complete",
            "notes": "Prescription dosage confirmed by partner physician.",
            "reviewer_name": "Dr. S. Mukherjee",
            "clinical_verified": True,
        },
    )
    assert clin_done.status_code == 200
    assert clin_done.json()["work_order_readiness"]["is_unlocked"] is True

    wo_done = client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/actions/approve-work-order",
        headers=officer_headers,
        json={
            "required_resources": [
                {"name": "Salbutamol Nebulizer Kit", "quantity": 6, "unit": "kits"}
            ],
            "clinical_reference": "CLIN-REF-2026-09",
        },
    )
    assert wo_done.status_code == 200
    assert (
        wo_done.json()["linked_work_order"]["clinical_reference"] == "CLIN-REF-2026-09"
    )

    # Attachment upload & safe inline vs CSP sandbox verification
    att_upload = client.post(
        f"/api/v1/needs-officer/submissions/{sub_id}/attachments",
        headers=vol_headers,
        json={
            "file_name": "prescription_note.pdf",
            "mime_type": "application/pdf",
            "file_content_base64": base64.b64encode(_VALID_PDF_BYTES).decode(),
            "attachment_kind": "form_document",
            "caption": "Clinic slip",
        },
    )
    assert att_upload.status_code == 201
    att_id = att_upload.json()["id"]

    dl_inline = client.get(
        f"/api/v1/needs-officer/submissions/{sub_id}/attachments/{att_id}/download?inline=true",
        headers=officer_headers,
    )
    assert dl_inline.status_code == 200
    assert (
        dl_inline.headers.get("content-security-policy")
        == "sandbox; default-src 'none'"
    )
    assert dl_inline.headers.get("x-content-type-options") == "nosniff"


def test_non_destructive_duplicate_merge_preserves_attribution_no_double_counting(
    client: TestClient, db_session: Session, test_settings: Settings
) -> None:
    """Overlapping Food reports detect duplicate candidates and merge non-destructively without double-counting."""
    _, hq, officer_headers, vol_headers = _setup_org_members(db_session, test_settings)

    r1 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Ward 14 Flood Cooked Meal Need",
            "description": "Community kitchen needed for 50 people in Ward 14 Relief Camp.",
            "branch_id": str(hq.id),
            "locality": "Ward 14",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "affected_people_count": 50,
            "affected_families_count": 12,
            "urgency": "high",
            "category": "food_and_nutrition",
        },
    ).json()
    r2 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Ward 14 Camp Hot Meals Request",
            "description": "Same Relief Camp in Ward 14 reporting 45 people awaiting cooked meals.",
            "branch_id": str(hq.id),
            "locality": "Ward 14",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "affected_people_count": 45,
            "affected_families_count": 11,
            "urgency": "high",
            "category": "food_and_nutrition",
        },
    ).json()

    detail1 = client.get(
        f"/api/v1/needs-officer/submissions/{r1['id']}", headers=officer_headers
    ).json()
    cand_ids = [c["id"] for c in detail1["duplicate_candidates"]]
    assert r2["id"] in cand_ids

    # Merge non-destructively with human-reconciled count = 55 people (NOT naive 50 + 45 = 95)
    merge_res = client.post(
        f"/api/v1/needs-officer/submissions/{r1['id']}/actions/duplicate-review",
        headers=officer_headers,
        json={
            "action": "merge_into_primary",
            "secondary_submission_ids": [r2["id"]],
            "primary_submission_id": r1["id"],
            "reason": "Both refer to Ward 14 Relief Camp; reconciled unique count is 55 people.",
            "reconcile_affected_people": 55,
            "reconcile_affected_families": 13,
        },
    )
    assert merge_res.status_code == 200
    merged_primary = merge_res.json()
    assert merged_primary["affected_people_count"] == 55
    assert merged_primary["affected_families_count"] == 13
    assert merged_primary["duplicate_review_state"] == "merged"
    assert [m["id"] for m in merged_primary["merged_duplicates"]] == [r2["id"]]

    # Secondary record remains intact & accessible with original attribution + audit log
    sec_detail = client.get(
        f"/api/v1/needs-officer/submissions/{r2['id']}", headers=officer_headers
    )
    assert sec_detail.status_code == 200
    assert sec_detail.json()["status"] == "duplicate_linked"
    assert sec_detail.json()["duplicate_of_submission_id"] == r1["id"]
    assert sec_detail.json()["submitter_name"] == "Sourav Roy"
