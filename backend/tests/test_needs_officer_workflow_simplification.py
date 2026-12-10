"""Comprehensive backend & cross-workflow regression tests for Needs Officer simplification.

Covers all 5 changes and the full 17-step cross-workflow integrity scenario:
1. Assessment Group Deletion (authorized delete, unauthorized 403, detaches associations,
   preserves underlying FieldSubmissions/attachments/drafts, blocks deletion when
   approved/pending Needs exist, audit log recorded).
2. Sensitivity-Based Approval Logic (only current sensitivity determines 1 vs 2 distinct
   officers across all urgency levels including critical; dynamic recalculation before
   approval completion; prevents same officer approving twice).
3. Return for Correction (optional reason without blocking friction, preserves same Need ID,
   hydrates existing data/PIN code, unauthorized access rejected).
4. Active Field Submissions Queue (incoming queue excludes progressed records; opening does
   not remove; failed progression does not remove; progressed/history view preserves records).
5. Full 17-step cross-workflow integrity scenario end-to-end.
"""

from __future__ import annotations

import base64
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount
from app.main import create_app
from app.needs.enums import NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs_officer.models import (
    AssessmentGroup,
    AssessmentGroupSubmission,
    FieldSubmission,
    NeedsOfficerAuditLog,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink


def _make_sqlite_session() -> tuple[Any, Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return engine, factory()


def _make_settings(tmp_path: Any = None) -> Settings:
    kwargs: dict[str, Any] = {
        "environment": "development",
        "ai_enabled": False,
        "ai_enabled_providers": [],
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
        "ai_allow_mock_provider": False,
    }
    if tmp_path is not None:
        kwargs["storage_local_root"] = str(tmp_path / "uploads")
    return Settings(**kwargs)


def _issue_token(db: Session, user: UserAccount, cfg: Settings) -> str:
    identity = IdentityService(db)
    ident = user.identifiers[0]
    principal = identity.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    sink = MobileMemoryTokenSink()
    SessionService(session=db, settings=cfg).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    db.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return token


def _seed_workspace(db: Session, cfg: Settings) -> dict[str, Any]:
    org_a = Organization(
        name="Sundarban Relief",
        display_name="Sundarban Relief",
        slug=f"sundarban-{uuid4().hex[:6]}",
        registration_number=f"REG-A-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    org_b = Organization(
        name="Partner Relief B",
        display_name="Partner Relief B",
        slug=f"partner-b-{uuid4().hex[:6]}",
        registration_number=f"REG-B-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    db.add_all([org_a, org_b])
    db.flush()

    branch_a = OrganizationBranch(
        organization_id=org_a.id,
        name="Gosaba Branch",
        branch_code=f"GOS-{uuid4().hex[:4]}",
        is_headquarters=True,
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        postal_code="743370",
        operational_status="active",
    )
    branch_b = OrganizationBranch(
        organization_id=org_b.id,
        name="Partner HQ",
        branch_code=f"PRB-{uuid4().hex[:4]}",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        postal_code="700001",
        operational_status="active",
    )
    db.add_all([branch_a, branch_b])
    db.flush()

    identity = IdentityService(db)
    officer1, _ = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"officer1-{uuid4().hex[:8]}@unitecare.org",
        full_name="Officer One",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=officer1.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
    )

    officer2, _ = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"officer2-{uuid4().hex[:8]}@unitecare.org",
        full_name="Officer Two",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=officer2.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_a.id,
    )

    other_officer, _ = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"other-{uuid4().hex[:8]}@unitecare.org",
        full_name="Other Org Officer",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=other_officer.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org_b.id,
    )

    db.commit()
    app = create_app(settings=cfg)

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    client = TestClient(app)

    return {
        "db": db,
        "client": client,
        "org_a": org_a,
        "branch_a": branch_a,
        "officer1_hdrs": {"Authorization": f"Bearer {_issue_token(db, officer1, cfg)}"},
        "officer2_hdrs": {"Authorization": f"Bearer {_issue_token(db, officer2, cfg)}"},
        "other_hdrs": {
            "Authorization": f"Bearer {_issue_token(db, other_officer, cfg)}"
        },
    }


