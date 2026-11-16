"""Authorization policies and role-scope enforcement for lifecycle operations.

Enforces:
- Platform Admin broad administrative capability across the platform.
- NGO Owner and HQ Admin organization-level capability.
- Branch Admin strict single-branch scoping without cross-branch privilege leakage.
"""

from uuid import UUID

from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import RoleCode, ScopeType
from app.lifecycle.exceptions import UnauthorizedLifecycleActionError


def has_platform_admin_role(principal: AuthenticatedPrincipal) -> bool:
    """Return True if principal holds Platform Admin role."""
    return RoleCode.PLATFORM_ADMIN in principal.role_codes


def has_org_scope(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    allowed_roles: set[RoleCode] | None = None,
) -> bool:
    """Check if principal holds one of allowed_roles scoped to the organization."""
    target_roles = allowed_roles or {RoleCode.NGO_OWNER, RoleCode.NGO_HQ_ADMIN}
    for grant in principal.grants:
        if (
            grant.role_code in target_roles
            and grant.scope.scope_type == ScopeType.ORGANIZATION
            and grant.scope.scope_id == org_id
        ):
            return True
    return False


def has_branch_scope(
    principal: AuthenticatedPrincipal,
    branch_id: UUID,
) -> bool:
    """Check if principal holds Branch Admin role strictly scoped to branch_id."""
    for grant in principal.grants:
        if (
            grant.role_code == RoleCode.BRANCH_ADMIN
            and grant.scope.scope_type == ScopeType.BRANCH
            and grant.scope.scope_id == branch_id
        ):
            return True
    return False


def can_view_lifecycle(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> bool:
    """Check whether principal is authorized to view lifecycle information."""
    if has_platform_admin_role(principal):
        return True

    # Org-level admins can view their organization and all its branches
    if has_org_scope(principal, org_id):
        return True

    # Branch admin can view ONLY their own branch
    return bool(branch_id is not None and has_branch_scope(principal, branch_id))


def can_manage_standby(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> bool:
    """Check authorization to initiate standby.

    - Platform Admin can initiate standby.
    - HQ Admin & NGO Owner can place HQ or branches into standby.
    - Branch Admin can place ONLY their own branch into standby.
    """
    if has_platform_admin_role(principal):
        return True

    if branch_id is None:
        # HQ Standby requires HQ Admin or NGO Owner
        return has_org_scope(principal, org_id)

    # Branch Standby: permitted by Org Admin or that specific Branch's Admin
    if has_org_scope(principal, org_id):
        return True

    return has_branch_scope(principal, branch_id)


def can_request_reactivation(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> bool:
    """Check authorization to request reactivation."""
    if has_platform_admin_role(principal):
        return True

    if branch_id is None:
        return has_org_scope(principal, org_id)

    if has_org_scope(principal, org_id):
        return True

    return has_branch_scope(principal, branch_id)


def can_review_standby_extension(principal: AuthenticatedPrincipal) -> bool:
    """Only Platform Admin may review/approve standby extensions."""
    return has_platform_admin_role(principal)


def can_review_reactivation(principal: AuthenticatedPrincipal) -> bool:
    """Only Platform Admin may review/approve reactivations."""
    return has_platform_admin_role(principal)


def can_manage_closure(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> bool:
    """Check authorization to initiate or manage closure."""
    if has_platform_admin_role(principal):
        return True

    return has_org_scope(principal, org_id)


def assert_can_view_lifecycle(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> None:
    """Assert viewing authorization, raising UnauthorizedLifecycleActionError if denied."""
    if not can_view_lifecycle(principal, org_id, branch_id):
        target = f"branch '{branch_id}'" if branch_id else f"organization '{org_id}'"
        raise UnauthorizedLifecycleActionError(
            f"User '{principal.user_id}' is not authorized to view lifecycle for {target}."
        )


def assert_can_manage_standby(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> None:
    """Assert standby management authorization."""
    if not can_manage_standby(principal, org_id, branch_id):
        target = f"branch '{branch_id}'" if branch_id else f"organization '{org_id}'"
        raise UnauthorizedLifecycleActionError(
            f"User '{principal.user_id}' is not authorized to manage standby for {target}."
        )


def assert_can_review_standby_extension(principal: AuthenticatedPrincipal) -> None:
    """Assert standby extension review authorization (Platform Admin only)."""
    if not can_review_standby_extension(principal):
        raise UnauthorizedLifecycleActionError(
            f"User '{principal.user_id}' is not authorized to review standby extensions (Platform Admin required)."
        )


def assert_can_request_reactivation(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> None:
    """Assert reactivation request authorization."""
    if not can_request_reactivation(principal, org_id, branch_id):
        target = f"branch '{branch_id}'" if branch_id else f"organization '{org_id}'"
        raise UnauthorizedLifecycleActionError(
            f"User '{principal.user_id}' is not authorized to request reactivation for {target}."
        )


def assert_can_review_reactivation(principal: AuthenticatedPrincipal) -> None:
    """Assert reactivation review authorization (Platform Admin only)."""
    if not can_review_reactivation(principal):
        raise UnauthorizedLifecycleActionError(
            f"User '{principal.user_id}' is not authorized to review reactivations (Platform Admin required)."
        )


def assert_can_manage_closure(
    principal: AuthenticatedPrincipal,
    org_id: UUID,
    branch_id: UUID | None = None,
) -> None:
    """Assert closure management authorization."""
    if not can_manage_closure(principal, org_id, branch_id):
        target = f"branch '{branch_id}'" if branch_id else f"organization '{org_id}'"
        raise UnauthorizedLifecycleActionError(
            f"User '{principal.user_id}' is not authorized to manage closure for {target}."
        )
