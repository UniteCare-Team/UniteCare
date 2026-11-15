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
    def can_change_branch_status(
        cls,
        principal: AuthenticatedPrincipal,
        branch: OrganizationBranch,
    ) -> bool:
        """Verify principal is authorized to change a branch's operational status.

        Permitted:
        - Platform Admins
        - NGO Owners / HQ Admins for the parent organization
        - Branch Admin assigned directly to this branch
        """
        return cls.can_update_branch(principal, branch)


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
) -> None:
    """Enforce status change permission for a branch."""
    if principal.is_restricted:
        raise RestrictedAccountMutationError(
            "Account is under restricted standing; branch status changes are blocked."
        )
    if not OrganizationAccessPolicy.can_change_branch_status(principal, branch):
        raise BranchAccessDeniedError(
            f"User does not have permission to change status for branch '{branch.id}'."
        )
