"""Backend authorization and organization/branch scoping for Community Needs.

Security invariants:
- Organization and branch access are derived strictly from AuthenticatedPrincipal
  grants and active OrganizationOwner records — NEVER from client-supplied IDs.
- Only active, verified NGOs may browse the Need Pool, request collaboration,
  or manage active needs (Platform Admins retain oversight access).
- Restricted accounts are blocked from all mutating actions.
- Branch-scoped users may only assign or mutate collaborations scoped to their
  authorized branches.
- Anti-self-approval: an NGO cannot approve or decline its own collaboration request.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.governance.enums import OwnerStatus
from app.governance.models import OrganizationOwner
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import RoleCode, ScopeType
from app.needs.enums import NeedSourceType
from app.needs.exceptions import (
    NeedsAuthorizationError,
    RestrictedNeedsMutationError,
)
from app.organizations.authorization import OrganizationAccessPolicy
from app.organizations.enums import OrganizationStatus, VerificationStatus
from app.organizations.models import Organization
from app.organizations.repository import BranchRepository, OrganizationRepository

_ORG_READ_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
        RoleCode.NEEDS_OFFICER,
    }
)

_ORG_WRITE_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
    }
)

_BRANCH_READ_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.FINANCE_MANAGER,
        RoleCode.NEEDS_OFFICER,
    }
)

_BRANCH_WRITE_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
    }
)


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


@dataclass(frozen=True, slots=True)
class NeedsActorContext:
    """Server-resolved authorization and scoping context for needs workflows."""

    principal: AuthenticatedPrincipal
    is_platform_admin: bool
    organization: Organization | None
    allowed_branch_ids: frozenset[UUID] | None  # None => org-wide access
    authorized_org_admin_ids: frozenset[UUID] = field(default_factory=frozenset)
    can_view_needs: bool = False
    can_create_need: bool = False
    can_request_collaboration: bool = False
    can_update_collaboration: bool = False
    source_type_for_creation: NeedSourceType | None = None

    @property
    def organization_id(self) -> UUID | None:
        return self.organization.id if self.organization is not None else None


class NeedsAuthorizationResolver:
    """Resolves verified organization/branch context for a principal from DB state."""

    def __init__(self, session: Session) -> None:
        self._session = session
        self._org_repo = OrganizationRepository(session)
        self._branch_repo = BranchRepository(session)

    def _has_table(self, table_name: str) -> bool:
        return sa_inspect(self._session.connection()).has_table(table_name)

    def _is_operational_org(self, org: Organization | None) -> bool:
        return bool(
            org is not None
            and org.status == OrganizationStatus.ACTIVE.value
            and org.verification_status == VerificationStatus.VERIFIED.value
        )

    def resolve(self, principal: AuthenticatedPrincipal) -> NeedsActorContext:
        """Build a strict backend-derived NeedsActorContext for the caller."""
        is_platform_admin = OrganizationAccessPolicy.is_platform_admin(principal)
        is_restricted = principal.is_restricted

        org_read_ids: set[UUID] = set()
        org_write_ids: set[UUID] = set()
        org_admin_ids: set[UUID] = set()
        branch_read_by_org: dict[UUID, set[UUID]] = {}
        branch_write_by_org: dict[UUID, set[UUID]] = {}

        for grant in principal.grants:
            if (
                grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id
            ):
                oid = grant.scope.scope_id
                if grant.role_code in _ORG_READ_ROLES:
                    org_read_ids.add(oid)
                if grant.role_code in _ORG_WRITE_ROLES:
                    org_write_ids.add(oid)
                if grant.role_code in (
                    RoleCode.NGO_OWNER,
                    RoleCode.NGO_HQ_ADMIN,
                    RoleCode.NEEDS_OFFICER,
                ):
                    org_admin_ids.add(oid)
            elif grant.scope.scope_type == ScopeType.BRANCH and grant.scope.scope_id:
                branch = self._branch_repo.get_by_id(grant.scope.scope_id)
                if branch is not None:
                    oid = branch.organization_id
                    if grant.role_code in _BRANCH_READ_ROLES:
                        branch_read_by_org.setdefault(oid, set()).add(branch.id)
                    if grant.role_code in _BRANCH_WRITE_ROLES:
                        branch_write_by_org.setdefault(oid, set()).add(branch.id)

        if self._has_table("organization_owners"):
            owner_org_ids = set(
                self._session.execute(
                    select(OrganizationOwner.organization_id)
                    .where(OrganizationOwner.user_id == principal.user_id)
                    .where(OrganizationOwner.status == OwnerStatus.ACTIVE.value)
                )
                .scalars()
                .all()
            )
            org_read_ids.update(owner_org_ids)
            org_write_ids.update(owner_org_ids)
            org_admin_ids.update(owner_org_ids)

        # Keep only active, verified organizations for operational access
        candidate_ids = org_read_ids | set(branch_read_by_org.keys())
        operational_orgs: list[Organization] = []
        active_org_admin_ids: set[UUID] = set()
        for oid in candidate_ids:
            org = self._org_repo.get_by_id(oid)
            if self._is_operational_org(org):
                assert org is not None
                operational_orgs.append(org)
                if oid in org_admin_ids:
                    active_org_admin_ids.add(oid)

        # Deterministic selection: prefer org-level access, then most recently updated
        operational_orgs.sort(
            key=lambda o: (
                0 if o.id in org_read_ids else 1,
                -_ensure_utc(o.updated_at).timestamp(),
                str(o.id),
            )
        )
        primary_org = operational_orgs[0] if operational_orgs else None

        allowed_branch_ids: frozenset[UUID] | None = None
        can_write_org_needs = False
        if primary_org is not None:
            if primary_org.id in org_read_ids:
                allowed_branch_ids = None
                can_write_org_needs = (
                    not is_restricted and primary_org.id in org_write_ids
                )
            else:
                read_branches = branch_read_by_org.get(primary_org.id, set())
                write_branches = branch_write_by_org.get(primary_org.id, set())
                allowed_branch_ids = frozenset(read_branches)
                can_write_org_needs = not is_restricted and bool(write_branches)

        # Determine source_type if user is allowed to submit community needs
        source_type_for_creation: NeedSourceType | None = None
        if not is_restricted:
            if is_platform_admin:
                source_type_for_creation = NeedSourceType.PLATFORM_ADMIN
            elif primary_org is not None and can_write_org_needs:
                source_type_for_creation = NeedSourceType.NGO
            else:
                role_codes = {g.role_code for g in principal.grants}
                if RoleCode.INDEPENDENT_SOCIAL_WORKER in role_codes:
                    source_type_for_creation = NeedSourceType.INDEPENDENT_SOCIAL_WORKER
                elif RoleCode.FIELD_REPORTER in role_codes:
                    source_type_for_creation = NeedSourceType.FIELD_REPORTER
                elif RoleCode.VOLUNTEER in role_codes:
                    source_type_for_creation = NeedSourceType.VOLUNTEER

        can_view_needs = is_platform_admin or primary_org is not None
        can_create_need = source_type_for_creation is not None
        can_request_collaboration = primary_org is not None and can_write_org_needs
        can_update_collaboration = primary_org is not None and can_write_org_needs

        return NeedsActorContext(
            principal=principal,
            is_platform_admin=is_platform_admin,
            organization=primary_org,
            allowed_branch_ids=allowed_branch_ids,
            authorized_org_admin_ids=frozenset(active_org_admin_ids),
            can_view_needs=can_view_needs,
            can_create_need=can_create_need,
            can_request_collaboration=can_request_collaboration,
            can_update_collaboration=can_update_collaboration,
            source_type_for_creation=source_type_for_creation,
        )


def enforce_can_view_needs(ctx: NeedsActorContext) -> None:
    """Require active verified NGO membership or Platform Admin standing."""
    if not ctx.can_view_needs:
        raise NeedsAuthorizationError(
            "An active, verified NGO role is required to access community needs."
        )


def enforce_can_create_need(ctx: NeedsActorContext) -> None:
    """Require an authorized need-submission role and unrestricted account."""
    if ctx.principal.is_restricted:
        raise RestrictedNeedsMutationError(
            "Restricted accounts cannot submit community needs."
        )
    if not ctx.can_create_need or ctx.source_type_for_creation is None:
        raise NeedsAuthorizationError(
            "You do not have permission to submit community needs."
        )


def enforce_can_request_collaboration(ctx: NeedsActorContext) -> None:
    """Require an active verified NGO operational role and unrestricted account."""
    if ctx.principal.is_restricted:
        raise RestrictedNeedsMutationError(
            "Restricted accounts cannot request collaboration on community needs."
        )
    if not ctx.can_request_collaboration or ctx.organization is None:
        raise NeedsAuthorizationError(
            "An active, verified NGO operational role is required to request collaboration."
        )


def enforce_can_update_collaboration(
    ctx: NeedsActorContext,
    *,
    collaboration_org_id: UUID,
    collaboration_branch_id: UUID | None,
) -> None:
    """Require ownership of the collaboration's NGO and valid branch scope."""
    if ctx.principal.is_restricted:
        raise RestrictedNeedsMutationError(
            "Restricted accounts cannot modify collaboration commitments."
        )
    if (
        not ctx.can_update_collaboration
        or ctx.organization_id is None
        or ctx.organization_id != collaboration_org_id
    ):
        raise NeedsAuthorizationError(
            "You do not have permission to update this organization's collaboration."
        )
    if ctx.allowed_branch_ids is not None and (
        collaboration_branch_id is None
        or collaboration_branch_id not in ctx.allowed_branch_ids
    ):
        raise NeedsAuthorizationError(
            "Branch-scoped administrators may only update collaborations assigned to their branch."
        )


def enforce_can_review_collaboration(
    ctx: NeedsActorContext,
    *,
    need_submitting_org_id: UUID | None,
    collaboration_org_id: UUID,
) -> None:
    """Allow Platform Admin or submitting NGO's HQ admin, forbidding self-approval."""
    if ctx.principal.is_restricted:
        raise RestrictedNeedsMutationError(
            "Restricted accounts cannot review collaboration requests."
        )
    if ctx.is_platform_admin:
        return
    if (
        need_submitting_org_id is not None
        and need_submitting_org_id in ctx.authorized_org_admin_ids
    ):
        if collaboration_org_id == need_submitting_org_id:
            raise NeedsAuthorizationError(
                "An organization cannot approve or decline its own collaboration request."
            )
        return
    raise NeedsAuthorizationError(
        "Only a Platform Administrator or an administrator of the submitting organization may review collaboration requests."
    )
