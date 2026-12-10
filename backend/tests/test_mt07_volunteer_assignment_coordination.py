"""MT-07 Increment 2 tests: Stage E Volunteer Coordination, Eligibility Validation,
NGO Assignment Management APIs, MemberAuditLog Completeness, and Migration 0024.
"""

from __future__ import annotations

import importlib
from uuid import UUID, uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.identity import (
    AccountStatus,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.members.enums import MemberAuditAction, MembershipStatus
from app.members.models import (
    MemberAuditLog,
    OrganizationMembership,
    VolunteerAssignment,
)
from app.organizations.enums import (
    BranchOperationalStatus,
    OrganizationCategory,
    OrganizationStatus,
    VerificationStatus,
)
from app.organizations.models import Organization, OrganizationBranch
from tests.test_needs_workflow_api import (
    ALEMBIC_INI_PATH,
    _issue_bearer,
    client,  # noqa: F401
    db_session,  # noqa: F401
    test_settings,  # noqa: F401
)


def _setup_org(
    session: Session,
    settings: Settings,
    name: str,
) -> tuple[
    Organization,
    OrganizationBranch,
    OrganizationBranch,
    dict[str, str],
    dict[str, str],
]:
    org = Organization(
        name=name,
        display_name=name,
        slug=f"org-{uuid4().hex[:8]}",
        registration_number=f"REG-{uuid4().hex[:8].upper()}",
        category=OrganizationCategory.DISASTER_RELIEF.value,
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email=f"contact-{uuid4().hex[:6]}@unitecare.org",
        contact_phone=f"+9198{uuid4().int % 10**8:08d}",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add(org)
    session.flush()

    hq = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ",
        branch_code=f"HQ-{uuid4().hex[:4].upper()}",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    branch2 = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} South Branch",
        branch_code=f"SB-{uuid4().hex[:4].upper()}",
        is_headquarters=False,
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    session.add_all([hq, branch2])
    session.flush()

    identity = IdentityService(session)
    officer, officer_ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"officer-{uuid4().hex[:6]}@unitecare.org",
        full_name="Needs Coordinator",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=officer.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )

    branch_coord, branch_ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"branch-coord-{uuid4().hex[:6]}@unitecare.org",
        full_name="Branch Coordinator",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=branch_coord.id,
        role_code=RoleCode.FIELD_COORDINATOR,
        scope_type=ScopeType.BRANCH,
        scope_id=hq.id,
    )
    session.commit()

    officer_hdrs = {
        "Authorization": f"Bearer {_issue_bearer(session, settings, officer, officer_ident, active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org.id))}"
    }
    branch_hdrs = {
        "Authorization": f"Bearer {_issue_bearer(session, settings, branch_coord, branch_ident, active_scope=ScopeContext(scope_type=ScopeType.BRANCH, scope_id=hq.id))}"
    }
    return org, hq, branch2, officer_hdrs, branch_hdrs


