"""API integration tests for lifecycle endpoints."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.identity.contracts import (
    AuthenticatedPrincipal,
    RoleGrantDTO,
    ScopeContext,
)
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.lifecycle.domain.closure import (
    ClosureCheckResult,
    ClosureReadinessEvaluator,
)
from app.lifecycle.enums import (
    ActivityType,
    ClosureCheckType,
    ClosureReadinessStatus,
    OrganizationLifecycleState,
)
from app.lifecycle.repository import InMemoryLifecycleRepository
from app.lifecycle.service import LifecycleService
from app.main import create_app
from app.sessions.dependencies import require_active_account


def make_principal(
    role_code: RoleCode,
    scope_type: ScopeType,
    scope_id: uuid4 | None = None,
) -> AuthenticatedPrincipal:
    """Helper to build an AuthenticatedPrincipal."""
    user_id = uuid4()
    scope = ScopeContext(scope_type=scope_type, scope_id=scope_id)
    grant = RoleGrantDTO(
        grant_id=uuid4(),
        role_code=role_code,
        scope=scope,
        granted_at=datetime.now(UTC),
    )
    return AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(grant,),
        active_scope=scope,
        authenticated_at=datetime.now(UTC),
    )


class TestLifecycleApiEndpoints:
    """Test suite verifying lifecycle HTTP endpoints and authorization."""

    @pytest.fixture
    def test_context(self):
        """Create app, client, and test service."""
        repo = InMemoryLifecycleRepository()
        evaluator = ClosureReadinessEvaluator()
        service = LifecycleService(repository=repo, closure_evaluator=evaluator)

        app = create_app()
        from app.lifecycle.dependencies import get_lifecycle_service

        app.dependency_overrides[get_lifecycle_service] = lambda: service

        client = TestClient(app)
        return {
            "app": app,
            "client": client,
            "service": service,
            "repo": repo,
            "evaluator": evaluator,
        }

    def test_get_organization_lifecycle(self, test_context) -> None:
        """Authorized HQ Admin can view their organization lifecycle."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        service.ensure_organization_initialized(org_id)

        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)
        app.dependency_overrides[require_active_account] = lambda: hq_admin

        resp = client.get(f"/api/v1/lifecycle/organizations/{org_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["entity_id"] == str(org_id)
        assert data["current_state"] == "active"
        assert data["inactivity_summary"]["remaining_days"] == 180

    def test_activity_ingestion_updates_clock(self, test_context) -> None:
        """Ingesting qualifying activity updates clock."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        service.ensure_organization_initialized(org_id)

        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)
        app.dependency_overrides[require_active_account] = lambda: hq_admin

        payload = {
            "event_id": f"evt-{uuid4()}",
            "organization_id": str(org_id),
            "activity_type": ActivityType.ASSISTANCE_DELIVERY.value,
            "occurred_at": datetime.now(UTC).isoformat(),
            "source": "assistance_service",
        }

        resp = client.post("/api/v1/lifecycle/activity", json=payload)
        assert resp.status_code == 202
        data = resp.json()
        assert data["status"] == "recorded"
        assert data["clock_updated"] == "true"

    def test_standby_and_resumption_api(self, test_context) -> None:
        """Place organization into standby and resume via API."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        service.ensure_organization_initialized(org_id)

        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)
        app.dependency_overrides[require_active_account] = lambda: hq_admin

        # 1. Place standby
        sb_resp = client.post(
            f"/api/v1/lifecycle/organizations/{org_id}/standby",
            json={
                "duration_days": 30,
                "reason": "Operational pause for inventory audit",
            },
        )
        assert sb_resp.status_code == 200
        assert sb_resp.json()["status"] == "active"
        assert sb_resp.json()["approved_duration_days"] == 30

        # Check state is standby
        get_resp = client.get(f"/api/v1/lifecycle/organizations/{org_id}")
        assert get_resp.json()["current_state"] == "standby"

        # 2. Resume standby
        res_resp = client.post(
            f"/api/v1/lifecycle/organizations/{org_id}/standby/resume"
        )
        assert res_resp.status_code == 200
        assert res_resp.json()["current_state"] == "active"

    def test_branch_admin_authorization_boundaries_api(self, test_context) -> None:
        """Branch Admin cannot place another branch or the entire organization into standby."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        branch_1 = uuid4()
        branch_2 = uuid4()

        service.ensure_organization_initialized(org_id)
        service.ensure_branch_initialized(branch_1, org_id)
        service.ensure_branch_initialized(branch_2, org_id)

        # Principal is Branch Admin for Branch 1 ONLY
        b1_admin = make_principal(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, branch_1)
        app.dependency_overrides[require_active_account] = lambda: b1_admin

        # 1. Allowed for Branch 1
        resp_b1 = client.post(
            f"/api/v1/lifecycle/branches/{branch_1}/standby",
            json={"duration_days": 14, "reason": "Branch 1 local maintenance"},
        )
        assert resp_b1.status_code == 200

        # 2. Strictly FORBIDDEN for Branch 2 (403)
        resp_b2 = client.post(
            f"/api/v1/lifecycle/branches/{branch_2}/standby",
            json={"duration_days": 14, "reason": "Unauthorized attempt on branch 2"},
        )
        assert resp_b2.status_code == 403

        # 3. Strictly FORBIDDEN for entire Organization (403)
        resp_org = client.post(
            f"/api/v1/lifecycle/organizations/{org_id}/standby",
            json={"duration_days": 14, "reason": "Unauthorized attempt on org"},
        )
        assert resp_org.status_code == 403

    def test_standby_extension_review_requires_platform_admin(
        self, test_context
    ) -> None:
        """Standby extension review can only be performed by Platform Admin."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        service.ensure_organization_initialized(org_id)

        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)
        app.dependency_overrides[require_active_account] = lambda: hq_admin

        # Place standby
        client.post(
            f"/api/v1/lifecycle/organizations/{org_id}/standby",
            json={"duration_days": 30, "reason": "Pause"},
        )

        # Request extension
        ext_resp = client.post(
            f"/api/v1/lifecycle/standby/{org_id}/extension",
            json={"extension_days": 15, "reason": "Need more time"},
        )
        assert ext_resp.status_code == 200

        # Attempt review as HQ Admin -> 403 Forbidden!
        rev_forbidden = client.post(
            f"/api/v1/lifecycle/standby/{org_id}/review-extension",
            json={"approved": True, "review_notes": "Trying to self-approve"},
        )
        assert rev_forbidden.status_code == 403

        # Review as Platform Admin -> 200 OK!
        platform_admin = make_principal(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)
        app.dependency_overrides[require_active_account] = lambda: platform_admin

        rev_ok = client.post(
            f"/api/v1/lifecycle/standby/{org_id}/review-extension",
            json={"approved": True, "review_notes": "Approved by platform"},
        )
        assert rev_ok.status_code == 200
        assert rev_ok.json()["status"] == "extended"
        assert rev_ok.json()["approved_duration_days"] == 45

    def test_reactivation_api_workflow(self, test_context) -> None:
        """Submit reactivation, reverify, and approve via API."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        service.ensure_organization_initialized(
            org_id, initial_state=OrganizationLifecycleState.INACTIVE
        )

        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)
        app.dependency_overrides[require_active_account] = lambda: hq_admin

        # 1. Submit reactivation request
        submit_resp = client.post(
            "/api/v1/lifecycle/reactivations",
            json={
                "entity_id": str(org_id),
                "is_branch": False,
                "updated_information": {
                    "address": "Kolkata HQ",
                    "phone": "+919876543210",
                },
                "document_reference_ids": ["doc-1", "doc-2"],
            },
        )
        assert submit_resp.status_code == 201
        req_id = submit_resp.json()["request_id"]

        # Switch to Platform Admin
        platform_admin = make_principal(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)
        app.dependency_overrides[require_active_account] = lambda: platform_admin

        # 2. Complete reverification
        rev_resp = client.post(f"/api/v1/lifecycle/reactivations/{req_id}/reverify")
        assert rev_resp.status_code == 200
        assert rev_resp.json()["reverification_completed"] is True

        # 3. Platform Admin approves
        approve_resp = client.post(
            f"/api/v1/lifecycle/reactivations/{req_id}/review",
            json={"approved": True, "reason": "All checks passed."},
        )
        assert approve_resp.status_code == 200
        assert approve_resp.json()["status"] == "approved"

        # Check organization is active
        get_resp = client.get(f"/api/v1/lifecycle/organizations/{org_id}")
        assert get_resp.json()["current_state"] == "active"

    def test_branch_closure_readiness_and_completion_api(self, test_context) -> None:
        """Branch closure workflow via API enforcing fail-closed readiness."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_id = uuid4()
        branch_id = uuid4()
        service.ensure_organization_initialized(org_id)
        service.ensure_branch_initialized(branch_id, org_id)

        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)
        app.dependency_overrides[require_active_account] = lambda: hq_admin

        # 1. Request closure -> status becomes closure_pending
        req_resp = client.post(
            f"/api/v1/lifecycle/branches/{branch_id}/closure-request",
            json={"reason": "Branch consolidation"},
        )
        assert req_resp.status_code == 200
        assert req_resp.json()["status"] == "closure_pending"

        # 2. Check closure readiness
        # Closure checkers are not configured yet, so fail-closed returns is_closure_ready = False
        readiness_resp = client.get(
            f"/api/v1/lifecycle/branches/{branch_id}/closure-readiness"
        )
        assert readiness_resp.status_code == 200
        assert readiness_resp.json()["is_closure_ready"] is False
        assert len(readiness_resp.json()["blocking_reasons"]) > 0

        # Attempting to complete closure when readiness fails -> 409 Conflict!
        complete_blocked = client.post(
            f"/api/v1/lifecycle/branches/{branch_id}/closure-complete"
        )
        assert complete_blocked.status_code == 409

        # Now configure obligation checkers with 0 outstanding obligations
        class ClearChecker:
            def check_volunteers(self, eid, ib):
                return ClosureCheckResult(
                    check_type=ClosureCheckType.VOLUNTEERS,
                    status=ClosureReadinessStatus.READY,
                )

            def check_inventory(self, eid, ib):
                return ClosureCheckResult(
                    check_type=ClosureCheckType.INVENTORY,
                    status=ClosureReadinessStatus.READY,
                )

            def check_assistance(self, eid, ib):
                return ClosureCheckResult(
                    check_type=ClosureCheckType.ASSISTANCE,
                    status=ClosureReadinessStatus.READY,
                )

        checker = ClearChecker()
        service.closure_evaluator = ClosureReadinessEvaluator(
            volunteer_checker=checker,
            inventory_checker=checker,
            assistance_checker=checker,
        )

        # 3. Check readiness again -> now True!
        readiness_clear = client.get(
            f"/api/v1/lifecycle/branches/{branch_id}/closure-readiness"
        )
        assert readiness_clear.json()["is_closure_ready"] is True

        # 4. Complete closure -> 200 OK, branch status becomes closed!
        complete_ok = client.post(
            f"/api/v1/lifecycle/branches/{branch_id}/closure-complete"
        )
        assert complete_ok.status_code == 200
        assert complete_ok.json()["status"] == "closed"

    def test_platform_admin_overview_api(self, test_context) -> None:
        """Platform Admin overview dashboard endpoint."""
        client = test_context["client"]
        app = test_context["app"]
        service = test_context["service"]

        org_1 = uuid4()
        org_2 = uuid4()
        service.ensure_organization_initialized(
            org_1, OrganizationLifecycleState.ACTIVE
        )
        service.ensure_organization_initialized(
            org_2, OrganizationLifecycleState.STANDBY
        )

        # HQ Admin gets 403
        hq_admin = make_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_1)
        app.dependency_overrides[require_active_account] = lambda: hq_admin
        resp_forbidden = client.get("/api/v1/lifecycle/admin/overview")
        assert resp_forbidden.status_code == 403

        # Platform Admin gets 200
        platform_admin = make_principal(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)
        app.dependency_overrides[require_active_account] = lambda: platform_admin
        resp_ok = client.get("/api/v1/lifecycle/admin/overview")
        assert resp_ok.status_code == 200
        data = resp_ok.json()
        assert data["total_active_organizations"] >= 1
        assert data["total_standby_organizations"] >= 1
