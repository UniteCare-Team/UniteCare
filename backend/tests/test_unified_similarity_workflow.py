"""End-to-end tests for Unified Volunteer Submission, Continuous Similarity Detection,
Assessment Grouping, Finalization, and 1-to-1 AI Need Draft Workflow.
"""

from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.needs_officer.matching import (
    evaluate_submission_pair,
    extract_rare_keywords,
    normalize_place_text,
)
from app.needs_officer.matching_worker import (
    process_matching_job,
    reconcile_stale_matching_jobs,
)
from app.needs_officer.models import (
    FieldSubmission,
    SimilarityMatchingJob,
    SubmissionSimilarityMatch,
)
from tests.test_need_officer_workflow_refactor import (
    _setup_org_and_officer,
    client,  # noqa: F401
    db_session,  # noqa: F401
    test_settings,  # noqa: F401
)


def test_deterministic_four_layer_matching_without_external_ai() -> None:
    """Matching engine works deterministically with zero external AI, Bengali/English
    normalization, rare keyword weighting, and semantic concept bridging."""
    assert normalize_place_text("Salt Lake Hosp. Rd, কলকাতা") == (
        "salt lake hospital road kolkata"
    )
    kws = extract_rare_keywords(
        "Urgent help needed for people near market: insulin and metformin for diabetic patients"
    )
    assert "insulin" in kws
    assert "metformin" in kws
    assert "urgent" not in kws
    assert "help" not in kws
    assert "people" not in kws

    sub_a = FieldSubmission(
        title="Sugar medicine required for diabetic patients",
        description="Elderly diabetic residents near Park Circus clinic need sugar medicine.",
        locality="Park Circus",
        pin_code="700017",
        landmark="Park Circus Clinic",
        city="Kolkata",
        state_province="West Bengal",
        category="healthcare",
        urgency="high",
        affected_families_count=10,
        affected_people_count=18,
    )
    sub_b = FieldSubmission(
        title="Insulin needed for families near clinic",
        description="Families near Park Circus Clinic require insulin vials urgently.",
        locality="Park Circus",
        pin_code="700017",
        landmark="Park Circus Clinic Rd",
        city="Kolkata",
        state_province="West Bengal",
        category="healthcare",
        urgency="critical",
        affected_families_count=25,
        affected_people_count=40,
    )
    ev = evaluate_submission_pair(sub_a, sub_b)
    assert ev.score >= 0.42
    assert any("PIN code" in exp for exp in ev.explanations)
    assert any("diabetes care" in exp.lower() for exp in ev.explanations)
    assert any("Conflicting family counts" in c for c in ev.conflicts)
    assert any("Different urgency" in c for c in ev.conflicts)


