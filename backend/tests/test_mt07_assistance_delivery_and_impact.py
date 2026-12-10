"""MT-07 Increment 3 tests: Stage F (AssistanceDelivery, Evidence, Human Verification,
Anti-Self-Verification, Quantity Integrity) & Stage G (NeedImpactRecord, Reversal, AI Summary).
"""

from __future__ import annotations

import base64
import importlib
from datetime import UTC, datetime
from uuid import UUID, uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.deliveries.enums import (
    DeliveryAuditAction,
    DeliveryEvidenceReviewStatus,
    DeliveryStatus,
)
from app.deliveries.impact_ai import ImpactSummarizationService
from app.deliveries.models import DeliveryAuditLog
from app.deliveries.schemas import ImpactAISummaryRequest
from app.identity import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
)
from app.identity.contracts import AuthenticatedPrincipal, RoleGrantDTO
from app.members.enums import MembershipStatus, VolunteerAssignmentStatus
from app.members.models import OrganizationMembership, VolunteerAssignment
from app.needs.enums import (
    CollaborationStatus,
    NeedCategory,
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
    NeedVerificationStatus,
    NeedVisibilityScope,
    NeedWorkflowStatus,
)
from app.needs.models import CommunityNeed, NeedCollaboration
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

_PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< >>\n%%EOF"
_PDF_B64 = base64.b64encode(_PDF_BYTES).decode("ascii")
_INVALID_B64 = base64.b64encode(b"NOT_A_REAL_PDF_FILE").decode("ascii")


def _create_user_with_hdrs(
    session: Session,
    settings: Settings,
    *,
    role: RoleCode,
    scope_type: ScopeType,
    scope_id: UUID | None,
    full_name: str,
    account_status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[UUID, dict[str, str], AuthenticatedPrincipal]:
    identity = IdentityService(session)
    user, ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"u-{uuid4().hex[:8]}@unitecare.org",
        full_name=full_name,
        is_verified=True,
        is_primary=True,
    )
    user.status = account_status.value
    grant = identity.grant_role(
        user_id=user.id,
        role_code=role,
        scope_type=scope_type,
        scope_id=scope_id,
    )
    session.flush()
    active_scope = (
        ScopeContext(scope_type=scope_type, scope_id=scope_id)
        if scope_id is not None
        else ScopeContext(scope_type=ScopeType.PLATFORM)
    )
    token = _issue_bearer(session, settings, user, ident, active_scope=active_scope)
    principal = AuthenticatedPrincipal(
        user_id=user.id,
        status=account_status,
        auth_method=AuthMethod.SESSION,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=ident.id,
        verified_identifier_type=ident.identifier_type,
        grants=(
            RoleGrantDTO(
                grant_id=grant.id,
                role_code=role,
                scope=active_scope,
                granted_at=datetime.now(UTC),
            ),
        ),
        active_scope=active_scope,
        authenticated_at=datetime.now(UTC),
    )
    return user.id, {"Authorization": f"Bearer {token}"}, principal


def _create_org_with_branches(
    session: Session, name: str
) -> tuple[Organization, OrganizationBranch, OrganizationBranch]:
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
    b1 = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ Branch",
        branch_code=f"HQ-{uuid4().hex[:4].upper()}",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    b2 = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} South Branch",
        branch_code=f"SB-{uuid4().hex[:4].upper()}",
        is_headquarters=False,
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    session.add_all([b1, b2])
    session.flush()
    return org, b1, b2


