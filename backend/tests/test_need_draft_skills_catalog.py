"""Backend tests for the Need Draft Final Form UX Enhancement.

Covers:
1. Configuration-driven `skill_catalog` returned by
   `GET /api/v1/needs-officer/reference/categories-skills` with the 3 primary
   categories (Medical & Healthcare, Food & Nutrition, Field & Operations) and
   extensible additional domains, including guidance descriptions.
2. Multi-category skill selection across Medical & Healthcare, Food & Nutrition,
   and Field & Operations persisted in `required_skills` without duplication.
3. Per-skill required skilled people validation: rejects negative/non-integer/unknown
   skills and blocks final submission when any selected skill lacks a count >= 1.
4. Compatibility with existing backend urgency enums (`low`, `medium`, `high`, `critical`)
   and complete flow from Need Draft -> Submit -> Approval -> NGO Active Needs.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from tests.test_needs_officer_workspace_upgrade import (
    _setup_org_and_officer,
    client,  # noqa: F401
    db_session,  # noqa: F401
    test_settings,  # noqa: F401
)


def test_categories_skills_catalog_returns_primary_and_extensible_catalog(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
):
    _, _, officer_headers, _, _ = _setup_org_and_officer(db_session, test_settings)
    res = client.get(
        "/api/v1/needs-officer/reference/categories-skills",
        headers=officer_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()

    assert "categories" in body
    assert "skill_catalog" in body
    catalog = body["skill_catalog"]

    primary = [item for item in catalog if item["is_primary"]]
    assert [item["code"] for item in primary] == [
        "healthcare",
        "food_and_nutrition",
        "field_and_operations",
    ]

    medical = primary[0]
    assert medical["label"] == "Medical & Healthcare"
    assert [s["label"] for s in medical["skills"]] == [
        "First Aid & Emergency Response",
        "Basic Health Screening",
        "Clinical & Nursing Care",
        "Pharmacy & Medicine Handling",
        "Mental Health Support",
        "Health & Hygiene Awareness",
    ]
    assert all(bool(s["description"]) for s in medical["skills"])

    food = primary[1]
    assert food["label"] == "Food & Nutrition"
    assert [s["label"] for s in food["skills"]] == [
        "Cooking & Meal Prep",
        "Food Safety & Quality Check",
        "Nutrition & Diet Counseling",
        "Ration & Inventory Management",
        "Food Rescue & Distribution",
    ]
    assert all(bool(s["description"]) for s in food["skills"])

    field_ops = primary[2]
    assert field_ops["label"] == "Field & Operations"
    assert field_ops["is_cross_cutting"] is True
    assert field_ops["need_category"] is None
    assert [s["label"] for s in field_ops["skills"]] == [
        "Field Surveying & Data Entry",
        "Logistics & Driving",
        "Crowd & Camp Management",
        "Translation & Local Outreach",
    ]
    assert all(bool(s["description"]) for s in field_ops["skills"])

    # Additional extensible domains remain available
    additional_codes = {item["code"] for item in catalog if not item["is_primary"]}
    assert "disaster_relief" in additional_codes
    assert "education" in additional_codes
    assert "environment" in additional_codes


def test_multi_category_skills_persist_validate_and_flow_to_active_need(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
):
    _, hq, headers, _, _ = _setup_org_and_officer(db_session, test_settings)

    # 1. Create a draft with skills across Medical, Food, and Field & Operations
    #    including one skill with count=0 (work-in-progress draft)
    create_payload = {
        "title": "Flood Relief Health & Community Kitchen Camp",
        "branch_id": str(hq.id),
        "description": (
            "Coordinated medical screening, hot meal preparation, and last-mile transport "
            "for flood-affected families across Ward 7."
        ),
        "address_line": "Ward 7 Primary School Compound",
        "locality": "Park Circus",
        "city": "Kolkata",
        "district": "Kolkata",
        "state_province": "West Bengal",
        "country_code": "IN",
        "urgency": "high",
        "category": "healthcare",
        "required_skills": [
            {
                "category_code": "healthcare",
                "skill_code": "first_aid_emergency_response",
                "min_people": 3,
            },
            {
                "category_code": "food_and_nutrition",
                "skill_code": "cooking_and_meal_prep",
                "min_people": 4,
            },
            {
                "category_code": "field_and_operations",
                "skill_code": "logistics_and_driving",
                "min_people": 0,  # Incomplete count allowed while saving draft
            },
        ],
        "manpower_required": False,
        "contact_name": "Priya Sen",
        "contact_phone": "+919830001122",
    }

    create_res = client.post(
        "/api/v1/needs-officer/drafts", json=create_payload, headers=headers
    )
    assert create_res.status_code == 201, create_res.text
    draft = create_res.json()
    draft_id = draft["id"]
    assert draft["urgency"] == "high"
    assert len(draft["required_skills"]) == 3
    assert [s["category_code"] for s in draft["required_skills"]] == [
        "healthcare",
        "food_and_nutrition",
        "field_and_operations",
    ]
    assert [s["category_label"] for s in draft["required_skills"]] == [
        "Medical & Healthcare",
        "Food & Nutrition",
        "Field & Operations",
    ]

    # 2. Submitting while a skill has min_people == 0 MUST be blocked
    bad_submit = client.post(
        f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=headers
    )
    assert bad_submit.status_code == 400
    assert "at least 1" in bad_submit.json()["detail"].lower()

    # 3. Negative skill count is rejected with 422
    neg_res = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_id}",
        json={
            "required_skills": [
                {
                    "category_code": "healthcare",
                    "skill_code": "first_aid_emergency_response",
                    "min_people": -2,
                }
            ]
        },
        headers=headers,
    )
    assert neg_res.status_code == 422

    # 4. Unknown skill code is rejected with 400
    unknown_res = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_id}",
        json={
            "required_skills": [
                {
                    "category_code": "healthcare",
                    "skill_code": "nonexistent_skill_xyz",
                    "min_people": 2,
                }
            ]
        },
        headers=headers,
    )
    assert unknown_res.status_code == 400

    # 5. Changing primary category preserves explicitly scoped multi-category skills
    patch_res = client.patch(
        f"/api/v1/needs-officer/drafts/{draft_id}",
        json={
            "category": "food_and_nutrition",
            "urgency": "critical",
            "required_skills": [
                {
                    "category_code": "healthcare",
                    "skill_code": "first_aid_emergency_response",
                    "min_people": 3,
                },
                {
                    "category_code": "food_and_nutrition",
                    "skill_code": "cooking_and_meal_prep",
                    "min_people": 4,
                },
                {
                    "category_code": "field_and_operations",
                    "skill_code": "logistics_and_driving",
                    "min_people": 2,
                },
            ],
        },
        headers=headers,
    )
    assert patch_res.status_code == 200, patch_res.text
    updated = patch_res.json()
    assert updated["category"] == "food_and_nutrition"
    assert updated["urgency"] == "critical"
    assert updated["is_sensitive_or_high_impact"] is False
    assert updated["required_approvals_count"] == 1
    assert len(updated["required_skills"]) == 3
    assert sum(s["min_people"] for s in updated["required_skills"]) == 9

    # 6. Restore via GET and verify exact persistence
    get_res = client.get(f"/api/v1/needs-officer/drafts/{draft_id}", headers=headers)
    assert get_res.status_code == 200
    restored = get_res.json()
    assert len(restored["required_skills"]) == 3
    assert {s["skill_code"]: s["min_people"] for s in restored["required_skills"]} == {
        "first_aid_emergency_response": 3,
        "cooking_and_meal_prep": 4,
        "logistics_and_driving": 2,
    }

    # 7. Submit for approval now succeeds cleanly
    submit_res = client.post(
        f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=headers
    )
    assert submit_res.status_code == 200, submit_res.text
    assert submit_res.json()["workflow_status"] == "pending_approval"
    assert submit_res.json()["required_approvals_count"] == 1

    # 8. Non-sensitive critical-urgency need requires single officer approval -> Active Need
    approve_res = client.post(
        f"/api/v1/needs-officer/approvals/{draft_id}/decision",
        json={"decision": "approved", "reason": "Verified staffing and field evidence"},
        headers=headers,
    )
    assert approve_res.status_code == 200, approve_res.text
    approved_detail = approve_res.json()
    assert approved_detail["workflow_status"] == "approved"
    assert approved_detail["urgency"] == "critical"
    assert approved_detail["is_sensitive_or_high_impact"] is False
    assert approved_detail["required_approvals_count"] == 1
    assert len(approved_detail["required_skills"]) == 3
    assert [s["category_code"] for s in approved_detail["required_skills"]] == [
        "healthcare",
        "food_and_nutrition",
        "field_and_operations",
    ]
    assert {
        s["skill_code"]: s["min_people"] for s in approved_detail["required_skills"]
    } == {
        "first_aid_emergency_response": 3,
        "cooking_and_meal_prep": 4,
        "logistics_and_driving": 2,
    }
    assert sum(s["min_people"] for s in approved_detail["required_skills"]) == 9

    approved_list = client.get("/api/v1/needs-officer/approved", headers=headers)
    assert approved_list.status_code == 200
    assert any(item["id"] == draft_id for item in approved_list.json()["items"])