def test_ai_intake_extraction_no_hallucination_and_conflict_flagging(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Backend /intake/extract parses survey notes, flags conflicting counts without
    inventing values, and requires authentication."""
    _, _, _, vol_headers, _ = _setup_org_and_officer(db_session, test_settings)

    # Unauthenticated request rejected
    unauth = client.post(
        "/api/v1/needs-officer/intake/extract",
        json={"raw_text": "Insulin needed in Ward 12"},
    )
    assert unauth.status_code == 401

    resp = client.post(
        "/api/v1/needs-officer/intake/extract",
        headers=vol_headers,
        json={
            "raw_text": (
                "Emergency Insulin & Medicine Shortage\n"
                "Locality: Bhowanipore\n"
                "PIN: 700025\n"
                "Ward: Ward 70\n"
                "Landmark: Near SSKM Hospital Gate 2\n"
                "Notes mention 12 families on page 1 and 20 families on page 2.\n"
                "Contact: Dr. Sen 9830011223"
            )
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    sf = data["suggested_fields"]
    assert sf["pin_code"] == "700025"
    assert sf["locality"] == "Bhowanipore"
    assert sf["category"] == "healthcare"
    assert sf["beneficiary_contact_phone"] == "9830011223"
    # Conflicting family counts MUST NOT be invented or summed -> left blank & flagged!
    assert sf["affected_families_count"] is None
    assert "affected_families_count" in data["uncertain_fields"]
    assert any("Conflicting family counts" in w for w in data["warnings"])
    assert data["intake_provenance"]["requires_human_confirmation"] is True


def test_continuous_background_matching_finalization_protection_and_single_draft(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Full end-to-end pipeline:
    Volunteer submits -> background matching creates suggested cluster ->
    idempotent retry produces no duplicates -> officer reviews, splits/merges,
    finalizes group -> new similar report creates review alert without mutating
    finalized group -> generates exactly one AI Need Draft excluding rejected/duplicates.
    """
    _, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    # 1. Submit two similar reports with new 8-section form fields
    r1 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Diabetic insulin shortage near Park Circus",
            "description": "Elderly diabetic patients need insulin vials and sugar medicine.",
            "branch_id": str(hq.id),
            "locality": "Park Circus",
            "pin_code": "700017",
            "ward_or_gp": "Ward 64",
            "landmark": "Park Circus Clinic",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "healthcare",
            "urgency": "high",
            "affected_families_count": 14,
            "affected_people_count": 22,
            "beneficiary_family_info": "Elderly diabetic patients in low-income lane",
            "beneficiary_contact_name": "Private Contact One",
            "beneficiary_contact_phone": "+919876543210",
            "additional_feedback": "Clinic opens at 9 AM",
            "intake_provenance": {
                "extraction_mode": "manual",
                "volunteer_reviewed": True,
            },
        },
    )
    assert r1.status_code == 201, r1.text
    sub1_id = r1.json()["id"]
    assert r1.json()["pin_code"] == "700017"
    assert r1.json()["landmark"] == "Park Circus Clinic"
    assert r1.json()["original_submission_snapshot"]["title"] == (
        "Diabetic insulin shortage near Park Circus"
    )

    r2 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Insulin and glucose strips needed at Park Circus",
            "description": "18 families near Park Circus Clinic need insulin and sugar medicine.",
            "branch_id": str(hq.id),
            "locality": "Park Circus",
            "pin_code": "700017",
            "ward_or_gp": "Ward 64",
            "landmark": "Park Circus Clinic Road",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "healthcare",
            "urgency": "critical",
            "affected_families_count": 18,
            "affected_people_count": 30,
        },
    )
    assert r2.status_code == 201, r2.text
    sub2_id = r2.json()["id"]

    # Ensure background matching jobs ran and created a suggested cluster automatically
    reconcile_resp = client.post(
        "/api/v1/needs-officer/matching/reconcile", headers=officer_headers
    )
    assert reconcile_resp.status_code == 200

    # Verify matching status endpoint
    status_resp = client.get(
        "/api/v1/needs-officer/matching/status", headers=officer_headers
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["suggested_clusters_count"] >= 1

    # Verify similarity match exists and explanations exclude PII
    detail2 = client.get(
        f"/api/v1/needs-officer/submissions/{sub2_id}", headers=officer_headers
    )
    assert detail2.status_code == 200
    matches = detail2.json()["similarity_matches"]
    assert len(matches) >= 1
    assert matches[0]["similarity_score"] >= 0.42
    all_expl = " ".join(matches[0]["explanations"])
    assert "Private Contact One" not in all_expl
    assert "9876543210" not in all_expl

    # Verify idempotency: re-running reconciliation & job never creates duplicate matches or clusters
    before_match_count = len(
        list(db_session.scalars(select(SubmissionSimilarityMatch)).all())
    )
    jobs = list(db_session.scalars(select(SimilarityMatchingJob)).all())
    for j in jobs:
        process_matching_job(db_session, j.id)
    reconcile_stale_matching_jobs(db_session)
    db_session.commit()
    after_match_count = len(
        list(db_session.scalars(select(SubmissionSimilarityMatch)).all())
    )
    assert after_match_count == before_match_count

    # Fetch suggested cluster created by background engine
    groups_resp = client.get("/api/v1/needs-officer/groups", headers=officer_headers)
    assert groups_resp.status_code == 200
    suggested_groups = [
        g
        for g in groups_resp.json()["items"]
        if g["group_origin"] == "system_suggested"
    ]
    assert len(suggested_groups) == 1
    group_id = suggested_groups[0]["id"]
    assert suggested_groups[0]["submission_count"] == 2
    assert suggested_groups[0]["is_finalized"] is False

    # Authorized correction preserves original snapshot and re-enqueues matching
    corr_resp = client.patch(
        f"/api/v1/needs-officer/submissions/{sub1_id}/correct",
        headers=officer_headers,
        json={
            "landmark": "Park Circus Main Clinic",
            "correction_reason": "Verified exact clinic name on call",
        },
    )
    assert corr_resp.status_code == 200
    assert corr_resp.json()["landmark"] == "Park Circus Main Clinic"
    assert (
        corr_resp.json()["original_submission_snapshot"]["landmark"]
        == "Park Circus Clinic"
    )

    # Finalize the Assessment Group
    fin_resp = client.post(
        f"/api/v1/needs-officer/groups/{group_id}/finalize",
        headers=officer_headers,
        json={"notes": "Confirmed both reports describe the same clinic insulin need."},
    )
    assert fin_resp.status_code == 200, fin_resp.text
    assert fin_resp.json()["is_finalized"] is True
    assert fin_resp.json()["status"] == "finalized"

    # Submit a 3rd similar report AFTER finalization -> must NOT modify finalized group!
    r3 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Additional insulin request Park Circus Clinic",
            "description": "More diabetic patients reported needing insulin at Park Circus Clinic.",
            "branch_id": str(hq.id),
            "locality": "Park Circus",
            "pin_code": "700017",
            "landmark": "Park Circus Clinic",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "healthcare",
            "urgency": "high",
        },
    )
    assert r3.status_code == 201
    client.post("/api/v1/needs-officer/matching/reconcile", headers=officer_headers)

    grp_after = client.get(
        f"/api/v1/needs-officer/groups/{group_id}", headers=officer_headers
    )
    assert grp_after.status_code == 200
    # Membership MUST remain 2 (finalized group was NOT silently modified!)
    assert grp_after.json()["submission_count"] == 2
    # Instead, a finalized-group review alert was created!
    assert len(grp_after.json()["finalized_group_alerts"]) >= 1

    # Generate exactly ONE AI-assisted Need Draft for the finalized group
    draft1 = client.post(
        f"/api/v1/needs-officer/groups/{group_id}/generate-draft",
        headers=officer_headers,
    )
    assert draft1.status_code == 200, draft1.text
    draft1_id = draft1.json()["id"]
    assert draft1.json()["assessment_group_id"] == group_id
    assert len(draft1.json()["source_submissions"]) == 2

    # Calling generate-draft again returns the EXACT same draft idempotently (no duplicate!)
    draft2 = client.post(
        f"/api/v1/needs-officer/groups/{group_id}/generate-draft",
        headers=officer_headers,
    )
    assert draft2.status_code == 200
    assert draft2.json()["id"] == draft1_id

    # Attempting to manually create a second draft for the same group is rejected (409)
    dup_draft = client.post(
        "/api/v1/needs-officer/drafts",
        headers=officer_headers,
        json={
            "title": "Duplicate draft attempt",
            "assessment_group_id": group_id,
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "healthcare",
            "urgency": "high",
        },
    )
    assert dup_draft.status_code == 409


