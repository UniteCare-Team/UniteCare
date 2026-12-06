"""Authorization and organizational scope enforcement for WP6-A.

Strictly enforces multi-tenant isolation and role-to-scope boundaries:
- Platform Admin: platform-wide access
- NGO HQ Admin / Owner: organization-scoped access to own organization and its branches
- Branch Admin: branch-scoped access to assigned branch and read-only parent organization profile
- Restricted accounts: blocked from executing state mutations
"""

from uuid import UUID

from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import RoleCode, ScopeType
from app.organizations.enums import BranchOperationalStatus
from app.organizations.exceptions import (
    BranchAccessDeniedError,
    OrganizationAccessDeniedError,
    RestrictedAccountMutationError,
)
from app.organizations.models import OrganizationBranch


class OrganizationAccessPolicy:
    """Evaluates fine-grained authorization policies against an AuthenticatedPrincipal."""

    @staticmethod
    def is_platform_admin(principal: AuthenticatedPrincipal) -> bool:
        """Return True if principal holds PLATFORM_ADMIN in platform scope."""
        for grant in principal.grants:
            if (
                grant.role_code == RoleCode.PLATFORM_ADMIN
                and grant.scope.scope_type == ScopeType.PLATFORM
            ):
                return True
        return False

    @staticmethod
    def get_authorized_organization_ids(principal: AuthenticatedPrincipal) -> set[UUID]:
        """Return set of Organization UUIDs where principal holds an organization-level admin role."""
        org_ids: set[UUID] = set()
        for grant in principal.grants:
            if (
                grant.role_code in (RoleCode.NGO_OWNER, RoleCode.NGO_HQ_ADMIN)
                and grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id is not None
            ):
                org_ids.add(grant.scope.scope_id)
        return org_ids

    @staticmethod
    def get_authorized_branch_ids(principal: AuthenticatedPrincipal) -> set[UUID]:
        """Return set of Branch UUIDs where principal holds BRANCH_ADMIN role."""
        branch_ids: set[UUID] = set()
        for grant in principal.grants:
            if (
                grant.role_code == RoleCode.BRANCH_ADMIN
                and grant.scope.scope_type == ScopeType.BRANCH
                and grant.scope.scope_id is not None
            ):
                branch_ids.add(grant.scope.scope_id)
        return branch_ids

    @staticmethod
    def get_needs_officer_organization_ids(
        principal: AuthenticatedPrincipal,
    ) -> set[UUID]:
        """Return set of Organization UUIDs where principal holds org-scoped NEEDS_OFFICER."""
        org_ids: set[UUID] = set()
        for grant in principal.grants:
            if (
                grant.role_code == RoleCode.NEEDS_OFFICER
                and grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id is not None
            ):
                org_ids.add(grant.scope.scope_id)
        return org_ids

    @staticmethod
    def get_needs_officer_branch_ids(principal: AuthenticatedPrincipal) -> set[UUID]:
        """Return set of Branch UUIDs where principal holds branch-scoped NEEDS_OFFICER."""
        branch_ids: set[UUID] = set()
        for grant in principal.grants:
            if (
                grant.role_code == RoleCode.NEEDS_OFFICER
                and grant.scope.scope_type == ScopeType.BRANCH
                and grant.scope.scope_id is not None
            ):
                branch_ids.add(grant.scope.scope_id)
        return branch_ids

    @staticmethod
    def get_operational_staff_organization_ids(
        principal: AuthenticatedPrincipal,
    ) -> set[UUID]:
        """Return Organization UUIDs where principal holds an active NGO operational staff role."""
        org_ids: set[UUID] = set()
        for grant in principal.grants:
            if (
                grant.role_code
                in (
                    RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
                    RoleCode.FINANCE_MANAGER,
                    RoleCode.NEEDS_OFFICER,
                    RoleCode.FIELD_COORDINATOR,
                )
                and grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id is not None
            ):
                org_ids.add(grant.scope.scope_id)
        return org_ids

    @staticmethod
    def get_operational_staff_branch_ids(
        principal: AuthenticatedPrincipal,
    ) -> set[UUID]:
        """Return Branch UUIDs where principal holds an active branch-scoped NGO operational staff role."""
        branch_ids: set[UUID] = set()
        for grant in principal.grants:
            if (
                grant.role_code
                in (
                    RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
                    RoleCode.FINANCE_MANAGER,
                    RoleCode.NEEDS_OFFICER,
                    RoleCode.FIELD_COORDINATOR,
                )
                and grant.scope.scope_type == ScopeType.BRANCH
                and grant.scope.scope_id is not None
            ):
                branch_ids.add(grant.scope.scope_id)
        return branch_ids

    @classmethod
    def can_read_organization(
        cls,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        branch_parent_org_ids: set[UUID] | None = None,
    ) -> bool:
        """Verify principal is authorized to read organization data.

        Permitted:
        - Platform Admins
        - NGO Owners / HQ Admins for this specific organization
        - Branch Admins whose assigned branch belongs to this organization
        """
        if cls.is_platform_admin(principal):
            return True

        if organization_id in cls.get_authorized_organization_ids(principal):
            return True

        return bool(branch_parent_org_ids and organization_id in branch_parent_org_ids)

    @classmethod
    def can_access_legal_profile(
        cls,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
    ) -> bool:
        """Verify principal is authorized to view private legal profile (tax ID, registration details).

        Permitted:
        - Platform Admins
        - NGO Owners / NGO HQ Admins for this specific organization
        Branch administrators, volunteers, and other non-HQ roles are excluded.
        """
        if cls.is_platform_admin(principal):
            return True
        return organization_id in cls.get_authorized_organization_ids(principal)

    @classmethod
    def can_manage_branch_structural_fields(
        cls,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
    ) -> bool:
        """Verify principal is authorized to alter branch codes or headquarters designation.

        Permitted:
        - Platform Admins
        - NGO Owners / NGO HQ Admins for this specific organization
        Branch administrators cannot change branch codes or headquarters status.
        """
        if principal.is_restricted:
            return False
        if cls.is_platform_admin(principal):
            return True
        return organization_id in cls.get_authorized_organization_ids(principal)

    @classmethod
    def can_update_organization(
        cls,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
    ) -> bool:
        """Verify principal is authorized to update organization profile.

        Permitted:
        - Platform Admins
        - NGO Owners / HQ Admins for this specific organization
        Branch Admins are NOT permitted to update organization profiles.
        """
        if principal.is_restricted:
            return False

        if cls.is_platform_admin(principal):
            return True

        return organization_id in cls.get_authorized_organization_ids(principal)

    @classmethod
    def can_manage_branches(
        cls,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
    ) -> bool:
        """Verify principal is authorized to create branches for an organization.

        Permitted:
        - Platform Admins
        - NGO Owners / HQ Admins for this specific organization
        """
        if principal.is_restricted:
            return False

        if cls.is_platform_admin(principal):
            return True

        return organization_id in cls.get_authorized_organization_ids(principal)

    @classmethod
    def can_read_branch(
        cls,
        principal: AuthenticatedPrincipal,
        branch: OrganizationBranch,
    ) -> bool:
        """Verify principal is authorized to view branch details.

        Permitted:
        - Platform Admins
        - NGO Owners / HQ Admins for the branch's parent organization
        - Branch Admin assigned directly to this branch
        """
        if cls.is_platform_admin(principal):
            return True

        if branch.organization_id in cls.get_authorized_organization_ids(principal):
            return True

        return branch.id in cls.get_authorized_branch_ids(principal)

    @classmethod
    def can_update_branch(
        cls,
        principal: AuthenticatedPrincipal,
        branch: OrganizationBranch,
    ) -> bool:
        """Verify principal is authorized to update branch operational details.

        Permitted:
        - Platform Admins
        - NGO Owners / HQ Admins for the parent organization
        - Branch Admin assigned directly to this branch
        """
        if principal.is_restricted:
            return False

        if cls.is_platform_admin(principal):
            return True

        if branch.organization_id in cls.get_authorized_organization_ids(principal):
            return True

        return branch.id in cls.get_authorized_branch_ids(principal)

    @classmethod
    def get_allowed_branch_ids_for_organization(
        cls,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
        branch_parent_org_map: dict[UUID, UUID] | None = None,
    ) -> tuple[bool, set[UUID] | None]:
        """Determine branch directory listing permission and branch-id filtering scope.

        Returns:
            (is_authorized, allowed_branch_ids)
            - If Platform Admin: (True, None) -> all branches.
            - If NGO Owner / HQ Admin for organization_id: (True, None) -> all branches in org.
            - If Branch Admin with assigned branches in organization_id:
              (True, set_of_assigned_branch_ids_in_org) -> database-filtered to assigned branches only.
            - If Branch Admin with NO assigned branches in organization_id:
              (False, None) -> 403 Forbidden.
            - If Volunteer or non-admin: (False, None) -> 403 Forbidden.
        """
        if cls.is_platform_admin(principal):
            return True, None

        if organization_id in cls.get_authorized_organization_ids(principal):
            return True, None

        user_branch_ids = cls.get_authorized_branch_ids(principal)
        if not user_branch_ids:
            return False, None

        if branch_parent_org_map:
            assigned_in_org = {
                b_id
                for b_id in user_branch_ids
                if branch_parent_org_map.get(b_id) == organization_id
            }
        else:
            assigned_in_org = set()

        if assigned_in_org:
            return True, assigned_in_org

        return False, None

    @classmethod
    def can_change_branch_status(
        cls,
        principal: AuthenticatedPrincipal,
        branch: OrganizationBranch,
        target_status: BranchOperationalStatus | str = BranchOperationalStatus.STANDBY,
    ) -> bool:
        """Verify principal is authorized to transition branch operational status.

        Role-Based Status Transition Matrix:
        - Platform Admins: full authority across all operational statuses.
        - NGO Owners / HQ Admins: can transition branches within their organization
          between active, standby, and temporarily_closed. Direct transitions to/from
          inactive (permanent deactivation/closure) are reserved for WP6-D lifecycle governance.
        - Branch Admins: only permitted self-service transition is active -> standby
          for their assigned branch. Reactivation (standby -> active) or closure
          (temporarily_closed / inactive) require organization HQ authorization.
        - Other roles / cross-tenant / restricted: denied.
        """
        if principal.is_restricted:
            return False

        if cls.is_platform_admin(principal):
            return True

        target_val = (
            target_status.value
            if isinstance(target_status, BranchOperationalStatus)
            else str(target_status).lower()
        )
        if branch.operational_status is None:
            curr_val = BranchOperationalStatus.ACTIVE.value
        elif hasattr(branch.operational_status, "value"):
            curr_val = branch.operational_status.value
        else:
            curr_val = str(branch.operational_status).lower()

        # NGO Owner or HQ Admin for parent organization
        if branch.organization_id in cls.get_authorized_organization_ids(principal):
            if (
                target_val == BranchOperationalStatus.INACTIVE.value
                or curr_val == BranchOperationalStatus.INACTIVE.value
            ):
                return False
            allowed_hq_statuses = {
                BranchOperationalStatus.ACTIVE.value,
                BranchOperationalStatus.STANDBY.value,
                BranchOperationalStatus.TEMPORARILY_CLOSED.value,
            }
            return target_val in allowed_hq_statuses

        # Branch Admin assigned directly to this branch
        if branch.id in cls.get_authorized_branch_ids(principal):
            return target_val == BranchOperationalStatus.STANDBY.value and curr_val in (
                BranchOperationalStatus.ACTIVE.value,
                BranchOperationalStatus.STANDBY.value,
            )

        return False


