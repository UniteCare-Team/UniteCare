"""Tests for Organization and Branch authorization, tenant isolation, and role boundaries (WP6-A)."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.identity.contracts import AuthenticatedPrincipal, RoleGrantDTO, ScopeContext
from app.identity.enums import (
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    RoleCode,
    ScopeType,
)
from app.organizations.authorization import (
    OrganizationAccessPolicy,
    enforce_branch_create,
    enforce_branch_read,
    enforce_branch_status_update,
    enforce_branch_update,
    enforce_organization_read,
    enforce_organization_update,
)
from app.organizations.exceptions import (
    BranchAccessDeniedError,
    OrganizationAccessDeniedError,
    RestrictedAccountMutationError,
)
from app.organizations.models import OrganizationBranch


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _build_principal(
    role_grants: list[tuple[RoleCode, ScopeType, UUID | None]],
    status: AccountStatus = AccountStatus.ACTIVE,
) -> AuthenticatedPrincipal:
    """Helper to construct an AuthenticatedPrincipal with arbitrary role grants."""
    user_id = uuid4()
    grants = []
    for role_code, scope_type, scope_id in role_grants:
        grants.append(
            RoleGrantDTO(
                grant_id=uuid4(),
                role_code=role_code,
                scope=ScopeContext(scope_type=scope_type, scope_id=scope_id),
                granted_at=_utcnow(),
            )
        )
    return AuthenticatedPrincipal(
        user_id=user_id,
        status=status,
        auth_method=AuthMethod.SESSION,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
        verified_identifier_id=uuid4(),
        verified_identifier_type=None,
        grants=tuple(grants),
        active_scope=None,
        authenticated_at=_utcnow(),
    )


def test_platform_admin_has_universal_access() -> None:
    """Platform Admin holds platform-wide access to all organizations and branches."""
    platform_admin = _build_principal(
        [(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)]
    )
    target_org_id = uuid4()
    target_branch = OrganizationBranch(
        id=uuid4(), organization_id=target_org_id, name="Test", branch_code="B1"
    )

    assert OrganizationAccessPolicy.is_platform_admin(platform_admin) is True
    assert (
        OrganizationAccessPolicy.can_read_organization(platform_admin, target_org_id)
        is True
    )
    assert (
        OrganizationAccessPolicy.can_update_organization(platform_admin, target_org_id)
        is True
    )
    assert (
        OrganizationAccessPolicy.can_manage_branches(platform_admin, target_org_id)
        is True
    )
    assert (
        OrganizationAccessPolicy.can_read_branch(platform_admin, target_branch) is True
    )
    assert (
        OrganizationAccessPolicy.can_update_branch(platform_admin, target_branch)
        is True
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(platform_admin, target_branch)
        is True
    )

    # Enforcement functions should pass without raising
    enforce_organization_read(platform_admin, target_org_id)
    enforce_organization_update(platform_admin, target_org_id)
    enforce_branch_create(platform_admin, target_org_id)
    enforce_branch_read(platform_admin, target_branch)
    enforce_branch_update(platform_admin, target_branch)
    enforce_branch_status_update(platform_admin, target_branch)


def test_ngo_hq_admin_tenant_isolation() -> None:
    """NGO HQ Admin can manage own organization, but is denied access to other organizations."""
    my_org_id = uuid4()
    other_org_id = uuid4()

    ngo_admin = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, my_org_id)]
    )

    my_branch = OrganizationBranch(
        id=uuid4(), organization_id=my_org_id, name="Own Branch", branch_code="B-OWN"
    )
    other_branch = OrganizationBranch(
        id=uuid4(),
        organization_id=other_org_id,
        name="Other Branch",
        branch_code="B-OTHER",
    )

    # Own organization access is permitted
    assert OrganizationAccessPolicy.can_read_organization(ngo_admin, my_org_id) is True
    assert (
        OrganizationAccessPolicy.can_update_organization(ngo_admin, my_org_id) is True
    )
    assert OrganizationAccessPolicy.can_manage_branches(ngo_admin, my_org_id) is True
    assert OrganizationAccessPolicy.can_read_branch(ngo_admin, my_branch) is True
    assert OrganizationAccessPolicy.can_update_branch(ngo_admin, my_branch) is True
    assert (
        OrganizationAccessPolicy.can_change_branch_status(ngo_admin, my_branch) is True
    )

    # Other organization access is strictly denied (Tenant Isolation)
    assert (
        OrganizationAccessPolicy.can_read_organization(ngo_admin, other_org_id) is False
    )
    assert (
        OrganizationAccessPolicy.can_update_organization(ngo_admin, other_org_id)
        is False
    )
    assert (
        OrganizationAccessPolicy.can_manage_branches(ngo_admin, other_org_id) is False
    )
    assert OrganizationAccessPolicy.can_read_branch(ngo_admin, other_branch) is False
    assert OrganizationAccessPolicy.can_update_branch(ngo_admin, other_branch) is False
    assert (
        OrganizationAccessPolicy.can_change_branch_status(ngo_admin, other_branch)
        is False
    )

    with pytest.raises(OrganizationAccessDeniedError):
        enforce_organization_read(ngo_admin, other_org_id)

    with pytest.raises(OrganizationAccessDeniedError):
        enforce_organization_update(ngo_admin, other_org_id)

    with pytest.raises(OrganizationAccessDeniedError):
        enforce_branch_create(ngo_admin, other_org_id)

    with pytest.raises(BranchAccessDeniedError):
        enforce_branch_read(ngo_admin, other_branch)

    with pytest.raises(BranchAccessDeniedError):
        enforce_branch_update(ngo_admin, other_branch)


def test_branch_admin_scope_enforcement() -> None:
    """Branch Admin can access assigned branch and read parent org, but cannot manage other branches or org profile."""
    parent_org_id = uuid4()
    my_branch_id = uuid4()
    other_branch_id = uuid4()

    branch_admin = _build_principal(
        [(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, my_branch_id)]
    )

    my_branch = OrganizationBranch(
        id=my_branch_id,
        organization_id=parent_org_id,
        name="My Branch",
        branch_code="B-MY",
    )
    other_branch = OrganizationBranch(
        id=other_branch_id,
        organization_id=parent_org_id,
        name="Sibling Branch",
        branch_code="B-SIB",
    )

    # Branch admin can read parent org when parent_org_id is provided in known parents
    assert (
        OrganizationAccessPolicy.can_read_organization(
            branch_admin, parent_org_id, branch_parent_org_ids={parent_org_id}
        )
        is True
    )

    # Branch admin CANNOT update organization profile
    assert (
        OrganizationAccessPolicy.can_update_organization(branch_admin, parent_org_id)
        is False
    )
    with pytest.raises(OrganizationAccessDeniedError):
        enforce_organization_update(branch_admin, parent_org_id)

    # Branch admin CANNOT create new branches
    assert (
        OrganizationAccessPolicy.can_manage_branches(branch_admin, parent_org_id)
        is False
    )
    with pytest.raises(OrganizationAccessDeniedError):
        enforce_branch_create(branch_admin, parent_org_id)

    # Branch admin CAN read, update, and change status of assigned branch
    assert OrganizationAccessPolicy.can_read_branch(branch_admin, my_branch) is True
    assert OrganizationAccessPolicy.can_update_branch(branch_admin, my_branch) is True
    assert (
        OrganizationAccessPolicy.can_change_branch_status(branch_admin, my_branch)
        is True
    )

    # Branch admin CANNOT read or update sibling or foreign branches
    assert OrganizationAccessPolicy.can_read_branch(branch_admin, other_branch) is False
    assert (
        OrganizationAccessPolicy.can_update_branch(branch_admin, other_branch) is False
    )
    with pytest.raises(BranchAccessDeniedError):
        enforce_branch_read(branch_admin, other_branch)
    with pytest.raises(BranchAccessDeniedError):
        enforce_branch_update(branch_admin, other_branch)


def test_restricted_account_mutations_blocked() -> None:
    """Accounts with status=RESTRICTED can read data but are strictly blocked from mutations."""
    my_org_id = uuid4()
    restricted_admin = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, my_org_id)],
        status=AccountStatus.RESTRICTED,
    )
    my_branch = OrganizationBranch(
        id=uuid4(), organization_id=my_org_id, name="Branch", branch_code="B1"
    )

    # Read access is permitted for compliance review / self-service remediation
    assert (
        OrganizationAccessPolicy.can_read_organization(restricted_admin, my_org_id)
        is True
    )
    assert OrganizationAccessPolicy.can_read_branch(restricted_admin, my_branch) is True

    # All mutations are blocked
    assert (
        OrganizationAccessPolicy.can_update_organization(restricted_admin, my_org_id)
        is False
    )
    assert (
        OrganizationAccessPolicy.can_manage_branches(restricted_admin, my_org_id)
        is False
    )
    assert (
        OrganizationAccessPolicy.can_update_branch(restricted_admin, my_branch) is False
    )

    with pytest.raises(RestrictedAccountMutationError):
        enforce_organization_update(restricted_admin, my_org_id)

    with pytest.raises(RestrictedAccountMutationError):
        enforce_branch_create(restricted_admin, my_org_id)

    with pytest.raises(RestrictedAccountMutationError):
        enforce_branch_update(restricted_admin, my_branch)

    with pytest.raises(RestrictedAccountMutationError):
        enforce_branch_status_update(restricted_admin, my_branch)


def test_volunteer_user_has_no_organization_admin_privileges() -> None:
    """Non-admin roles like Volunteer or Field Reporter have zero organizational admin access."""
    volunteer = _build_principal([(RoleCode.VOLUNTEER, ScopeType.PLATFORM, None)])
    org_id = uuid4()
    branch = OrganizationBranch(
        id=uuid4(), organization_id=org_id, name="Branch", branch_code="B1"
    )

    assert OrganizationAccessPolicy.can_read_organization(volunteer, org_id) is False
    assert OrganizationAccessPolicy.can_update_organization(volunteer, org_id) is False
    assert OrganizationAccessPolicy.can_manage_branches(volunteer, org_id) is False
    assert OrganizationAccessPolicy.can_read_branch(volunteer, branch) is False
    assert OrganizationAccessPolicy.can_update_branch(volunteer, branch) is False

    with pytest.raises(OrganizationAccessDeniedError):
        enforce_organization_read(volunteer, org_id)


def test_legal_profile_access_policy() -> None:
    """Only Platform Admin and organization HQ Admins/Owners can access sensitive legal/tax profiles."""
    my_org_id = uuid4()
    other_org_id = uuid4()

    platform_admin = _build_principal(
        [(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)]
    )
    ngo_owner = _build_principal(
        [(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION, my_org_id)]
    )
    ngo_hq_admin = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, my_org_id)]
    )
    branch_admin = _build_principal(
        [(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, uuid4())]
    )
    volunteer_org = _build_principal(
        [(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, my_org_id)]
    )
    volunteer_branch = _build_principal(
        [(RoleCode.VOLUNTEER, ScopeType.BRANCH, uuid4())]
    )

    assert (
        OrganizationAccessPolicy.can_access_legal_profile(platform_admin, my_org_id)
        is True
    )
    assert (
        OrganizationAccessPolicy.can_access_legal_profile(ngo_owner, my_org_id) is True
    )
    assert (
        OrganizationAccessPolicy.can_access_legal_profile(ngo_hq_admin, my_org_id)
        is True
    )
    assert (
        OrganizationAccessPolicy.can_access_legal_profile(ngo_hq_admin, other_org_id)
        is False
    )

    assert (
        OrganizationAccessPolicy.can_access_legal_profile(branch_admin, my_org_id)
        is False
    )
    assert (
        OrganizationAccessPolicy.can_access_legal_profile(volunteer_org, my_org_id)
        is False
    )
    assert (
        OrganizationAccessPolicy.can_access_legal_profile(volunteer_branch, my_org_id)
        is False
    )


def test_branch_structural_management_policy() -> None:
    """Branch admins are prohibited from altering structural fields like branch_code or is_headquarters."""
    org_id = uuid4()
    branch_id = uuid4()

    platform_admin = _build_principal(
        [(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)]
    )
    ngo_hq_admin = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)]
    )
    branch_admin = _build_principal(
        [(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, branch_id)]
    )
    restricted_hq = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)],
        status=AccountStatus.RESTRICTED,
    )

    assert (
        OrganizationAccessPolicy.can_manage_branch_structural_fields(
            platform_admin, org_id
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_manage_branch_structural_fields(
            ngo_hq_admin, org_id
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_manage_branch_structural_fields(
            branch_admin, org_id
        )
        is False
    )
    assert (
        OrganizationAccessPolicy.can_manage_branch_structural_fields(
            restricted_hq, org_id
        )
        is False
    )


def test_can_change_branch_status_transition_matrix() -> None:
    """Validate fine-grained status transition matrix across roles and lifecycle boundaries."""
    from app.organizations.enums import BranchOperationalStatus

    org_id = uuid4()
    other_org_id = uuid4()
    b_assigned_id = uuid4()
    b_sibling_id = uuid4()

    branch_active = OrganizationBranch(
        id=b_assigned_id,
        organization_id=org_id,
        name="Assigned Active",
        branch_code="BR-ACT",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    branch_standby = OrganizationBranch(
        id=b_assigned_id,
        organization_id=org_id,
        name="Assigned Standby",
        branch_code="BR-SBY",
        operational_status=BranchOperationalStatus.STANDBY.value,
    )
    branch_sibling = OrganizationBranch(
        id=b_sibling_id,
        organization_id=org_id,
        name="Sibling Active",
        branch_code="BR-SIB",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )
    branch_other_org = OrganizationBranch(
        id=uuid4(),
        organization_id=other_org_id,
        name="Other Org Branch",
        branch_code="BR-OTH",
        operational_status=BranchOperationalStatus.ACTIVE.value,
    )

    platform_admin = _build_principal(
        [(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)]
    )
    ngo_hq_admin = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)]
    )
    branch_admin = _build_principal(
        [(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b_assigned_id)]
    )
    restricted_hq = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)],
        status=AccountStatus.RESTRICTED,
    )
    volunteer = _build_principal([(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org_id)])

    # 1. Branch Admin: only active -> standby on assigned branch is permitted
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            branch_admin, branch_active, BranchOperationalStatus.STANDBY
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            branch_admin, branch_standby, BranchOperationalStatus.STANDBY
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            branch_admin, branch_standby, BranchOperationalStatus.ACTIVE
        )
        is False
    )  # Cannot reactivate
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            branch_admin, branch_active, BranchOperationalStatus.TEMPORARILY_CLOSED
        )
        is False
    )  # Cannot close
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            branch_admin, branch_active, BranchOperationalStatus.INACTIVE
        )
        is False
    )  # Cannot deactivate
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            branch_admin, branch_sibling, BranchOperationalStatus.STANDBY
        )
        is False
    )  # Sibling branch blocked

    # 2. NGO HQ Admin: can manage active, standby, temp_closed; inactive reserved for WP6-D
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            ngo_hq_admin, branch_active, BranchOperationalStatus.STANDBY
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            ngo_hq_admin, branch_standby, BranchOperationalStatus.ACTIVE
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            ngo_hq_admin, branch_active, BranchOperationalStatus.TEMPORARILY_CLOSED
        )
        is True
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            ngo_hq_admin, branch_active, BranchOperationalStatus.INACTIVE
        )
        is False
    )  # Inactive requires WP6-D / platform admin
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            ngo_hq_admin, branch_other_org, BranchOperationalStatus.STANDBY
        )
        is False
    )  # Cross-org blocked

    # 3. Platform Admin: full authority
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            platform_admin, branch_active, BranchOperationalStatus.INACTIVE
        )
        is True
    )

    # 4. Restricted & Volunteer: strictly False
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            restricted_hq, branch_active, BranchOperationalStatus.STANDBY
        )
        is False
    )
    assert (
        OrganizationAccessPolicy.can_change_branch_status(
            volunteer, branch_active, BranchOperationalStatus.STANDBY
        )
        is False
    )


def test_get_allowed_branch_ids_for_organization() -> None:
    """Verify branch directory permission resolution and database filtering scope."""
    org_id = uuid4()
    other_org_id = uuid4()
    b1_id = uuid4()
    b2_id = uuid4()
    other_b_id = uuid4()

    branch_map = {
        b1_id: org_id,
        b2_id: org_id,
        other_b_id: other_org_id,
    }

    platform_admin = _build_principal(
        [(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM, None)]
    )
    ngo_hq_admin = _build_principal(
        [(RoleCode.NGO_HQ_ADMIN, ScopeType.ORGANIZATION, org_id)]
    )
    branch_admin_single = _build_principal(
        [(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b1_id)]
    )
    branch_admin_multi = _build_principal(
        [
            (RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b1_id),
            (RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, b2_id),
        ]
    )
    branch_admin_other_org = _build_principal(
        [(RoleCode.BRANCH_ADMIN, ScopeType.BRANCH, other_b_id)]
    )
    volunteer = _build_principal([(RoleCode.VOLUNTEER, ScopeType.ORGANIZATION, org_id)])

    # Platform Admin: authorized for all branches
    auth, allowed = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
        platform_admin, org_id, branch_map
    )
    assert auth is True
    assert allowed is None

    # HQ Admin: authorized for all branches in org
    auth, allowed = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
        ngo_hq_admin, org_id, branch_map
    )
    assert auth is True
    assert allowed is None

    # Single Branch Admin: authorized with branch filter
    auth, allowed = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
        branch_admin_single, org_id, branch_map
    )
    assert auth is True
    assert allowed == {b1_id}

    # Multi Branch Admin: authorized with both branches in filter
    auth, allowed = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
        branch_admin_multi, org_id, branch_map
    )
    assert auth is True
    assert allowed == {b1_id, b2_id}

    # Branch Admin from another org: denied
    auth, allowed = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
        branch_admin_other_org, org_id, branch_map
    )
    assert auth is False
    assert allowed is None

    # Volunteer: denied
    auth, allowed = OrganizationAccessPolicy.get_allowed_branch_ids_for_organization(
        volunteer, org_id, branch_map
    )
    assert auth is False
    assert allowed is None