def _create_volunteer(
    session: Session,
    settings: Settings,
    org: Organization,
    branch: OrganizationBranch,
    full_name: str,
    *,
    membership_status: MembershipStatus = MembershipStatus.ACTIVE,
    account_status: AccountStatus = AccountStatus.ACTIVE,
    is_primary_ngo: bool = True,
) -> tuple[UUID, dict[str, str]]:
    identity = IdentityService(session)
    user, ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier=f"+9197{uuid4().int % 10**8:08d}",
        full_name=full_name,
        is_verified=True,
        is_primary=True,
    )
    user.status = account_status.value
    identity.grant_role(
        user_id=user.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    session.add(
        OrganizationMembership(
            member_code=f"UC-VOL-{uuid4().hex[:6].upper()}",
            user_id=user.id,
            organization_id=org.id,
            branch_id=branch.id,
            role_code=RoleCode.VOLUNTEER.value,
            status=membership_status.value,
            is_primary_ngo=is_primary_ngo,
        )
    )
    session.commit()

    hdrs = {"Authorization": f"Bearer {_issue_bearer(session, settings, user, ident)}"}
    return user.id, hdrs


def test_migration_0024_upgrade_downgrade_reupgrade(tmp_path) -> None:
    """Migration 0024 cleanly adds and removes assignment coordination columns and unique index."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(ALEMBIC_INI_PATH.parent / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    assert script.get_heads() == ["0024_mt07_volunteer_assignment_coordination"]

    mod = importlib.import_module(
        "migrations.versions.0024_mt07_volunteer_assignment_coordination"
    )
    assert mod.down_revision == "0023_mt07_multi_ngo_contribution_lifecycle"

    engine = create_engine(f"sqlite:///{tmp_path / 'mig0024.db'}")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
            conn.exec_driver_sql(
                "CREATE TABLE need_collaborations (id VARCHAR(36) PRIMARY KEY)"
            )
            conn.exec_driver_sql(
                """
                CREATE TABLE volunteer_assignments (
                    id VARCHAR(36) PRIMARY KEY,
                    organization_id VARCHAR(36) NOT NULL,
                    need_id VARCHAR(36),
                    assigned_user_id VARCHAR(36) NOT NULL,
                    status VARCHAR(32) NOT NULL DEFAULT 'pending_acceptance'
                )
                """
            )
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()

        insp = inspect(engine)
        cols = {c["name"] for c in insp.get_columns("volunteer_assignments")}
        assert {
            "collaboration_id",
            "cancelled_at",
            "cancelled_by_user_id",
            "cancellation_reason",
            "reassigned_from_assignment_id",
            "reassignment_reason",
        } <= cols
        idxs = {i["name"] for i in insp.get_indexes("volunteer_assignments")}
        assert "uq_vol_assignments_active_need_user" in idxs

        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.downgrade()

        insp_down = inspect(engine)
        cols_down = {c["name"] for c in insp_down.get_columns("volunteer_assignments")}
        assert "collaboration_id" not in cols_down
        assert "reassigned_from_assignment_id" not in cols_down

        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
        cols_reup = {
            c["name"] for c in inspect(engine).get_columns("volunteer_assignments")
        }
        assert "collaboration_id" in cols_reup
    finally:
        engine.dispose()


def test_volunteer_assignment_eligibility_lifecycle_cancel_reassign_and_audit(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    org_a, hq_a, branch_a2, officer_a, branch_coord_a = _setup_org(
        db_session, test_settings, "Sundarban Relief A"
    )
    org_b, hq_b, _, officer_b, _ = _setup_org(
        db_session, test_settings, "Partner Relief B"
    )

    vol1_id, vol1_hdrs = _create_volunteer(
        db_session, test_settings, org_a, hq_a, "Volunteer One"
    )
    vol2_id, vol2_hdrs = _create_volunteer(
        db_session, test_settings, org_a, hq_a, "Volunteer Two"
    )
    vol_b2_id, _ = _create_volunteer(
        db_session, test_settings, org_a, branch_a2, "South Branch Volunteer"
    )
    vol_inactive_id, _ = _create_volunteer(
        db_session,
        test_settings,
        org_a,
        hq_a,
        "Pending Volunteer",
        membership_status=MembershipStatus.PENDING_APPROVAL,
    )
    vol_restricted_id, vol_restricted_hdrs = _create_volunteer(
        db_session,
        test_settings,
        org_a,
        hq_a,
        "Restricted Volunteer",
        account_status=AccountStatus.RESTRICTED,
    )

    # Org A posts verified need; Org B submits collaboration request (pending first, then approved)
    need_res = client.post(
        "/api/v1/needs",
        headers=officer_a,
        json={
            "title": "Gosaba Shelter Kit Distribution",
            "description": "Distribute water purification kits and tarpaulins in Gosaba Ward 4.",
            "category": "disaster_relief",
            "urgency": "high",
            "locality": "Gosaba Ward 4",
            "city": "South 24 Parganas",
            "state_province": "West Bengal",
            "required_resources": [
                {"name": "Water Kits", "quantity": 40, "unit": "kits"}
            ],
        },
    )
    assert need_res.status_code == 201, need_res.text
    need_id = need_res.json()["id"]

    # Org B requests collaboration (still 'requested' - NOT yet accepted!)
    collab_b_res = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=officer_b,
        json={
            "branch_id": str(hq_b.id),
            "proposed_contribution": "Org B will distribute 40 water kits.",
            "contributed_resources": [
                {"name": "Water Kits", "quantity": 40, "unit": "kits"}
            ],
        },
    )
    assert collab_b_res.status_code == 201
    collab_b_id = collab_b_res.json()["id"]

    vol_orgb_id, vol_orgb_hdrs = _create_volunteer(
        db_session, test_settings, org_b, hq_b, "Org B Volunteer"
    )

    # 1. Invalid need_id -> 404
    assert (
        client.post(
            f"/api/v1/organizations/{org_b.id}/assignments",
            headers=officer_b,
            json={
                "assigned_user_id": str(vol_orgb_id),
                "need_id": str(uuid4()),
                "title": "Invalid Need Task",
                "description": "Task referencing a nonexistent need.",
            },
        ).status_code
        == 404
    )

    # 2. Assigning against a PENDING ('requested') collaboration -> 409 Conflict
    assert (
        client.post(
            f"/api/v1/organizations/{org_b.id}/assignments",
            headers=officer_b,
            json={
                "assigned_user_id": str(vol_orgb_id),
                "need_id": need_id,
                "collaboration_id": collab_b_id,
                "title": "Premature Dispatch",
                "description": "Should fail while collaboration is only requested.",
            },
        ).status_code
        == 409
    )

    # 3. Org A (no active collaboration on this public pool need) cannot dispatch against it -> 403
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments",
            headers=officer_a,
            json={
                "assigned_user_id": str(vol1_id),
                "need_id": need_id,
                "title": "Unapproved Org Dispatch",
                "description": "Org A did not create an active collaboration on this pool need.",
            },
        ).status_code
        == 403
    )

    # Approve Org B's collaboration -> now eligible!
    assert (
        client.post(
            f"/api/v1/needs/{need_id}/collaborations/{collab_b_id}/review",
            headers=officer_a,
            json={"decision": "approve"},
        ).status_code
        == 200
    )

    # Also have Org A create an internal-style approved need or collaborate on its own need?
    # Let's create a second verified need where Org A accepts exclusive responsibility (so Org A holds an ACCEPTED NeedCollaboration)
    need_a_res = client.post(
        "/api/v1/needs",
        headers=officer_a,
        json={
            "title": "Canning Emergency Food Packs",
            "description": "Deliver emergency dry ration packs to Canning shelter.",
            "category": "food_and_nutrition",
            "urgency": "critical",
            "locality": "Canning",
            "city": "South 24 Parganas",
            "state_province": "West Bengal",
        },
    )
    need_a_id = need_a_res.json()["id"]
    assert (
        client.post(
            f"/api/v1/needs/{need_a_id}/accept",
            headers=officer_a,
            json={"branch_id": str(hq_a.id), "notes": "Accepted by Org A HQ"},
        ).status_code
        == 200
    )

    # 4. Inactive volunteer membership rejected -> 400
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments",
            headers=officer_a,
            json={
                "assigned_user_id": str(vol_inactive_id),
                "need_id": need_a_id,
                "branch_id": str(hq_a.id),
                "title": "Inactive Member Task",
                "description": "Pending membership volunteer cannot be assigned.",
            },
        ).status_code
        == 400
    )

    # 5. Restricted volunteer account rejected -> 403
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments",
            headers=officer_a,
            json={
                "assigned_user_id": str(vol_restricted_id),
                "need_id": need_a_id,
                "branch_id": str(hq_a.id),
                "title": "Restricted Volunteer Task",
                "description": "Restricted user cannot receive assignments.",
            },
        ).status_code
        == 403
    )

    # 6. Cross-branch dispatch by HQ branch coordinator to branch_a2 volunteer -> 403
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments",
            headers=branch_coord_a,
            json={
                "assigned_user_id": str(vol_b2_id),
                "need_id": need_a_id,
                "branch_id": str(branch_a2.id),
                "title": "Cross-Branch Task",
                "description": "Branch coordinator for HQ cannot assign South Branch volunteer.",
            },
        ).status_code
        == 403
    )

    # 7. Cross-organization dispatch attempt (Org B coordinator on Org A endpoint) -> 403
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments",
            headers=officer_b,
            json={
                "assigned_user_id": str(vol1_id),
                "need_id": need_a_id,
                "title": "Cross-Org Attack",
                "description": "Org B officer cannot dispatch Org A volunteers.",
            },
        ).status_code
        == 403
    )

    # 8. Valid dispatch by Org A branch coordinator -> 201 + auto-links collaboration_id + MemberAuditLog
    create_res = client.post(
        f"/api/v1/organizations/{org_a.id}/assignments",
        headers=branch_coord_a,
        json={
            "assigned_user_id": str(vol1_id),
            "need_id": need_a_id,
            "branch_id": str(hq_a.id),
            "title": "Canning Ration Distribution Run 1",
            "description": "Distribute 30 ration kits at Canning shelter check-in point.",
            "urgency": "high",
        },
    )
    assert create_res.status_code == 201, create_res.text
    a1 = create_res.json()
    a1_id = a1["id"]
    assert a1["collaboration_id"] is not None
    assert a1["need_title"] == "Canning Emergency Food Packs"
    assert a1["assigned_user_name"] == "Volunteer One"

    # 9. Duplicate active/pending assignment for same (org, need, volunteer) -> 409 Conflict
    dup_res = client.post(
        f"/api/v1/organizations/{org_a.id}/assignments",
        headers=officer_a,
        json={
            "assigned_user_id": str(vol1_id),
            "need_id": need_a_id,
            "branch_id": str(hq_a.id),
            "title": "Duplicate Dispatch",
            "description": "Duplicate assignment for same volunteer and need.",
        },
    )
    assert dup_res.status_code == 409

    # 10. Restricted account cannot mutate assignments even via mobile endpoint -> 403
    assert (
        client.patch(
            "/api/v1/me/availability",
            headers=vol_restricted_hdrs,
            json={"is_available": True},
        ).status_code
        == 403
    )

    # 11. Volunteer 1 accepts, starts, and completes assignment -> availability locks then unlocks,
    #     AND CommunityNeed / NeedCollaboration remain NOT fulfilled / NOT delivered!
    acc = client.post(
        f"/api/v1/me/volunteer-assignments/{a1_id}/accept", headers=vol1_hdrs
    )
    assert acc.status_code == 200
    assert acc.json()["availability"]["is_locked"] is True

    start = client.patch(
        f"/api/v1/me/volunteer-assignments/{a1_id}/progress",
        headers=vol1_hdrs,
        json={
            "status": "in_progress",
            "progress_percent": 15,
            "progress_notes": "En route",
        },
    )
    assert start.status_code == 200
    assert start.json()["assignment"]["status"] == "in_progress"

    comp = client.post(
        f"/api/v1/me/volunteer-assignments/{a1_id}/complete",
        headers=vol1_hdrs,
        json={"completion_notes": "Completed shelter distribution run 1"},
    )
    assert comp.status_code == 200
    assert comp.json()["assignment"]["status"] == "completed"
    assert comp.json()["availability"]["is_locked"] is False

    # Critical MT-07 invariant: Volunteer task completion NEVER fulfills Need or delivers Assistance!
    need_after_vol = client.get(f"/api/v1/needs/{need_a_id}", headers=officer_a).json()
    assert need_after_vol["status"] != "fulfilled"
    assert need_after_vol["my_collaboration"]["status"] != "completed"

    # 12. Dispatch a second run to Volunteer 1, Volunteer 1 accepts -> NGO reassigns to Volunteer 2!
    a2_res = client.post(
        f"/api/v1/organizations/{org_a.id}/assignments",
        headers=officer_a,
        json={
            "assigned_user_id": str(vol1_id),
            "need_id": need_a_id,
            "branch_id": str(hq_a.id),
            "title": "Canning Ration Distribution Run 2",
            "description": "Second supply trip to Canning shelter.",
            "urgency": "high",
        },
    )
    assert a2_res.status_code == 201
    a2_id = a2_res.json()["id"]
    assert (
        client.post(
            f"/api/v1/me/volunteer-assignments/{a2_id}/accept", headers=vol1_hdrs
        ).status_code
        == 200
    )

    # Reassigning to same volunteer fails -> 400
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments/{a2_id}/reassign",
            headers=officer_a,
            json={"new_assigned_user_id": str(vol1_id), "reason": "No change attempt"},
        ).status_code
        == 400
    )

    # Reassign to Volunteer 2 -> old assignment becomes cancelled (preserved!), new one created, Vol 1 unlocked!
    reas_res = client.post(
        f"/api/v1/organizations/{org_a.id}/assignments/{a2_id}/reassign",
        headers=officer_a,
        json={
            "new_assigned_user_id": str(vol2_id),
            "reason": "Volunteer One vehicle delayed; reassigning to Volunteer Two",
        },
    )
    assert reas_res.status_code == 201, reas_res.text
    a3 = reas_res.json()
    a3_id = a3["id"]
    assert a3["assigned_user_id"] == str(vol2_id)
    assert a3["reassigned_from_assignment_id"] == a2_id
    assert a3["status"] == "pending_acceptance"

    # Verify Vol 1 availability unlocked automatically
    vol1_avail = client.get("/api/v1/me/availability", headers=vol1_hdrs).json()
    assert vol1_avail["is_locked"] is False
    assert vol1_avail["is_available"] is True

    # Old assignment still exists in DB as cancelled (never deleted!)
    old_row = db_session.get(VolunteerAssignment, UUID(a2_id))
    assert old_row is not None
    assert old_row.status == "cancelled"

    # 13. Volunteer 2 accepts then NGO cancels assignment a3 -> unlocks Vol 2 & logs audit!
    assert (
        client.post(
            f"/api/v1/me/volunteer-assignments/{a3_id}/accept", headers=vol2_hdrs
        ).status_code
        == 200
    )
    cancel_res = client.post(
        f"/api/v1/organizations/{org_a.id}/assignments/{a3_id}/cancel",
        headers=officer_a,
        json={"reason": "Shelter distribution batch postponed by local authorities"},
    )
    assert cancel_res.status_code == 200, cancel_res.text
    assert cancel_res.json()["status"] == "cancelled"

    # Cannot cancel again -> 409
    assert (
        client.post(
            f"/api/v1/organizations/{org_a.id}/assignments/{a3_id}/cancel",
            headers=officer_a,
            json={"reason": "Duplicate cancellation"},
        ).status_code
        == 409
    )

    # 14. List & detail endpoints enforce org/branch scope and return complete MemberAuditLog history
    list_res = client.get(
        f"/api/v1/organizations/{org_a.id}/assignments?need_id={need_a_id}",
        headers=branch_coord_a,
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 3
    assert (
        client.get(
            f"/api/v1/organizations/{org_a.id}/assignments?branch_id={branch_a2.id}",
            headers=branch_coord_a,
        ).status_code
        == 403
    )

    detail_a3 = client.get(
        f"/api/v1/organizations/{org_a.id}/assignments/{a3_id}",
        headers=officer_a,
    )
    assert detail_a3.status_code == 200
    audit_actions = [e["action"] for e in detail_a3.json()["audit_history"]]
    assert MemberAuditAction.ASSIGNMENT_REASSIGNED.value in audit_actions
    assert MemberAuditAction.ASSIGNMENT_ACCEPTED.value in audit_actions
    assert MemberAuditAction.ASSIGNMENT_CANCELLED.value in audit_actions

    all_org_audits = (
        db_session.execute(
            select(MemberAuditLog.action).where(
                MemberAuditLog.organization_id == org_a.id
            )
        )
        .scalars()
        .all()
    )
    assert MemberAuditAction.ASSIGNMENT_CREATED.value in all_org_audits
    assert MemberAuditAction.ASSIGNMENT_STARTED.value in all_org_audits
    assert MemberAuditAction.ASSIGNMENT_COMPLETED.value in all_org_audits

    # 15. Stale contribution protection: dispatch to Org B volunteer on active collaboration,
    #     then Org B cancels collaboration -> volunteer CANNOT accept stale assignment!
    b_assign = client.post(
        f"/api/v1/organizations/{org_b.id}/assignments",
        headers=officer_b,
        json={
            "assigned_user_id": str(vol_orgb_id),
            "need_id": need_id,
            "collaboration_id": collab_b_id,
            "branch_id": str(hq_b.id),
            "title": "Org B Water Kit Run",
            "description": "Deliver 40 water kits to Gosaba.",
        },
    )
    assert b_assign.status_code == 201
    b_assign_id = b_assign.json()["id"]

    # Cancel collaboration B
    assert (
        client.patch(
            f"/api/v1/needs/{need_id}/collaborations/{collab_b_id}",
            headers=officer_b,
            json={"status": "cancelled", "reason": "Supply chain disrupted"},
        ).status_code
        == 200
    )

    # Org B volunteer cannot accept assignment linked to cancelled collaboration -> 409
    stale_acc = client.post(
        f"/api/v1/me/volunteer-assignments/{b_assign_id}/accept",
        headers=vol_orgb_hdrs,
    )
    assert stale_acc.status_code == 409

    # 16. Decline flow records ASSIGNMENT_DECLINED audit log cleanly
    dec_assign = client.post(
        f"/api/v1/organizations/{org_a.id}/assignments",
        headers=officer_a,
        json={
            "assigned_user_id": str(vol2_id),
            "need_id": need_a_id,
            "branch_id": str(hq_a.id),
            "title": "Canning Ration Distribution Run 3",
            "description": "Evening follow-up check at Canning shelter.",
        },
    )
    assert dec_assign.status_code == 201
    dec_id = dec_assign.json()["id"]
    dec_res = client.post(
        f"/api/v1/me/volunteer-assignments/{dec_id}/decline",
        headers=vol2_hdrs,
        json={"reason": "Out of station"},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["assignment"]["status"] == "declined"

    # Concurrent double-accept on an already accepted/declined assignment returns 409
    assert (
        client.post(
            f"/api/v1/me/volunteer-assignments/{dec_id}/accept",
            headers=vol2_hdrs,
        ).status_code
        == 409
    )

    org_audits_final = (
        db_session.execute(
            select(MemberAuditLog.action).where(
                MemberAuditLog.organization_id == org_a.id
            )
        )
        .scalars()
        .all()
    )
    assert MemberAuditAction.ASSIGNMENT_DECLINED.value in org_audits_final