def enforce_organization_read(
    principal: AuthenticatedPrincipal,
    organization_id: UUID,
    branch_parent_org_ids: set[UUID] | None = None,
) -> None:
    """Enforce read permission for an organization, raising OrganizationAccessDeniedError if denied."""
    if not OrganizationAccessPolicy.can_read_organization(
        principal, organization_id, branch_parent_org_ids
    ):
        raise OrganizationAccessDeniedError(
            f"User does not have permission to view organization '{organization_id}'."
        )


def enforce_organization_update(
    principal: AuthenticatedPrincipal,
    organization_id: UUID,
) -> None:
    """Enforce update permission for an organization."""
    if principal.is_restricted:
        raise RestrictedAccountMutationError(
            "Account is under restricted standing; profile updates are blocked."
        )
    if not OrganizationAccessPolicy.can_update_organization(principal, organization_id):
        raise OrganizationAccessDeniedError(
            f"User does not have permission to update organization '{organization_id}'."
        )


def enforce_branch_create(
    principal: AuthenticatedPrincipal,
    organization_id: UUID,
) -> None:
    """Enforce branch creation permission for an organization."""
    if principal.is_restricted:
        raise RestrictedAccountMutationError(
            "Account is under restricted standing; branch creation is blocked."
        )
    if not OrganizationAccessPolicy.can_manage_branches(principal, organization_id):
        raise OrganizationAccessDeniedError(
            f"User does not have permission to create branches for organization '{organization_id}'."
        )