def _create_submission(
    client: TestClient,
    headers: dict[str, str],
    branch_id: UUID,
    *,
    title: str = "Gosaba Clean Drinking Water Shortage",
    description: str = "40 households urgently require clean drinking water and ORS packets.",
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/needs-officer/submissions",
        headers=headers,
        json={
            "title": title,
            "description": description,
            "branch_id": str(branch_id),
            "category": "food_and_nutrition",
            "urgency": "high",
            "locality": "Gosaba Ward 4",
            "pin_code": "743370",
            "city": "South 24 Parganas",
            "state_province": "West Bengal",
            "country_code": "IN",
            "affected_families_count": 40,
            "affected_people_count": 160,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_draft(
    client: TestClient,
    headers: dict[str, str],
    branch_id: UUID,
    *,
    urgency: str = "low",
    is_sensitive: bool = False,
    title: str = "Gosaba Ward 4 Clean Water Supply",
    source_submission_ids: list[str] | None = None,
    assessment_group_id: str | None = None,
) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/needs-officer/drafts",
        headers=headers,
        json={
            "title": title,
            "description": "Verified operational need for 40 households in Gosaba Ward 4.",
            "branch_id": str(branch_id),
            "assessment_group_id": assessment_group_id,
            "source_submission_ids": source_submission_ids or [],
            "address_line": "Near Gosaba Ferry Ghat",
            "locality": "Gosaba Ward 4",
            "city": "South 24 Parganas",
            "state_province": "West Bengal",
            "pin_code": "743370",
            "country_code": "IN",
            "urgency": urgency,
            "category": "food_and_nutrition",
            "contact_name": "Officer One",
            "contact_phone": "+919800001122",
            "is_sensitive_or_high_impact": is_sensitive,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# =============================================================================
# CHANGE 1 — Assessment Group Deletion
# =============================================================================


class TestChange1AssessmentGroupDeletion:
    def test_authorized_delete_detaches_members_preserves_records_and_audits(
        self,
    ) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings())
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        other = env["other_hdrs"]
        branch = env["branch_a"]

        sub = _create_submission(client, o1, branch.id)
        grp_resp = client.post(
            "/api/v1/needs-officer/groups",
            headers=o1,
            json={
                "title": "Invalid Exploratory Group",
                "locality": "Gosaba",
                "branch_id": str(branch.id),
                "submission_ids": [sub["id"]],
            },
        )
        assert grp_resp.status_code == 201
        grp_id = grp_resp.json()["id"]

        # Unauthorized cross-NGO officer cannot delete the group
        unauth = client.delete(f"/api/v1/needs-officer/groups/{grp_id}", headers=other)
        assert unauth.status_code == 403

        # Authorized officer deletes the group with optional reason
        del_resp = client.delete(
            f"/api/v1/needs-officer/groups/{grp_id}?reason=Reports+unrelated",
            headers=o1,
        )
        assert del_resp.status_code == 200, del_resp.text
        del_data = del_resp.json()
        assert del_data["deleted_group_id"] == grp_id
        assert sub["id"] in del_data["detached_submission_ids"]

        # Deleted group is gone from list and detail
        assert (
            client.get(f"/api/v1/needs-officer/groups/{grp_id}", headers=o1).status_code
            == 404
        )
        list_groups = client.get("/api/v1/needs-officer/groups", headers=o1).json()
        assert all(g["id"] != grp_id for g in list_groups["items"])

        # Associations are removed in DB, but underlying FieldSubmission remains intact!
        assert (
            db.scalar(
                select(AssessmentGroupSubmission).where(
                    AssessmentGroupSubmission.group_id == UUID(grp_id)
                )
            )
            is None
        )
        sub_row = db.scalar(
            select(FieldSubmission).where(FieldSubmission.id == UUID(sub["id"]))
        )
        assert sub_row is not None
        assert sub_row.description == sub["description"]

        # Audit history recorded deletion
        audit = db.scalar(
            select(NeedsOfficerAuditLog).where(
                NeedsOfficerAuditLog.entity_id == UUID(grp_id),
                NeedsOfficerAuditLog.action == "group.deleted",
            )
        )
        assert audit is not None
        assert audit.reason == "Reports unrelated"

        # Underlying submission can be assigned to a new valid group
        new_grp = client.post(
            "/api/v1/needs-officer/groups",
            headers=o1,
            json={
                "title": "Valid Gosaba Water Group",
                "branch_id": str(branch.id),
                "submission_ids": [sub["id"]],
            },
        )
        assert new_grp.status_code == 201

    def test_blocks_deletion_when_group_produced_pending_or_approved_need(self) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings())
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        branch = env["branch_a"]

        sub = _create_submission(client, o1, branch.id)
        grp_id = client.post(
            "/api/v1/needs-officer/groups",
            headers=o1,
            json={
                "title": "Operational Group",
                "branch_id": str(branch.id),
                "submission_ids": [sub["id"]],
            },
        ).json()["id"]
        draft = _create_draft(
            client,
            o1,
            branch.id,
            source_submission_ids=[sub["id"]],
            assessment_group_id=grp_id,
        )
        assert (
            client.post(
                f"/api/v1/needs-officer/drafts/{draft['id']}/submit", headers=o1
            ).status_code
            == 200
        )

        # Deletion must be blocked with 409 Conflict to preserve traceability
        blocked = client.delete(f"/api/v1/needs-officer/groups/{grp_id}", headers=o1)
        assert blocked.status_code == 409
        assert "operational traceability" in blocked.json()["detail"].lower()
        assert (
            db.scalar(select(AssessmentGroup).where(AssessmentGroup.id == UUID(grp_id)))
            is not None
        )


# =============================================================================
# CHANGE 2 — Sensitivity-Based Approval Logic
# =============================================================================


class TestChange2SensitivityApprovalPolicy:
    @pytest.mark.parametrize(
        ("urgency", "is_sensitive", "expected_approvals", "expected_snippet"),
        [
            ("low", False, 1, "Standard verification — one officer approval required."),
            (
                "critical",
                False,
                1,
                "Standard verification — one officer approval required.",
            ),
            (
                "low",
                True,
                2,
                "Sensitive need — two independent officer approvals required.",
            ),
            (
                "critical",
                True,
                2,
                "Sensitive need — two independent officer approvals required.",
            ),
        ],
    )
    def test_approval_matrix_depends_strictly_on_sensitivity_not_urgency(
        self,
        urgency: str,
        is_sensitive: bool,
        expected_approvals: int,
        expected_snippet: str,
    ) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings())
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        o2 = env["officer2_hdrs"]
        branch = env["branch_a"]

        draft = _create_draft(
            client, o1, branch.id, urgency=urgency, is_sensitive=is_sensitive
        )
        assert draft["required_approvals_count"] == expected_approvals
        assert draft["policy_label"] == expected_snippet

        submitted = client.post(
            f"/api/v1/needs-officer/drafts/{draft['id']}/submit", headers=o1
        )
        assert submitted.status_code == 200
        assert submitted.json()["required_approvals_count"] == expected_approvals

        step1 = client.post(
            f"/api/v1/needs-officer/approvals/{draft['id']}/decision",
            headers=o1,
            json={"decision": "approved"},
        )
        assert step1.status_code == 200
        if expected_approvals == 1:
            assert step1.json()["workflow_status"] == NeedWorkflowStatus.APPROVED.value
        else:
            assert (
                step1.json()["workflow_status"]
                == NeedWorkflowStatus.AWAITING_ADDITIONAL_APPROVAL.value
            )
            # Same officer cannot satisfy both approvals!
            self_step2 = client.post(
                f"/api/v1/needs-officer/approvals/{draft['id']}/decision",
                headers=o1,
                json={"decision": "approved"},
            )
            assert self_step2.status_code == 403

            # Distinct second officer completes verification
            step2 = client.post(
                f"/api/v1/needs-officer/approvals/{draft['id']}/decision",
                headers=o2,
                json={"decision": "approved"},
            )
            assert step2.status_code == 200
            assert step2.json()["workflow_status"] == NeedWorkflowStatus.APPROVED.value

    def test_sensitivity_recalculation_both_directions_before_approval(self) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings())
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        o2 = env["officer2_hdrs"]
        branch = env["branch_a"]

        # 1. Start sensitive + critical -> requires 2 -> remove sensitivity -> requires 1 (even with critical!)
        draft_a = _create_draft(
            client, o1, branch.id, urgency="critical", is_sensitive=True
        )
        assert draft_a["required_approvals_count"] == 2
        client.post(f"/api/v1/needs-officer/drafts/{draft_a['id']}/submit", headers=o1)
        client.post(
            f"/api/v1/needs-officer/approvals/{draft_a['id']}/decision",
            headers=o1,
            json={"decision": "approved"},
        )
        # Toggle sensitivity off while awaiting 2nd approver
        toggled_off = client.patch(
            f"/api/v1/needs-officer/approvals/{draft_a['id']}/sensitivity",
            headers=o1,
            json={"is_sensitive_or_high_impact": False},
        )
        assert toggled_off.status_code == 200, toggled_off.text
        assert toggled_off.json()["required_approvals_count"] == 1
        assert (
            toggled_off.json()["policy_label"]
            == "Standard verification — one officer approval required."
        )
        assert toggled_off.json()["workflow_status"] == "pending_approval"
        # One authorized officer completes approval cleanly, historical approval record preserved
        approved_a = client.post(
            f"/api/v1/needs-officer/approvals/{draft_a['id']}/decision",
            headers=o2,
            json={"decision": "approved"},
        )
        assert approved_a.status_code == 200
        assert approved_a.json()["workflow_status"] == "approved"
        assert len(approved_a.json()["approval_history"]) >= 2

        # 2. Start non-sensitive + low -> requires 1 -> change to sensitive -> requires 2 distinct officers
        draft_b = _create_draft(
            client, o1, branch.id, urgency="low", is_sensitive=False
        )
        assert draft_b["required_approvals_count"] == 1
        upd_b = client.patch(
            f"/api/v1/needs-officer/drafts/{draft_b['id']}",
            headers=o1,
            json={"is_sensitive_or_high_impact": True},
        )
        assert upd_b.status_code == 200
        assert upd_b.json()["required_approvals_count"] == 2
        client.post(f"/api/v1/needs-officer/drafts/{draft_b['id']}/submit", headers=o1)
        s1 = client.post(
            f"/api/v1/needs-officer/approvals/{draft_b['id']}/decision",
            headers=o1,
            json={"decision": "approved"},
        )
        assert s1.status_code == 200
        assert s1.json()["workflow_status"] == "awaiting_additional_approval"
        assert (
            client.post(
                f"/api/v1/needs-officer/approvals/{draft_b['id']}/decision",
                headers=o1,
                json={"decision": "approved"},
            ).status_code
            == 403
        )
        s2 = client.post(
            f"/api/v1/needs-officer/approvals/{draft_b['id']}/decision",
            headers=o2,
            json={"decision": "approved"},
        )
        assert s2.status_code == 200
        assert s2.json()["workflow_status"] == "approved"
        assert len(s2.json()["approval_history"]) == 2

        # 3. Also verify toggling non-sensitive -> sensitive directly on approval queue before final approval
        draft_c = _create_draft(
            client, o1, branch.id, urgency="low", is_sensitive=False
        )
        assert (
            client.post(
                f"/api/v1/needs-officer/drafts/{draft_c['id']}/submit", headers=o1
            ).json()["required_approvals_count"]
            == 1
        )
        toggled_on = client.patch(
            f"/api/v1/needs-officer/approvals/{draft_c['id']}/sensitivity",
            headers=o1,
            json={"is_sensitive_or_high_impact": True},
        )
        assert toggled_on.status_code == 200, toggled_on.text
        assert toggled_on.json()["required_approvals_count"] == 2
        assert (
            toggled_on.json()["policy_label"]
            == "Sensitive need — two independent officer approvals required."
        )
        c_step1 = client.post(
            f"/api/v1/needs-officer/approvals/{draft_c['id']}/decision",
            headers=o1,
            json={"decision": "approved"},
        )
        assert c_step1.status_code == 200
        assert c_step1.json()["workflow_status"] == "awaiting_additional_approval"
        c_step2 = client.post(
            f"/api/v1/needs-officer/approvals/{draft_c['id']}/decision",
            headers=o2,
            json={"decision": "approved"},
        )
        assert c_step2.status_code == 200
        assert c_step2.json()["workflow_status"] == "approved"
        assert len(c_step2.json()["approval_history"]) == 2