def test_migration_0025_upgrade_downgrade_reupgrade(tmp_path) -> None:
    """Migration 0025 cleanly creates and removes Stage F/G delivery & impact tables."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(ALEMBIC_INI_PATH.parent / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    assert len(script.get_heads()) == 1

    mod = importlib.import_module(
        "migrations.versions.0025_mt07_assistance_delivery_and_impact"
    )
    assert mod.down_revision == "0024_mt07_volunteer_assignment_coordination"

    engine = create_engine(f"sqlite:///{tmp_path / 'mig0025.db'}")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE users (id VARCHAR(36) PRIMARY KEY)")
            conn.exec_driver_sql(
                "CREATE TABLE organizations (id VARCHAR(36) PRIMARY KEY)"
            )
            conn.exec_driver_sql(
                "CREATE TABLE organization_branches (id VARCHAR(36) PRIMARY KEY)"
            )
            conn.exec_driver_sql(
                "CREATE TABLE community_needs (id VARCHAR(36) PRIMARY KEY)"
            )
            conn.exec_driver_sql(
                "CREATE TABLE need_collaborations (id VARCHAR(36) PRIMARY KEY)"
            )
            conn.exec_driver_sql(
                "CREATE TABLE volunteer_assignments (id VARCHAR(36) PRIMARY KEY)"
            )
            mc = MigrationContext.configure(conn)
            with Operations.context(mc):
                mod.upgrade()

        tables = set(inspect(engine).get_table_names())
        expected = {
            "assistance_deliveries",
            "delivery_evidence",
            "delivery_verifications",
            "need_impact_records",
            "delivery_audit_logs",
        }
        assert expected.issubset(tables)
        imp_indexes = {
            i["name"] for i in inspect(engine).get_indexes("need_impact_records")
        }
        assert "uq_need_impact_active_delivery" in imp_indexes

        with engine.begin() as conn:
            mc = MigrationContext.configure(conn)
            with Operations.context(mc):
                mod.downgrade()
        assert expected.isdisjoint(set(inspect(engine).get_table_names()))

        with engine.begin() as conn:
            mc = MigrationContext.configure(conn)
            with Operations.context(mc):
                mod.upgrade()
        assert expected.issubset(set(inspect(engine).get_table_names()))
    finally:
        engine.dispose()


def test_stage_f_and_g_end_to_end_delivery_verification_security_impact_and_ai(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    """Comprehensive verification of Stage F delivery lifecycle, evidence, anti-self-verification,
    multi-NGO & multi-delivery quantity integrity, Stage G impact aggregation, reversals, and disabled AI.
    """
    org1, b1, b2 = _create_org_with_branches(db_session, "Sundarban Relief")
    org2, org2_b1, _ = _create_org_with_branches(db_session, "Delta Medical NGO")

    coord_uid, coord_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org1.id,
        full_name="Coordinator One",
    )
    verifier_uid, verifier_hdrs, verifier_principal = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org1.id,
        full_name="HQ Verifier Two",
    )
    _, branch1_admin_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=b1.id,
        full_name="Branch One Admin",
    )
    _, branch2_admin_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.BRANCH_ADMIN,
        scope_type=ScopeType.BRANCH,
        scope_id=b2.id,
        full_name="Branch Two Admin",
    )
    _, field_coord_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.FIELD_COORDINATOR,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org1.id,
        full_name="Field Coordinator",
    )
    _, org2_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org2.id,
        full_name="Other NGO Officer",
    )

    vol_uid, vol_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org1.id,
        full_name="Field Volunteer A",
    )
    db_session.add(
        OrganizationMembership(
            member_code=f"UC-VOL-{uuid4().hex[:6].upper()}",
            user_id=vol_uid,
            organization_id=org1.id,
            branch_id=b1.id,
            role_code=RoleCode.VOLUNTEER.value,
            status=MembershipStatus.ACTIVE.value,
            is_primary_ngo=True,
        )
    )

    _, restricted_hdrs, _ = _create_user_with_hdrs(
        db_session,
        test_settings,
        role=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org1.id,
        full_name="Restricted Officer",
        account_status=AccountStatus.RESTRICTED,
    )

    # Create a human-verified, approved CommunityNeed with affected_people_count = 500
    need = CommunityNeed(
        title="Cyclone Ward 9 Clean Water & Kits",
        description="Urgent drinking water & medical kits after embankment breach.",
        category=NeedCategory.DISASTER_RELIEF.value,
        urgency=NeedUrgency.HIGH.value,
        locality="Gosaba Ward 9",
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        affected_people_count=500,
        affected_families_count=120,
        required_resources=[
            {"name": "Water Kits", "quantity": 150, "unit": "kits"},
        ],
        status=NeedStatus.IN_PROGRESS.value,
        source_type=NeedSourceType.NGO.value,
        submitted_by_user_id=coord_uid,
        submitting_organization_id=org1.id,
        visibility_scope=NeedVisibilityScope.PUBLIC_POOL.value,
        workflow_status=NeedWorkflowStatus.APPROVED.value,
        verification_status=NeedVerificationStatus.VERIFIED.value,
        verified_by_user_id=verifier_uid,
        verified_at=datetime.now(UTC),
    )
    # Also create an unverified need to ensure deliveries cannot attach to unverified needs
    unverified_need = CommunityNeed(
        title="Unverified Flood Need",
        description="Pending legitimacy check.",
        category=NeedCategory.DISASTER_RELIEF.value,
        urgency=NeedUrgency.MEDIUM.value,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        required_resources=[{"name": "Water Kits", "quantity": 50, "unit": "kits"}],
        status=NeedStatus.OPEN.value,
        source_type=NeedSourceType.FIELD_REPORTER.value,
        submitted_by_user_id=coord_uid,
        submitting_organization_id=org1.id,
        visibility_scope=NeedVisibilityScope.PUBLIC_POOL.value,
        workflow_status=NeedWorkflowStatus.APPROVED.value,
        verification_status=NeedVerificationStatus.UNVERIFIED.value,
    )
    db_session.add_all([need, unverified_need])
    db_session.flush()

    collab1 = NeedCollaboration(
        need_id=need.id,
        organization_id=org1.id,
        branch_id=b1.id,
        requested_by_user_id=coord_uid,
        status=CollaborationStatus.ACCEPTED.value,
        proposed_contribution="Supply 100 Water Kits across two phases",
        contributed_resources=[{"name": "Water Kits", "quantity": 100, "unit": "kits"}],
    )
    collab1_pending = NeedCollaboration(
        need_id=need.id,
        organization_id=org2.id,
        branch_id=org2_b1.id,
        requested_by_user_id=coord_uid,
        status=CollaborationStatus.REQUESTED.value,
        proposed_contribution="Pending 50 Water Kits",
        contributed_resources=[{"name": "Water Kits", "quantity": 50, "unit": "kits"}],
    )
    collab2 = NeedCollaboration(
        need_id=unverified_need.id,
        organization_id=org1.id,
        branch_id=b1.id,
        requested_by_user_id=coord_uid,
        status=CollaborationStatus.ACCEPTED.value,
        proposed_contribution="Unverified need test",
        contributed_resources=[{"name": "Water Kits", "quantity": 50, "unit": "kits"}],
    )
    db_session.add_all([collab1, collab1_pending, collab2])
    db_session.flush()

    asgn = VolunteerAssignment(
        organization_id=org1.id,
        branch_id=b1.id,
        need_id=need.id,
        collaboration_id=collab1.id,
        assigned_user_id=vol_uid,
        assigned_by_user_id=coord_uid,
        title="Deliver Water Kits to Ward 9",
        description="Handover water kits at Ward 9 relief camp.",
        status=VolunteerAssignmentStatus.COMPLETED.value,
    )
    db_session.add(asgn)
    db_session.commit()

    # 1. Completing volunteer assignment alone MUST create zero deliveries and zero verified impact
    impact0 = client.get("/api/v1/deliveries/impact/summary", headers=verifier_hdrs)
    assert impact0.status_code == 200
    assert impact0.json()["total_verified_deliveries_count"] == 0
    assert impact0.json()["total_verified_quantity"] == 0.0

    # 2. Unverified need & non-accepted collaboration & cross-org delivery creation rejected
    bad_unver = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers=coord_hdrs,
        json={
            "need_id": str(unverified_need.id),
            "collaboration_id": str(collab2.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 10,
        },
    )
    assert bad_unver.status_code == 400

    bad_pending_collab = client.post(
        f"/api/v1/organizations/{org2.id}/deliveries",
        headers=org2_hdrs,
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1_pending.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 10,
        },
    )
    assert bad_pending_collab.status_code == 409

    # Cross-org & restricted creation rejected
    assert (
        client.post(
            f"/api/v1/organizations/{org1.id}/deliveries",
            headers=org2_hdrs,
            json={
                "need_id": str(need.id),
                "collaboration_id": str(collab1.id),
                "resource_name": "Water Kits",
                "unit": "kits",
                "expected_quantity": 10,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/organizations/{org1.id}/deliveries",
            headers=restricted_hdrs,
            json={
                "need_id": str(need.id),
                "collaboration_id": str(collab1.id),
                "resource_name": "Water Kits",
                "unit": "kits",
                "expected_quantity": 10,
            },
        ).status_code
        == 403
    )

    # 3. Create Delivery #1 (60 kits) with Idempotency-Key + check idempotency deduplication
    res_d1 = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers={**coord_hdrs, "Idempotency-Key": "dlv-idem-key-1"},
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1.id),
            "volunteer_assignment_id": str(asgn.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 60,
        },
    )
    assert res_d1.status_code == 201
    d1 = res_d1.json()
    d1_id = d1["id"]
    assert d1["status"] == DeliveryStatus.DRAFT.value

    res_d1_dup = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers={**coord_hdrs, "Idempotency-Key": "dlv-idem-key-1"},
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1.id),
            "volunteer_assignment_id": str(asgn.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 60,
        },
    )
    assert res_d1_dup.status_code == 201
    assert res_d1_dup.json()["id"] == d1_id

    # Exceeding committed contribution across multiple deliveries (60 + 50 = 110 > 100) blocked!
    over_alloc = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers=coord_hdrs,
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 50,
        },
    )
    assert over_alloc.status_code == 409

    # 4. Dispatch Delivery #1 (does NOT count as delivered or impact!)
    disp = client.post(
        f"/api/v1/deliveries/{d1_id}/dispatch",
        headers=coord_hdrs,
        json={"dispatched_quantity": 60, "expected_version": 1},
    )
    assert disp.status_code == 200
    assert disp.json()["status"] == DeliveryStatus.DISPATCHED.value

    # Stale optimistic lock rejected
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/report",
            headers=vol_hdrs,
            json={
                "outcome": "partial",
                "reported_delivered_quantity": 45,
                "expected_version": 1,
            },
        ).status_code
        == 409
    )

    impact_after_dispatch = client.get(
        "/api/v1/deliveries/impact/summary", headers=verifier_hdrs
    ).json()
    assert impact_after_dispatch["total_verified_deliveries_count"] == 0
    assert impact_after_dispatch["excluded_counts"]["dispatched"] == 1

    # 5. Volunteer sees delivery in /me/deliveries, uploads evidence (invalid rejected, valid accepted),
    # and reports partial delivery (45 of 60) -> awaiting verification
    my_dlvs = client.get("/api/v1/me/deliveries", headers=vol_hdrs)
    assert my_dlvs.status_code == 200
    assert [i["id"] for i in my_dlvs.json()["items"]] == [d1_id]
    assert my_dlvs.json()["items"][0]["can_verify"] is False

    # Invalid magic-byte PDF rejected cleanly
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/evidence",
            headers=vol_hdrs,
            json={
                "evidence_kind": "confirmation_document",
                "file_name": "fake.pdf",
                "mime_type": "application/pdf",
                "content_base64": _INVALID_B64,
            },
        ).status_code
        == 400
    )

    ev_upload = client.post(
        f"/api/v1/deliveries/{d1_id}/evidence",
        headers=vol_hdrs,
        json={
            "evidence_kind": "confirmation_document",
            "file_name": "handover-slip.pdf",
            "mime_type": "application/pdf",
            "content_base64": _PDF_B64,
            "caption": "Signed relief camp receipt",
        },
    )
    assert ev_upload.status_code == 201
    ev_id = ev_upload.json()["id"]
    assert "storage_key" not in ev_upload.json()

    # Cross-org & branch-2 access to evidence & delivery blocked!
    assert (
        client.get(
            f"/api/v1/deliveries/{d1_id}/evidence/{ev_id}/file", headers=org2_hdrs
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/deliveries/{d1_id}/evidence/{ev_id}/file",
            headers=branch2_admin_hdrs,
        ).status_code
        == 403
    )
    dl_ok = client.get(
        f"/api/v1/deliveries/{d1_id}/evidence/{ev_id}/file", headers=branch1_admin_hdrs
    )
    assert dl_ok.status_code == 200
    assert dl_ok.content == _PDF_BYTES
    assert "no-store" in dl_ok.headers["cache-control"]

    # Volunteer rejects self-review of evidence; verifier CAN reject fake/blurry evidence
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/evidence/{ev_id}/review",
            headers=vol_hdrs,
            json={"decision": "accept"},
        ).status_code
        == 403
    )
    ev_rej = client.post(
        f"/api/v1/deliveries/{d1_id}/evidence/{ev_id}/review",
        headers=verifier_hdrs,
        json={"decision": "reject", "reason": "Stamp unreadable; attach clearer scan"},
    )
    assert ev_rej.status_code == 200
    assert ev_rej.json()["review_status"] == DeliveryEvidenceReviewStatus.REJECTED.value

    # Cannot report > dispatched quantity
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/report",
            headers=vol_hdrs,
            json={
                "outcome": "full",
                "reported_delivered_quantity": 75,
                "expected_version": 4,
            },
        ).status_code
        == 400
    )

    rep1 = client.post(
        f"/api/v1/deliveries/{d1_id}/report",
        headers=vol_hdrs,
        json={
            "outcome": "partial",
            "reported_delivered_quantity": 45,
            "report_notes": "45 kits handed over; 15 retained due to flooded access.",
            "expected_version": 4,
        },
    )
    assert rep1.status_code == 200
    assert rep1.json()["status"] == DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value
    assert rep1.json()["verified_delivered_quantity"] == 0.0

    # Reported delivery MUST NOT count toward verified impact yet!
    impact_reported = client.get(
        "/api/v1/deliveries/impact/summary", headers=verifier_hdrs
    ).json()
    assert impact_reported["total_verified_deliveries_count"] == 0
    assert impact_reported["excluded_counts"]["delivered_awaiting_verification"] == 1

    # 6. Anti-self-verification & role checks before verifying
    # Volunteer cannot verify own delivery
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/verify",
            headers=vol_hdrs,
            json={"decision": "approve_partial", "verified_quantity": 45},
        ).status_code
        == 403
    )
    # Dispatcher (coord_hdrs) cannot self-verify a delivery they dispatched
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/verify",
            headers=coord_hdrs,
            json={"decision": "approve_partial", "verified_quantity": 45},
        ).status_code
        == 403
    )
    # Field Coordinator cannot verify deliveries
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/verify",
            headers=field_coord_hdrs,
            json={"decision": "approve_partial", "verified_quantity": 45},
        ).status_code
        == 403
    )
    # Branch 2 admin cannot verify Branch 1 delivery
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/verify",
            headers=branch2_admin_hdrs,
            json={"decision": "approve_partial", "verified_quantity": 45},
        ).status_code
        == 403
    )
    # Cross-org admin cannot verify
    assert (
        client.post(
            f"/api/v1/deliveries/{d1_id}/verify",
            headers=org2_hdrs,
            json={"decision": "approve_partial", "verified_quantity": 45},
        ).status_code
        == 403
    )

    # HQ Verifier requests additional evidence first
    req_ev = client.post(
        f"/api/v1/deliveries/{d1_id}/verify",
        headers=verifier_hdrs,
        json={
            "decision": "request_evidence",
            "notes": "Please upload clear handover slip scan.",
        },
    )
    assert req_ev.status_code == 200
    assert req_ev.json()["additional_evidence_requested"] is True
    assert (
        req_ev.json()["status"] == DeliveryStatus.DELIVERED_AWAITING_VERIFICATION.value
    )

    # Upload second evidence & verify partial (45 of 60 kits)
    ev2 = client.post(
        f"/api/v1/deliveries/{d1_id}/evidence",
        headers=vol_hdrs,
        json={
            "evidence_kind": "receipt_acknowledgement",
            "file_name": "handover-clear.pdf",
            "mime_type": "application/pdf",
            "content_base64": _PDF_B64,
        },
    ).json()

    ver1 = client.post(
        f"/api/v1/deliveries/{d1_id}/verify",
        headers=verifier_hdrs,
        json={
            "decision": "approve_partial",
            "verified_quantity": 45,
            "notes": "Verified 45 kits delivered.",
            "reviewed_evidence_ids": [ev2["id"]],
        },
    )
    assert ver1.status_code == 200
    assert ver1.json()["status"] == DeliveryStatus.PARTIALLY_DELIVERED.value
    assert ver1.json()["verified_delivered_quantity"] == 45.0
    assert len(ver1.json()["impact_records"]) == 1

    # Duplicate verification MUST be rejected with 409 Conflict (prevents double counting)
    dup_ver = client.post(
        f"/api/v1/deliveries/{d1_id}/verify",
        headers=verifier_hdrs,
        json={"decision": "approve_full", "verified_quantity": 45},
    )
    assert dup_ver.status_code == 409

    # 7. Remaining capacity for collab1 is now 100 - 45 = 55!
    # Create Delivery #2 (40 kits, dispatched immediately) -> Full verified
    # Create Delivery #3 (15 kits) -> Cancelled (should contribute 0 and free 15)
    d2 = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers=coord_hdrs,
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 40,
            "dispatch_immediately": True,
        },
    )
    assert d2.status_code == 201
    d2_id = d2.json()["id"]

    # Volunteer NOT assigned on d2, coordinator reports full delivery; branch1_admin verifies full!
    assert (
        client.post(
            f"/api/v1/deliveries/{d2_id}/report",
            headers=coord_hdrs,
            json={"outcome": "full", "reported_delivered_quantity": 40},
        ).status_code
        == 200
    )
    ver2 = client.post(
        f"/api/v1/deliveries/{d2_id}/verify",
        headers=branch1_admin_hdrs,
        json={"decision": "approve_full", "verified_quantity": 40},
    )
    assert ver2.status_code == 200
    assert ver2.json()["status"] == DeliveryStatus.VERIFIED.value

    # Approve org2's pending collaboration (via Platform/Submitting org1 admin) so org2 also delivers against the SAME need!
    # Multi-NGO contribution delivery on the same need
    collab1_pending_ref = collab1_pending
    collab1_pending_ref.status = CollaborationStatus.ACCEPTED.value
    db_session.commit()

    d_org2 = client.post(
        f"/api/v1/organizations/{org2.id}/deliveries",
        headers=org2_hdrs,
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1_pending_ref.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 50,
            "dispatch_immediately": True,
        },
    )
    assert d_org2.status_code == 201
    d_org2_id = d_org2.json()["id"]
    # Coordinator reports failure -> failed (excluded from impact)
    assert (
        client.post(
            f"/api/v1/deliveries/{d_org2_id}/report",
            headers=org2_hdrs,
            json={
                "outcome": "failed",
                "reported_delivered_quantity": 0,
                "report_notes": "Bridge collapsed before arrival",
            },
        ).status_code
        == 200
    )

    # Create Delivery #4 (15 kits for org1) -> report -> officer marks Disputed
    d4_id = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers=coord_hdrs,
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 15,
            "dispatch_immediately": True,
        },
    ).json()["id"]
    client.post(
        f"/api/v1/deliveries/{d4_id}/report",
        headers=coord_hdrs,
        json={"outcome": "full", "reported_delivered_quantity": 15},
    )
    assert (
        client.post(
            f"/api/v1/deliveries/{d4_id}/verify",
            headers=verifier_hdrs,
            json={"decision": "mark_disputed", "notes": "Receipt count mismatch"},
        ).json()["status"]
        == DeliveryStatus.DISPUTED.value
    )

    # Create Delivery #5 (15 kits) -> Cancelled
    d5_id = client.post(
        f"/api/v1/organizations/{org1.id}/deliveries",
        headers=coord_hdrs,
        json={
            "need_id": str(need.id),
            "collaboration_id": str(collab1.id),
            "resource_name": "Water Kits",
            "unit": "kits",
            "expected_quantity": 15,
        },
    ).json()["id"]
    assert (
        client.post(
            f"/api/v1/deliveries/{d5_id}/cancel",
            headers=coord_hdrs,
            json={"reason": "Vehicle reassigned to urgent route"},
        ).json()["status"]
        == DeliveryStatus.CANCELLED.value
    )

    # 8. Impact summary check: ONLY 45 + 40 = 85 counted! Disputed, failed, cancelled excluded.
    # Also test unauthorized impact access (volunteer rejected; org2 sees only org2=0, never org1!)
    assert (
        client.get("/api/v1/deliveries/impact/summary", headers=vol_hdrs).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/deliveries/impact/summary?organization_id={org1.id}",
            headers=org2_hdrs,
        ).status_code
        == 403
    )

    imp = client.get("/api/v1/deliveries/impact/summary", headers=verifier_hdrs)
    assert imp.status_code == 200
    imp_json = imp.json()
    assert imp_json["total_verified_deliveries_count"] == 2
    assert imp_json["partial_verified_deliveries_count"] == 1
    assert imp_json["total_verified_quantity"] == 85.0
    assert imp_json["excluded_counts"]["disputed"] == 1
    assert imp_json["excluded_counts"]["cancelled"] == 1
    assert "affected_people_count" in imp_json["need_affected_counts_note"]
    assert imp_json["by_need"][0]["reported_affected_people_estimate"] == 500
    assert len(imp_json["by_period"]) == 1
    assert len(imp_json["records"]) == 2

    # 9. Auditable verification correction / reversal recalculates impact without deleting history!
    rev_corr = client.post(
        f"/api/v1/deliveries/{d2_id}/reverse",
        headers=verifier_hdrs,
        json={
            "reason": "Recount showed 30 undamaged kits delivered instead of 40",
            "resulting_status": "partially_delivered",
            "corrected_verified_quantity": 30,
        },
    )
    assert rev_corr.status_code == 200
    rev_detail = rev_corr.json()
    assert rev_detail["status"] == DeliveryStatus.PARTIALLY_DELIVERED.value
    assert rev_detail["verified_delivered_quantity"] == 30.0
    assert len(rev_detail["impact_records"]) == 2
    reversed_rows = [r for r in rev_detail["impact_records"] if r["is_reversed"]]
    active_rows = [r for r in rev_detail["impact_records"] if not r["is_reversed"]]
    assert len(reversed_rows) == 1
    assert len(active_rows) == 1
    assert active_rows[0]["supersedes_record_id"] == reversed_rows[0]["id"]

    # Updated impact total must now be 45 + 30 = 75, and excluded_counts['reversed'] == 1!
    imp2 = client.get("/api/v1/deliveries/impact/summary", headers=verifier_hdrs).json()
    assert imp2["total_verified_quantity"] == 75.0
    assert imp2["excluded_counts"]["reversed"] == 1

    # 10. Audit log completeness check across DB
    audit_actions = set(
        db_session.execute(
            select(DeliveryAuditLog.action).where(DeliveryAuditLog.need_id == need.id)
        )
        .scalars()
        .all()
    )
    for expected_action in (
        DeliveryAuditAction.CREATED.value,
        DeliveryAuditAction.DISPATCHED.value,
        DeliveryAuditAction.REPORTED.value,
        DeliveryAuditAction.EVIDENCE_ADDED.value,
        DeliveryAuditAction.EVIDENCE_REJECTED.value,
        DeliveryAuditAction.EVIDENCE_REQUESTED.value,
        DeliveryAuditAction.VERIFIED_PARTIAL.value,
        DeliveryAuditAction.VERIFIED_FULL.value,
        DeliveryAuditAction.DISPUTED.value,
        DeliveryAuditAction.CANCELLED.value,
        DeliveryAuditAction.VERIFICATION_CORRECTED.value,
    ):
        assert expected_action in audit_actions

    # 11. Stage G AI Impact Summarization: default disabled -> deterministic fallback; mock gateway -> labeled draft
    default_cfg = Settings()
    assert default_cfg.ai_enabled is False
    assert default_cfg.ai_impact_summarization_enabled is False

    ai_default = client.post(
        "/api/v1/deliveries/impact/ai-summary",
        headers=verifier_hdrs,
        json={"need_id": str(need.id)},
    )
    assert ai_default.status_code == 200
    ai_def_json = ai_default.json()
    assert ai_def_json["ai_generated"] is False
    assert ai_def_json["fallback_used"] is True
    assert ai_def_json["ai_enabled"] is False
    assert ai_def_json["publishable_without_review"] is False
    assert ai_def_json["verified_deliveries_count"] == 2
    assert "75" in ai_def_json["summary"]

    # Test MockAIProvider execution + privacy filtering (scrubs incidental phone/email from summary payload!)
    need.title = "Cyclone Ward 9 Help contact +919876543210 test@example.org"
    db_session.commit()
    mock_settings = Settings(
        environment="test",
        ai_enabled=True,
        ai_impact_summarization_enabled=True,
        ai_allow_mock_provider=True,
        ai_enabled_providers=["mock"],
    )
    mock_svc = ImpactSummarizationService(db_session, settings=mock_settings)
    mock_res = mock_svc.summarize_verified_impact(
        verifier_principal, ImpactAISummaryRequest(need_id=need.id)
    )
    assert mock_res.ai_generated is True
    assert mock_res.fallback_used is False
    assert mock_res.provider_id == "mock"
    assert mock_res.human_review_required is True
    assert mock_res.publishable_without_review is False
    assert len(mock_res.source_impact_record_ids) == 2
    assert any(
        "phone" in r or "email" in r for r in mock_res.privacy_redactions_applied
    )