def enforce_branch_read(
    principal: AuthenticatedPrincipal,
    branch: OrganizationBranch,
) -> None:
    """Enforce read permission for a branch."""
    if not OrganizationAccessPolicy.can_read_branch(principal, branch):
        raise BranchAccessDeniedError(
            f"User does not have permission to view branch '{branch.id}'."
        )


def enforce_branch_update(
    principal: AuthenticatedPrincipal,
    branch: OrganizationBranch,
) -> None:
    """Enforce update permission for a branch."""
    if principal.is_restricted:
        raise RestrictedAccountMutationError(
            "Account is under restricted standing; branch modifications are blocked."
        )
    if not OrganizationAccessPolicy.can_update_branch(principal, branch):
        raise BranchAccessDeniedError(
            f"User does not have permission to update branch '{branch.id}'."
        )


def enforce_branch_status_update(
    principal: AuthenticatedPrincipal,
    branch: OrganizationBranch,
    target_status: BranchOperationalStatus | str = BranchOperationalStatus.STANDBY,
) -> None:
    """Enforce status change permission for a branch according to transition governance."""
    if principal.is_restricted:
        raise RestrictedAccountMutationError(
            "Account is under restricted standing; branch status changes are blocked."
        )
    if not OrganizationAccessPolicy.can_change_branch_status(
        principal, branch, target_status
    ):
        target_val = (
            target_status.value
            if isinstance(target_status, BranchOperationalStatus)
            else str(target_status).lower()
        )
        if branch.operational_status is None:
            curr_val = BranchOperationalStatus.ACTIVE.value
        elif hasattr(branch.operational_status, "value"):
            curr_val = branch.operational_status.value
        else:
            curr_val = str(branch.operational_status).lower()
        raise BranchAccessDeniedError(
            f"User does not have permission to transition branch '{branch.id}' "
            f"from '{curr_val}' to '{target_val}'. Branch administrators may only "
            f"place active branches on standby; reactivation or closure requires organization HQ authorization."
        )