# =============================================================================
# CHANGE 3 — Return for Correction Directly Opens Existing Draft
# =============================================================================


class TestChange3DirectReturnForCorrection:
    def test_return_without_reason_preserves_same_id_and_rejects_unauthorized(
        self,
    ) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings())
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        other = env["other_hdrs"]
        branch = env["branch_a"]

        draft = _create_draft(client, o1, branch.id, urgency="high", is_sensitive=False)
        draft_id = draft["id"]
        client.post(f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=o1)

        # Return for correction WITHOUT a separate blocking reason
        ret = client.post(
            f"/api/v1/needs-officer/approvals/{draft_id}/decision",
            headers=o1,
            json={"decision": "returned_for_correction"},
        )
        assert ret.status_code == 200, ret.text
        assert ret.json()["workflow_status"] == "returned_for_correction"
        assert len(ret.json()["approval_history"]) == 1

        # Existing draft opens with same ID and hydrated PIN code & fields
        reopened = client.get(f"/api/v1/needs-officer/drafts/{draft_id}", headers=o1)
        assert reopened.status_code == 200
        assert reopened.json()["id"] == draft_id
        assert reopened.json()["pin_code"] == "743370"

        # Cross-NGO officer is blocked from editing or viewing the draft
        assert (
            client.get(
                f"/api/v1/needs-officer/drafts/{draft_id}", headers=other
            ).status_code
            == 403
        )
        assert (
            client.patch(
                f"/api/v1/needs-officer/drafts/{draft_id}",
                headers=other,
                json={"title": "Unauthorized Edit"},
            ).status_code
            == 403
        )

        # Saving edits keeps the exact same Need ID (no duplicate created)
        edited = client.patch(
            f"/api/v1/needs-officer/drafts/{draft_id}",
            headers=o1,
            json={"title": "Updated Gosaba Ward 4 Clean Water Supply"},
        )
        assert edited.status_code == 200
        assert edited.json()["id"] == draft_id
        total_needs = db.scalars(select(CommunityNeed)).all()
        assert len(total_needs) == 1


