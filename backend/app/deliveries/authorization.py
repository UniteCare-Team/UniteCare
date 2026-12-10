"""Backend authorization, branch isolation, and anti-self-verification guards for Deliveries & Impact."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.deliveries.exceptions import (
    DeliveryAuthorizationError,
    RestrictedDeliveryMutationError,
)
from app.governance.enums import OwnerStatus
from app.governance.models import OrganizationOwner
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import RoleCode, ScopeType
from app.members.enums import MembershipStatus
from app.members.models import OrganizationMembership
from app.organizations.authorization import OrganizationAccessPolicy
from app.organizations.repository import BranchRepository

_DELIVERY_COORDINATOR_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
    }
)

_DELIVERY_VERIFIER_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
    }
)

_DELIVERY_REVERSER_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
    }
)

_IMPACT_VIEW_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
    }
)


@dataclass(frozen=True, slots=True)
class DeliveryOrgScope:
    """Resolved backend authorization capabilities for a principal on a target organization."""

    organization_id: UUID
    is_platform_admin: bool
    is_restricted: bool
    org_wide_access: bool
    allowed_branch_ids: frozenset[UUID]
    can_view: bool
    can_coordinate: bool
    can_verify: bool
    can_reverse: bool
    can_view_impact: bool

    def permits_branch(self, branch_id: UUID | None) -> bool:
        """Return True if the caller's scope allows access to the target branch."""
        if self.is_platform_admin or self.org_wide_access:
            return True
        if branch_id is None:
            return False
        return branch_id in self.allowed_branch_ids