def test_group_split_merge_and_move_operations(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Officer can create, split, move submissions between, and merge non-finalized groups."""
    _, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    sub_ids: list[str] = []
    for idx in range(3):
        r = client.post(
            "/api/v1/needs-officer/submissions",
            headers=vol_headers,
            json={
                "title": f"Dry ration request Ward {idx + 1}",
                "description": f"Families in Ward {idx + 1} need rice and dal packets.",
                "branch_id": str(hq.id),
                "locality": f"Ward {idx + 1}",
                "city": "Howrah",
                "state_province": "West Bengal",
                "category": "food_and_nutrition",
                "urgency": "medium",
            },
        )
        assert r.status_code == 201
        sub_ids.append(r.json()["id"])

    # Create a group with all 3
    g_resp = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer_headers,
        json={
            "title": "Howrah Ration Cluster",
            "locality": "Howrah",
            "branch_id": str(hq.id),
            "submission_ids": sub_ids,
        },
    )
    assert g_resp.status_code == 201
    g1_id = g_resp.json()["id"]

    # Split sub_ids[2] into a new group
    split_resp = client.post(
        f"/api/v1/needs-officer/groups/{g1_id}/split",
        headers=officer_headers,
        json={
            "submission_ids": [sub_ids[2]],
            "new_group_title": "Ward 3 Separate Need",
        },
    )
    assert split_resp.status_code == 201
    g2_id = split_resp.json()["id"]
    assert split_resp.json()["submission_count"] == 1

    # Move sub_ids[1] from g1 to g2
    move_resp = client.post(
        f"/api/v1/needs-officer/groups/{g1_id}/move-submission",
        headers=officer_headers,
        json={
            "submission_id": sub_ids[1],
            "target_group_id": g2_id,
        },
    )
    assert move_resp.status_code == 200
    assert move_resp.json()["submission_count"] == 2

    # Merge g2 back into g1
    merge_resp = client.post(
        "/api/v1/needs-officer/groups/merge",
        headers=officer_headers,
        json={
            "target_group_id": g1_id,
            "source_group_ids": [g2_id],
            "notes": "Confirmed same distribution drive.",
        },
    )
    assert merge_resp.status_code == 200
    assert merge_resp.json()["submission_count"] == 3
    assert UUID(merge_resp.json()["id"]) == UUID(g1_id)


def test_embedding_provider_config_pii_scrubbing_and_failure_resilience(
    monkeypatch,
) -> None:
    """Embedding config uses gemini-embedding-001 (never retired text-embedding-004),
    scrubs PII, disables semantic matching by default, and handles 429/timeouts cleanly."""
    import urllib.error
    import urllib.request

    from app.needs_officer.matching import (
        fetch_optional_embedding,
        scrub_pii_for_embedding,
    )

    defaults = Settings()
    assert defaults.semantic_matching_enabled is False
    assert defaults.ai_provider == "local"
    assert defaults.ai_embedding_model == "gemini-embedding-001"
    assert defaults.ai_model is None

    # PII scrubbing strips phone numbers, emails, and 12-digit national IDs
    scrubbed = scrub_pii_for_embedding(
        "Insulin needed for 9876543210 email test@example.org ID 1234-5678-9012 near clinic"
    )
    assert "9876543210" not in scrubbed
    assert "test@example.org" not in scrubbed
    assert "1234-5678-9012" not in scrubbed
    assert "Insulin" in scrubbed and "clinic" in scrubbed

    # Deprecated model is rejected cleanly without raising
    deprecated_cfg = Settings(
        semantic_matching_enabled=True,
        ai_provider="gemini",
        gemini_api_key="dummy-key-not-used",
        ai_embedding_model="text-embedding-004",
    )
    assert (
        fetch_optional_embedding("insulin near clinic", settings=deprecated_cfg) is None
    )

    # HTTP 429 rate-limit / quota exhaustion degrades gracefully to None
    def _raise_429(*_args, **_kwargs):
        raise urllib.error.HTTPError(
            url="https://example.test",
            code=429,
            msg="Too Many Requests",
            hdrs=None,  # type: ignore[arg-type]
            fp=None,
        )

    monkeypatch.setattr(urllib.request, "urlopen", _raise_429)
    enabled_cfg = Settings(
        semantic_matching_enabled=True,
        ai_provider="gemini",
        gemini_api_key="dummy-key-not-used",
        ai_embedding_model="gemini-embedding-001",
    )
    assert fetch_optional_embedding("insulin near clinic", settings=enabled_cfg) is None

    # Timeout degrades gracefully to None
    def _raise_timeout(*_args, **_kwargs):
        raise TimeoutError("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", _raise_timeout)
    assert fetch_optional_embedding("insulin near clinic", settings=enabled_cfg) is None


def test_rejected_report_not_readded_and_failed_stale_job_reconciliation(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Officer rejection from a suggested cluster prevents background re-addition,
    finalized groups block mutations (409), and failed/stale jobs are recovered by reconciliation."""
    from datetime import UTC, datetime, timedelta

    _, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    r_s1 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Tarpaulin sheets needed Ward 8",
            "description": "Flooded roofs in Ward 8 require tarpaulin sheets.",
            "branch_id": str(hq.id),
            "locality": "Ward 8",
            "pin_code": "700032",
            "landmark": "Ward 8 Primary School",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "disaster_relief",
            "urgency": "high",
        },
    )
    assert r_s1.status_code == 201
    s2 = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Emergency tarp shelter Ward 8 School",
            "description": "Families near Ward 8 Primary School need tarpaulin shelter.",
            "branch_id": str(hq.id),
            "locality": "Ward 8",
            "pin_code": "700032",
            "landmark": "Ward 8 Primary School",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "disaster_relief",
            "urgency": "high",
        },
    ).json()

    client.post("/api/v1/needs-officer/matching/reconcile", headers=officer_headers)
    groups = client.get("/api/v1/needs-officer/groups", headers=officer_headers).json()[
        "items"
    ]
    assert len(groups) == 1
    grp_id = groups[0]["id"]
    assert groups[0]["submission_count"] == 2

    # Officer removes s2 from suggested cluster -> marks match rejected & transitions origin
    rm = client.delete(
        f"/api/v1/needs-officer/groups/{grp_id}/submissions/{s2['id']}",
        headers=officer_headers,
    )
    assert rm.status_code == 200
    assert rm.json()["submission_count"] == 1
    assert rm.json()["group_origin"] == "officer_reviewed"

    # Simulate a failed + stale running job and verify reconciliation recovers it
    # WITHOUT re-adding the officer-rejected submission s2 back into grp_id!
    job_s2 = db_session.scalar(
        select(SimilarityMatchingJob).where(
            SimilarityMatchingJob.submission_id == UUID(s2["id"])
        )
    )
    assert job_s2 is not None
    job_s2.status = "running"
    job_s2.started_at = datetime.now(UTC) - timedelta(hours=1)
    job_s2.attempts = 1
    db_session.commit()

    rec = client.post(
        "/api/v1/needs-officer/matching/reconcile", headers=officer_headers
    )
    assert rec.status_code == 200
    assert rec.json()["stale_reset"] >= 1
    assert rec.json()["succeeded"] >= 1

    grp_check = client.get(
        f"/api/v1/needs-officer/groups/{grp_id}", headers=officer_headers
    )
    assert grp_check.status_code == 200
    assert grp_check.json()["submission_count"] == 1

    # Finalize group and confirm membership mutations are now rejected with 409
    fin = client.post(
        f"/api/v1/needs-officer/groups/{grp_id}/finalize",
        headers=officer_headers,
        json={"notes": "Confirmed single report."},
    )
    assert fin.status_code == 200
    blocked_add = client.post(
        f"/api/v1/needs-officer/groups/{grp_id}/submissions",
        headers=officer_headers,
        json={"submission_id": s2["id"], "relation_type": "supporting"},
    )
    assert blocked_add.status_code == 409


