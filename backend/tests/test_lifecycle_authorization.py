"""Unit tests for lifecycle role-scope authorization boundaries and access guards."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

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
from app.lifecycle.authorization import (
    assert_can_manage_closure,
    assert_can_manage_standby,
    assert_can_review_reactivation,
    assert_can_review_standby_extension,
    assert_can_view_lifecycle,
    can_manage_closure,
    can_manage_standby,
    can_request_reactivation,
    can_review_reactivation,
    can_review_standby_extension,
    can_view_lifecycle,
)
from app.lifecycle.exceptions import UnauthorizedLifecycleActionError


def build_principal(
    role_code: RoleCode,
    scope_type: ScopeType,
    scope_id: uuid4 | None = None,
) -> AuthenticatedPrincipal:
    """Helper to construct an AuthenticatedPrincipal with given role and scope."""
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


class TestLifecycleAuthorizationBoundaries:
    """Test suite verifying cross-organization and cross-branch authorization isolation."""

    def test_platform_admin_global_access(self) -> None:
        """Platform Admin can view, initiate, and review across all entities."""
        admin = build_principal(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM)
        org_id = uuid4()
        branch_id = uuid4()

        assert can_view_lifecycle(admin, org_id) is True
        assert can_view_lifecycle(admin, org_id, branch_id) is True
        assert can_manage_standby(admin, org_id) is True
        assert can_manage_standby(admin, org_id, branch_id) is True
        assert can_review_standby_extension(admin) is True
        assert can_review_reactivation(admin) is True
        assert can_manage_closure(admin, org_id, branch_id) is True

    def test_hq_admin_scoped_access(self) -> None:
        """HQ Admin can manage within their organization but cannot review platform actions."""
        org_a = uuid4()
        org_b = uuid4()
        branch_a = uuid4()

        hq_admin = build_principal(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_a)

        # Authorized for Org A and its branches
        assert can_view_lifecycle(hq_admin, org_a) is True
        assert can_view_lifecycle(hq_admin, org_a, branch_a) is True
        assert can_manage_standby(hq_admin, org_a) is True
        assert can_manage_standby(hq_admin, org_a, branch_a) is True
        assert can_request_reactivation(hq_admin, org_a) is True
        assert can_manage_closure(hq_admin, org_a, branch_a) is True

        # Denied platform-admin only reviews
        assert can_review_standby_extension(hq_admin) is False
        assert can_review_reactivation(hq_admin) is False
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_review_standby_extension(hq_admin)
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_review_reactivation(hq_admin)

        # Denied cross-organization access for Org B
        assert can_view_lifecycle(hq_admin, org_b) is False
        assert can_manage_standby(hq_admin, org_b) is False
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_view_lifecycle(hq_admin, org_b)
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_manage_standby(hq_admin, org_b)

    def test_branch_admin_strict_isolation(self) -> None:
        """Branch Admin can manage only their own branch, never other branches or entire org."""
        org_id = uuid4()
        branch_1 = uuid4()
        branch_2 = uuid4()

        branch_admin = build_principal(
            RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, branch_1
        )

        # Authorized for Branch 1
        assert can_view_lifecycle(branch_admin, org_id, branch_1) is True
        assert can_manage_standby(branch_admin, org_id, branch_1) is True
        assert can_request_reactivation(branch_admin, org_id, branch_1) is True

        # STRICTLY DENIED for Branch 2 (cross-branch leakage prevention)
        assert can_view_lifecycle(branch_admin, org_id, branch_2) is False
        assert can_manage_standby(branch_admin, org_id, branch_2) is False
        assert can_request_reactivation(branch_admin, org_id, branch_2) is False
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_view_lifecycle(branch_admin, org_id, branch_2)
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_manage_standby(branch_admin, org_id, branch_2)

        # STRICTLY DENIED for entire organization / HQ
        assert can_view_lifecycle(branch_admin, org_id) is False
        assert can_manage_standby(branch_admin, org_id) is False
        assert can_manage_closure(branch_admin, org_id) is False
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_manage_standby(branch_admin, org_id)
        with pytest.raises(UnauthorizedLifecycleActionError):
            assert_can_manage_closure(branch_admin, org_id)
