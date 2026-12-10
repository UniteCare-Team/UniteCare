"""MT-07 Increment 1 tests: Multi-NGO Contribution Lifecycle, Over-Allocation Protection,
Consolidated Coverage Summary, Modification/Cancellation, Audit Trail, and Migration 0023.
"""

from __future__ import annotations

import importlib
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.identity import (
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeContext,
    ScopeType,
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


def _create_org_with_admin(
    session: Session,
    settings: Settings,
    name: str,
    email: str,
    *,
    role: RoleCode = RoleCode.NGO_HQ_ADMIN,
) -> tuple[Organization, OrganizationBranch, dict[str, str]]:
    org = Organization(
        name=name,
        display_name=name,
        slug=f"org-{uuid4().hex[:8]}",
        registration_number=f"REG-{uuid4().hex[:8].upper()}",
        category=OrganizationCategory.DISASTER_RELIEF.value,
        status=OrganizationStatus.ACTIVE.value,
        verification_status=VerificationStatus.VERIFIED.value,
        contact_email=email,
        contact_phone=f"+9198{uuid4().int % 10**8:08d}",
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
    )
    session.add(org)
    session.flush()

    branch = OrganizationBranch(
        organization_id=org.id,
        name=f"{name} HQ",
        branch_code=f"HQ-{uuid4().hex[:4].upper()}",
        is_headquarters=True,
        city="Kolkata",
        state_province="West Bengal",
        country_code="IN",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    session.add(branch)
    session.flush()

    identity = IdentityService(session)
    user, ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=email,
        full_name=f"{name} Admin",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=role,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    session.commit()

    token = _issue_bearer(
        session,
        settings,
        user,
        ident,
        active_scope=ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org.id),
    )
    return org, branch, {"Authorization": f"Bearer {token}"}


def test_migration_0023_upgrade_downgrade_reupgrade(tmp_path) -> None:
    """Migration 0023 cleanly adds and removes cancelled collaboration support."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(ALEMBIC_INI_PATH.parent / "migrations"))
    script = ScriptDirectory.from_config(cfg)
    assert len(script.get_heads()) == 1
    assert script.get_revision("0023_mt07_multi_ngo_contribution_lifecycle") is not None

    mod = importlib.import_module(
        "migrations.versions.0023_mt07_multi_ngo_contribution_lifecycle"
    )
    assert mod.down_revision == "0022_ai_cluster_context_verification"

    engine = create_engine(f"sqlite:///{tmp_path / 'mig0023.db'}")
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql(
                """
                CREATE TABLE users (
                    id VARCHAR(36) PRIMARY KEY
                )
                """
            )
            conn.exec_driver_sql(
                """
                CREATE TABLE need_collaborations (
                    id VARCHAR(36) PRIMARY KEY,
                    need_id VARCHAR(36) NOT NULL,
                    organization_id VARCHAR(36) NOT NULL,
                    status VARCHAR(32) NOT NULL DEFAULT 'requested',
                    CONSTRAINT need_collaborations_status_valid CHECK (
                        status IN ('requested', 'accepted', 'in_progress', 'completed', 'declined', 'withdrawn')
                    )
                )
                """
            )
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()

        cols = {c["name"] for c in inspect(engine).get_columns("need_collaborations")}
        assert {"cancelled_at", "cancelled_by_user_id", "cancellation_reason"} <= cols

        with engine.begin() as conn:
            conn.exec_driver_sql(
                "INSERT INTO need_collaborations (id, need_id, organization_id, status) "
                "VALUES ('c1', 'n1', 'o1', 'cancelled')"
            )
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.downgrade()

        cols_down = {
            c["name"] for c in inspect(engine).get_columns("need_collaborations")
        }
        assert "cancelled_at" not in cols_down
        assert "cancellation_reason" not in cols_down
        with engine.connect() as conn:
            status_val = conn.exec_driver_sql(
                "SELECT status FROM need_collaborations WHERE id = 'c1'"
            ).scalar_one()
            assert status_val == "withdrawn"

        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
        cols_reup = {
            c["name"] for c in inspect(engine).get_columns("need_collaborations")
        }
        assert {
            "cancelled_at",
            "cancelled_by_user_id",
            "cancellation_reason",
        } <= cols_reup
    finally:
        engine.dispose()


def test_multi_ngo_contributions_overallocation_modification_cancellation_and_audit(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
) -> None:
    _, _, org_a_hdrs = _create_org_with_admin(
        db_session, test_settings, "Originating Relief A", "orga@unitecare.org"
    )
    _, branch_b, org_b_hdrs = _create_org_with_admin(
        db_session, test_settings, "Partner Relief B", "orgb@unitecare.org"
    )
    _, branch_c, org_c_hdrs = _create_org_with_admin(
        db_session, test_settings, "Partner Relief C", "orgc@unitecare.org"
    )

    # 1. Org A posts a verified public-pool need requiring 100 Blankets & 50 Water Filters
    need_res = client.post(
        "/api/v1/needs",
        headers=org_a_hdrs,
        json={
            "title": "Sundarban Cyclone Shelter Supplies",
            "description": "Emergency blankets and portable water filters for 100 displaced households.",
            "category": "disaster_relief",
            "urgency": "high",
            "locality": "Gosaba",
            "city": "South 24 Parganas",
            "state_province": "West Bengal",
            "required_resources": [
                {"name": "Blankets", "quantity": 100, "unit": "units"},
                {"name": "Water Filters", "quantity": 50, "unit": "units"},
            ],
        },
    )
    assert need_res.status_code == 201, need_res.text
    need_id = need_res.json()["id"]

    # 2. Duplicate resource entries in one proposal are rejected with 400
    dup_res = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=org_b_hdrs,
        json={
            "proposed_contribution": "Delivering blankets in two batches.",
            "contributed_resources": [
                {"name": "Blankets", "quantity": 20, "unit": "units"},
                {"name": "blankets", "quantity": 10, "unit": "UNITS"},
            ],
        },
    )
    assert dup_res.status_code == 400

    # 3. Direct over-allocation on initial proposal (> 100 Blankets) is rejected with 409
    over_req = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=org_b_hdrs,
        json={
            "proposed_contribution": "Excessive blanket proposal.",
            "contributed_resources": [
                {"name": "Blankets", "quantity": 120, "unit": "units"},
            ],
        },
    )
    assert over_req.status_code == 409

    # 4. Org B and Org C both propose 60 Blankets (pending proposals are NOT confirmed commitments!)
    req_b = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=org_b_hdrs,
        json={
            "branch_id": str(branch_b.id),
            "proposed_contribution": "Org B will supply 60 blankets and 30 water filters.",
            "contributed_resources": [
                {"name": "Blankets", "quantity": 60, "unit": "units"},
                {"name": "Water Filters", "quantity": 30, "unit": "units"},
            ],
        },
    )
    assert req_b.status_code == 201, req_b.text
    collab_b_id = req_b.json()["id"]

    req_c = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=org_c_hdrs,
        json={
            "branch_id": str(branch_c.id),
            "proposed_contribution": "Org C will supply 60 blankets.",
            "contributed_resources": [
                {"name": "Blankets", "quantity": 60, "unit": "units"},
            ],
        },
    )
    assert req_c.status_code == 201, req_c.text
    collab_c_id = req_c.json()["id"]

    # Proposed contributions must NOT count as committed_quantity yet!
    detail_pending = client.get(f"/api/v1/needs/{need_id}", headers=org_a_hdrs).json()
    cov_pending = {
        r["name"]: r
        for r in detail_pending["contribution_summary"]["resource_coverage"]
    }
    assert detail_pending["contribution_summary"]["requested_count"] == 2
    assert cov_pending["Blankets"]["committed_quantity"] == 0
    assert cov_pending["Blankets"]["pending_requested_quantity"] == 120
    assert cov_pending["Blankets"]["remaining_quantity"] == 100

    # 5. Org A approves Org B (60 Blankets committed, 40 remaining)
    app_b = client.post(
        f"/api/v1/needs/{need_id}/collaborations/{collab_b_id}/review",
        headers=org_a_hdrs,
        json={"decision": "approve", "decision_reason": "Approved Org B batch"},
    )
    assert app_b.status_code == 200, app_b.text
    assert app_b.json()["status"] == "accepted"

    # Approving Org C's 60 Blankets now fails with 409 because only 40 Blankets remain uncovered!
    over_app_c = client.post(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}/review",
        headers=org_a_hdrs,
        json={"decision": "approve", "decision_reason": "Would exceed 100"},
    )
    assert over_app_c.status_code == 409

    # 6. Org C modifies its pending proposal down to 40 Blankets + 20 Water Filters, then Org A approves!
    # Cross-org modification attempt by Org B must fail with 403
    unauth_mod = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}",
        headers=org_b_hdrs,
        json={"proposed_contribution": "Hijacked edit"},
    )
    assert unauth_mod.status_code == 403

    mod_c = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}",
        headers=org_c_hdrs,
        json={
            "proposed_contribution": "Adjusted to 40 blankets and 20 water filters.",
            "contributed_resources": [
                {"name": "Blankets", "quantity": 40, "unit": "units"},
                {"name": "Water Filters", "quantity": 20, "unit": "units"},
            ],
            "reason": "Aligned to remaining uncovered need gap",
        },
    )
    assert mod_c.status_code == 200, mod_c.text

    app_c = client.post(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}/review",
        headers=org_a_hdrs,
        json={"decision": "approve", "decision_reason": "Covers remaining gap"},
    )
    assert app_c.status_code == 200

    # Consolidated coverage now shows 100/100 Blankets and 50/50 Water Filters committed!
    detail_full = client.get(f"/api/v1/needs/{need_id}", headers=org_a_hdrs).json()
    cov_full = {
        r["name"]: r for r in detail_full["contribution_summary"]["resource_coverage"]
    }
    assert cov_full["Blankets"]["committed_quantity"] == 100
    assert cov_full["Blankets"]["remaining_quantity"] == 0
    assert cov_full["Water Filters"]["committed_quantity"] == 50
    assert cov_full["Water Filters"]["remaining_quantity"] == 0

    # 7. Org B completes its partial contribution (60 Blankets, 30 Filters):
    # Because 40 Blankets + 20 Filters remain in Org C's accepted state, Need stays in_progress (NOT fulfilled)!
    comp_b = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_b_id}",
        headers=org_b_hdrs,
        json={"status": "completed", "progress_notes": "Batch 1 handed over"},
    )
    assert comp_b.status_code == 200
    detail_mid = client.get(f"/api/v1/needs/{need_id}", headers=org_a_hdrs).json()
    assert detail_mid["status"] == "in_progress"

    # 8. Org C starts work, then cancels with reason (must require >= 5 chars)
    bad_cancel = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}",
        headers=org_c_hdrs,
        json={"status": "cancelled", "reason": "no"},
    )
    assert bad_cancel.status_code == 400

    start_c = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}",
        headers=org_c_hdrs,
        json={"status": "in_progress"},
    )
    assert start_c.status_code == 200
    assert (
        client.get(f"/api/v1/needs/{need_id}", headers=org_a_hdrs).json()["status"]
        == "in_progress"
    )

    cancel_c = client.patch(
        f"/api/v1/needs/{need_id}/collaborations/{collab_c_id}",
        headers=org_c_hdrs,
        json={
            "status": "cancelled",
            "reason": "Logistics vehicle damaged in floodwaters",
        },
    )
    assert cancel_c.status_code == 200, cancel_c.text
    assert cancel_c.json()["status"] == "cancelled"
    assert (
        cancel_c.json()["cancellation_reason"]
        == "Logistics vehicle damaged in floodwaters"
    )

    # Need is NOT falsely fulfilled (only 60/100 Blankets completed); remaining 40 Blankets reopened!
    detail_after_cancel = client.get(
        f"/api/v1/needs/{need_id}", headers=org_a_hdrs
    ).json()
    assert detail_after_cancel["status"] == "partially_committed"
    cov_after = {
        r["name"]: r
        for r in detail_after_cancel["contribution_summary"]["resource_coverage"]
    }
    assert cov_after["Blankets"]["committed_quantity"] == 60
    assert cov_after["Blankets"]["remaining_quantity"] == 40

    # 9. Org C can submit a new replacement proposal for the remaining 40 Blankets + 20 Filters and complete it
    re_req_c = client.post(
        f"/api/v1/needs/{need_id}/collaborations",
        headers=org_c_hdrs,
        json={
            "branch_id": str(branch_c.id),
            "proposed_contribution": "Replacement boat transport for 40 blankets and 20 filters.",
            "contributed_resources": [
                {"name": "Blankets", "quantity": 40, "unit": "units"},
                {"name": "Water Filters", "quantity": 20, "unit": "units"},
            ],
        },
    )
    assert re_req_c.status_code == 201, re_req_c.text
    re_c_id = re_req_c.json()["id"]
    assert (
        client.post(
            f"/api/v1/needs/{need_id}/collaborations/{re_c_id}/review",
            headers=org_a_hdrs,
            json={"decision": "approve"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/needs/{need_id}/collaborations/{re_c_id}",
            headers=org_c_hdrs,
            json={"status": "completed"},
        ).status_code
        == 200
    )

    # Now all 100 Blankets and 50 Water Filters are completed -> Need transitions to FULFILLED!
    final_detail = client.get(f"/api/v1/needs/{need_id}", headers=org_a_hdrs).json()
    assert final_detail["status"] == "fulfilled"

    # 10. Audit log contains complete immutable sequence of contribution transitions
    audit = client.get(f"/api/v1/needs/{need_id}/audit", headers=org_a_hdrs).json()
    actions = [item["action"] for item in audit["items"]]
    assert "collaboration.requested" in actions
    assert "collaboration.approved" in actions
    assert "collaboration.modified" in actions
    assert "collaboration.started" in actions
    assert "collaboration.cancelled" in actions
    assert "collaboration.completed" in actions
    assert "need.completed" in actions