# =============================================================================
# CHANGE 4 — Active Field Submissions Queue Filtering
# =============================================================================


class TestChange4ActiveFieldSubmissionsQueue:
    def test_incoming_queue_behavior_on_view_failed_progression_and_successful_progression(
        self,
    ) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings())
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        branch = env["branch_a"]

        sub = _create_submission(client, o1, branch.id)
        sub_id = sub["id"]

        # 1. New submission appears in default active queue
        active1 = client.get("/api/v1/needs-officer/submissions", headers=o1).json()
        assert any(item["id"] == sub_id for item in active1["items"])

        # 2. Opening submission detail does NOT remove it from active queue
        assert (
            client.get(
                f"/api/v1/needs-officer/submissions/{sub_id}", headers=o1
            ).status_code
            == 200
        )
        active2 = client.get("/api/v1/needs-officer/submissions", headers=o1).json()
        assert any(item["id"] == sub_id for item in active2["items"])

        # 3. Failed progression (non-existent group) does NOT remove it
        failed_assign = client.post(
            f"/api/v1/needs-officer/groups/{uuid4()}/submissions",
            headers=o1,
            json={"submission_id": sub_id, "relation_type": "supporting"},
        )
        assert failed_assign.status_code == 404
        active3 = client.get("/api/v1/needs-officer/submissions", headers=o1).json()
        assert any(item["id"] == sub_id for item in active3["items"])

        # 4. Successful progression into an Assessment Group removes it from active queue
        grp = client.post(
            "/api/v1/needs-officer/groups",
            headers=o1,
            json={
                "title": "Active Progression Group",
                "branch_id": str(branch.id),
                "submission_ids": [sub_id],
            },
        )
        assert grp.status_code == 201

        active4 = client.get("/api/v1/needs-officer/submissions", headers=o1).json()
        assert all(item["id"] != sub_id for item in active4["items"])

        # 5. Still preserved in Progressed / History view and direct detail route
        progressed = client.get(
            "/api/v1/needs-officer/submissions?queue_scope=progressed", headers=o1
        ).json()
        assert any(item["id"] == sub_id for item in progressed["items"])
        detail = client.get(f"/api/v1/needs-officer/submissions/{sub_id}", headers=o1)
        assert detail.status_code == 200
        assert detail.json()["description"] == sub["description"]