def test_one_to_one_draft_excludes_duplicates_no_invented_quantities_and_active_needs_handoff(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Finalized group generates 1 Need Draft using ONLY confirmed non-excluded members,
    does not invent missing quantities, and hands off cleanly to NGO Active Needs."""
    _, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    # Note: NO family/people counts reported -> AI must NOT invent quantities!
    s_primary = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Dry food packets needed near Kalighat",
            "description": "Elderly residents near Kalighat need rice and dal packets.",
            "branch_id": str(hq.id),
            "locality": "Kalighat",
            "pin_code": "700026",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "food_and_nutrition",
            "urgency": "high",
        },
    ).json()
    s_dup = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Duplicate report Kalighat food",
            "description": "Duplicate of Kalighat dry food report.",
            "branch_id": str(hq.id),
            "locality": "Kalighat",
            "pin_code": "700026",
            "city": "Kolkata",
            "state_province": "West Bengal",
            "category": "food_and_nutrition",
            "urgency": "high",
        },
    ).json()

    grp = client.post(
        "/api/v1/needs-officer/groups",
        headers=officer_headers,
        json={
            "title": "Kalighat Food Assessment",
            "locality": "Kalighat",
            "branch_id": str(hq.id),
            "submission_ids": [s_primary["id"], s_dup["id"]],
        },
    ).json()
    # Mark s_dup as duplicate inside group
    client.patch(
        f"/api/v1/needs-officer/groups/{grp['id']}/submissions/{s_dup['id']}",
        headers=officer_headers,
        json={"relation_type": "duplicate"},
    )
    client.post(
        f"/api/v1/needs-officer/groups/{grp['id']}/finalize",
        headers=officer_headers,
        json={"notes": "Confirmed Kalighat primary report only."},
    )

    draft = client.post(
        f"/api/v1/needs-officer/groups/{grp['id']}/generate-draft",
        headers=officer_headers,
    )
    assert draft.status_code == 200, draft.text
    draft_data = draft.json()
    # Strictly only the 1 confirmed non-duplicate source submission is included!
    assert len(draft_data["source_submissions"]) == 1
    assert draft_data["source_submissions"][0]["id"] == s_primary["id"]
    # AI did NOT invent fallback quantities when none were reported!
    assert draft_data["required_resources"] == []

    # Officer reviews, fills verified quantities & contact, submits, and approves -> NGO Active Needs
    upd = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_data['id']}",
        headers=officer_headers,
        json={
            "address_line": "Kalighat Community Hall, Kolkata",
            "required_resources": [
                {"name": "Dry Ration Kit", "quantity": 12, "unit": "kits"}
            ],
            "contact_name": "Ananya Bose",
            "contact_phone": "+919830000101",
        },
    )
    assert upd.status_code == 200, upd.text
    sub_res = client.post(
        f"/api/v1/needs-officer/drafts/{draft_data['id']}/submit",
        headers=officer_headers,
    )
    assert sub_res.status_code == 200, sub_res.text
    app_res = client.post(
        f"/api/v1/needs-officer/approvals/{draft_data['id']}/decision",
        headers=officer_headers,
        json={"decision": "approved", "reason": "Verified on site."},
    )
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["workflow_status"] == "approved"

    approved_list = client.get(
        "/api/v1/needs-officer/approved", headers=officer_headers
    )
    assert approved_list.status_code == 200
    assert any(item["id"] == draft_data["id"] for item in approved_list.json()["items"])