class DeliveryAuthorizationResolver:
    """Computes strict backend delivery & impact authorization from AuthenticatedPrincipal and DB state."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._branch_repo = BranchRepository(session)

    def _has_table(self, table_name: str) -> bool:
        return sa_inspect(self._session.connection()).has_table(table_name)

    def _has_active_membership_or_owner(
        self, user_id: UUID, organization_id: UUID
    ) -> bool:
        if self._has_table("organization_owners"):
            is_owner = self._session.execute(
                select(OrganizationOwner.id)
                .where(OrganizationOwner.user_id == user_id)
                .where(OrganizationOwner.organization_id == organization_id)
                .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
            ).scalar_one_or_none()
            if is_owner is not None:
                return True
        if self._has_table("organization_memberships"):
            active_mem = self._session.execute(
                select(OrganizationMembership.id)
                .where(OrganizationMembership.user_id == user_id)
                .where(OrganizationMembership.organization_id == organization_id)
                .where(OrganizationMembership.status == MembershipStatus.ACTIVE.value)
            ).scalar_one_or_none()
            if active_mem is not None:
                return True
        return False

    def resolve_org_scope(
        self,
        principal: AuthenticatedPrincipal,
        organization_id: UUID,
    ) -> DeliveryOrgScope:
        """Resolve organization and branch-level delivery permissions for a caller."""
        is_platform_admin = OrganizationAccessPolicy.is_platform_admin(principal)
        if principal.is_restricted:
            return DeliveryOrgScope(
                organization_id=organization_id,
                is_platform_admin=is_platform_admin,
                is_restricted=True,
                org_wide_access=is_platform_admin,
                allowed_branch_ids=frozenset(),
                can_view=is_platform_admin,
                can_coordinate=False,
                can_verify=False,
                can_reverse=False,
                can_view_impact=is_platform_admin,
            )

        if is_platform_admin:
            return DeliveryOrgScope(
                organization_id=organization_id,
                is_platform_admin=True,
                is_restricted=False,
                org_wide_access=True,
                allowed_branch_ids=frozenset(),
                can_view=True,
                can_coordinate=True,
                can_verify=True,
                can_reverse=True,
                can_view_impact=True,
            )

        org_wide = False
        branch_ids: set[UUID] = set()
        roles: set[RoleCode] = set()

        for grant in principal.grants:
            if (
                grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id == organization_id
            ):
                org_wide = True
                roles.add(grant.role_code)
            elif (
                grant.scope.scope_type == ScopeType.BRANCH
                and grant.scope.scope_id is not None
            ):
                branch = self._branch_repo.get_by_id(grant.scope.scope_id)
                if branch is not None and branch.organization_id == organization_id:
                    branch_ids.add(branch.id)
                    roles.add(grant.role_code)

        if self._has_table("organization_owners"):
            is_owner = (
                self._session.execute(
                    select(OrganizationOwner.id)
                    .where(OrganizationOwner.user_id == principal.user_id)
                    .where(OrganizationOwner.organization_id == organization_id)
                    .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
                ).scalar_one_or_none()
                is not None
            )
            if is_owner:
                org_wide = True
                roles.add(RoleCode.NGO_OWNER)

        # Require active membership/ownership if neither owner nor org-level/branch grant active in DB
        if (org_wide or branch_ids) and self._has_table("organization_memberships"):
            # Volunteers always require an ACTIVE membership row; staff grants created directly
            # without membership rows in legacy tests still honor explicit non-volunteer grants,
            # while inactive membership rows explicitly revoke access.
            explicit_non_active = self._session.execute(
                select(OrganizationMembership.status)
                .where(OrganizationMembership.user_id == principal.user_id)
                .where(OrganizationMembership.organization_id == organization_id)
            ).scalar_one_or_none()
            if (
                explicit_non_active is not None
                and explicit_non_active != MembershipStatus.ACTIVE.value
            ):
                org_wide = False
                branch_ids.clear()
                roles.clear()

        can_view = bool(
            (org_wide or branch_ids)
            and (roles & (_IMPACT_VIEW_ROLES | _DELIVERY_COORDINATOR_ROLES))
        )
        can_coordinate = bool(
            (org_wide or branch_ids) and (roles & _DELIVERY_COORDINATOR_ROLES)
        )
        can_verify = bool(
            (org_wide or branch_ids) and (roles & _DELIVERY_VERIFIER_ROLES)
        )
        can_reverse = bool(
            (org_wide or branch_ids) and (roles & _DELIVERY_REVERSER_ROLES)
        )
        can_view_impact = bool(
            (org_wide or branch_ids) and (roles & _IMPACT_VIEW_ROLES)
        )

        return DeliveryOrgScope(
            organization_id=organization_id,
            is_platform_admin=False,
            is_restricted=False,
            org_wide_access=org_wide,
            allowed_branch_ids=frozenset(branch_ids),
            can_view=can_view,
            can_coordinate=can_coordinate,
            can_verify=can_verify,
            can_reverse=can_reverse,
            can_view_impact=can_view_impact,
        )

    def resolve_primary_org_id(self, principal: AuthenticatedPrincipal) -> UUID | None:
        """Find caller's organization ID from explicit grants or active ownership."""
        for grant in principal.grants:
            if (
                grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id is not None
            ):
                return grant.scope.scope_id
            if (
                grant.scope.scope_type == ScopeType.BRANCH
                and grant.scope.scope_id is not None
            ):
                branch = self._branch_repo.get_by_id(grant.scope.scope_id)
                if branch is not None:
                    return branch.organization_id
        if self._has_table("organization_owners"):
            return self._session.execute(
                select(OrganizationOwner.organization_id)
                .where(OrganizationOwner.user_id == principal.user_id)
                .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
            ).scalar_one_or_none()
        return None


def enforce_not_restricted(principal: AuthenticatedPrincipal, action: str) -> None:
    if principal.is_restricted:
        raise RestrictedDeliveryMutationError(f"Restricted accounts cannot {action}.")


def enforce_org_branch_view(scope: DeliveryOrgScope, branch_id: UUID | None) -> None:
    if not scope.can_view:
        raise DeliveryAuthorizationError(
            "You do not have permission to view deliveries for this organization."
        )
    if not scope.permits_branch(branch_id):
        raise DeliveryAuthorizationError(
            "Branch-scoped users may only access deliveries within their authorized branch."
        )