# =============================================================================
# SECTION 8 — Full 17-Step Cross-Workflow Integrity Scenario
# =============================================================================


class TestSection8CrossWorkflowIntegrity:
    def test_complete_17_step_cross_workflow_lifecycle(self, tmp_path: Any) -> None:
        _, db = _make_sqlite_session()
        env = _seed_workspace(db, _make_settings(tmp_path))
        client: TestClient = env["client"]
        o1 = env["officer1_hdrs"]
        o2 = env["officer2_hdrs"]
        branch = env["branch_a"]

        # 1-2. Field report submitted with attachment -> appears in active Field Submissions
        sub = _create_submission(
            client,
            o1,
            branch.id,
            title="Gosaba Jetty Flood Ration Report",
            description="50 families need dry ration kits near Gosaba jetty.",
        )
        sub_id = sub["id"]
        att = client.post(
            f"/api/v1/needs-officer/submissions/{sub_id}/attachments",
            headers=o1,
            json={
                "file_name": "jetty_survey.pdf",
                "mime_type": "application/pdf",
                "file_content_base64": base64.b64encode(b"%PDF-1.4\n%%EOF\n").decode(
                    "ascii"
                ),
                "attachment_kind": "supporting_document",
            },
        )
        assert att.status_code == 201
        assert any(
            s["id"] == sub_id
            for s in client.get("/api/v1/needs-officer/submissions", headers=o1).json()[
                "items"
            ]
        )

        # 3. Officer opens & starts reviewing -> remains in active queue
        assert (
            client.post(
                f"/api/v1/needs-officer/submissions/{sub_id}/actions/start-review",
                headers=o1,
                json={},
            ).status_code
            == 200
        )
        assert any(
            s["id"] == sub_id
            for s in client.get("/api/v1/needs-officer/submissions", headers=o1).json()[
                "items"
            ]
        )

        # 4-5. Officer assigns it to an Assessment Group -> leaves active Field Submissions
        grp_id = client.post(
            "/api/v1/needs-officer/groups",
            headers=o1,
            json={
                "title": "Mistakenly Grouped Flood Reports",
                "branch_id": str(branch.id),
                "submission_ids": [sub_id],
            },
        ).json()["id"]
        assert all(
            s["id"] != sub_id
            for s in client.get("/api/v1/needs-officer/submissions", headers=o1).json()[
                "items"
            ]
        )

        # 6-9. Officer deletes invalid Assessment Group -> original submission & attachment
        # remain preserved and reappear in active Field Submissions for valid processing
        assert (
            client.delete(
                f"/api/v1/needs-officer/groups/{grp_id}?reason=Invalid+grouping",
                headers=o1,
            ).status_code
            == 200
        )
        sub_after_del = client.get(
            f"/api/v1/needs-officer/submissions/{sub_id}", headers=o1
        ).json()
        assert sub_after_del["description"] == sub["description"]
        assert len(sub_after_del["attachments"]) == 1
        assert any(
            s["id"] == sub_id
            for s in client.get("/api/v1/needs-officer/submissions", headers=o1).json()[
                "items"
            ]
        )

        # 10-11. Create Need Draft marked SENSITIVE + CRITICAL urgency -> requires 2 officers
        draft = _create_draft(
            client,
            o1,
            branch.id,
            urgency="critical",
            is_sensitive=True,
            source_submission_ids=[sub_id],
        )
        draft_id = draft["id"]
        assert draft["required_approvals_count"] == 2
        assert (
            client.post(
                f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=o1
            ).json()["required_approvals_count"]
            == 2
        )

        # 12-16. Return for Correction opens existing draft directly (no duplicate created);
        # officer removes sensitive classification while keeping CRITICAL urgency -> 1 approval!
        ret = client.post(
            f"/api/v1/needs-officer/approvals/{draft_id}/decision",
            headers=o1,
            json={"decision": "returned_for_correction"},
        )
        assert ret.status_code == 200
        assert ret.json()["workflow_status"] == "returned_for_correction"

        corrected = client.patch(
            f"/api/v1/needs-officer/drafts/{draft_id}",
            headers=o1,
            json={"is_sensitive_or_high_impact": False, "urgency": "critical"},
        )
        assert corrected.status_code == 200
        assert corrected.json()["id"] == draft_id
        assert corrected.json()["urgency"] == "critical"
        assert corrected.json()["is_sensitive_or_high_impact"] is False
        assert corrected.json()["required_approvals_count"] == 1
        assert (
            corrected.json()["policy_label"]
            == "Standard verification — one officer approval required."
        )

        # Resubmit and complete single-officer verification even at critical urgency
        resub = client.post(
            f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=o1
        )
        assert resub.status_code == 200
        assert resub.json()["required_approvals_count"] == 1

        final_approval = client.post(
            f"/api/v1/needs-officer/approvals/{draft_id}/decision",
            headers=o2,
            json={"decision": "approved"},
        )
        assert final_approval.status_code == 200
        assert final_approval.json()["workflow_status"] == "approved"

        # 17. Verify full traceability: single Need, preserved source submission, intact history
        assert len(db.scalars(select(CommunityNeed)).all()) == 1
        assert len(final_approval.json()["approval_history"]) == 2
        assert len(final_approval.json()["audit_history"]) >= 4
        final_sub = client.get(
            f"/api/v1/needs-officer/submissions/{sub_id}", headers=o1
        ).json()
        assert final_sub["description"] == sub["description"]
        assert final_sub["status"] == "processed"
