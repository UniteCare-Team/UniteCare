"""Strict backend authorization and NGO/branch scoping for WP7 Needs Officer Workspace.

Security invariants:
- Organization and branch scope are derived strictly from AuthenticatedPrincipal
  role grants and active OrganizationOwner records — NEVER from client input.
- Only active, verified NGOs have operational officer workspace access.
- An NGO Admin does NOT automatically receive Needs Officer workspace access
  unless explicitly granted RoleCode.NEEDS_OFFICER (though NGO Admins can configure
  approval policy and, when policy permits, perform second-step additional approvals).
- Branch-scoped officers remain strictly bounded to their assigned branch(es).
- Cross-NGO access and independent non-member access are strictly denied.
- Restricted accounts are blocked from all mutating actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.governance.enums import OwnerStatus
from app.governance.models import OrganizationOwner
from app.identity.contracts import AuthenticatedPrincipal
from app.identity.enums import RoleCode, ScopeType
from app.needs_officer.exceptions import (
    NeedsOfficerAuthorizationError,
    NeedsOfficerRestrictedAccountError,
)
from app.needs_officer.models import NgoNeedApprovalPolicy
from app.organizations.enums import OrganizationStatus, VerificationStatus
from app.organizations.models import Organization, OrganizationBranch
from app.organizations.repository import BranchRepository, OrganizationRepository

_SUBMITTER_ORG_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.NGO_OWNER,
        RoleCode.NGO_HQ_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
        RoleCode.VOLUNTEER,
    }
)

_SUBMITTER_BRANCH_ROLES: frozenset[RoleCode] = frozenset(
    {
        RoleCode.BRANCH_ADMIN,
        RoleCode.DEPARTMENT_OPERATIONS_MANAGER,
        RoleCode.NEEDS_OFFICER,
        RoleCode.FIELD_COORDINATOR,
        RoleCode.VOLUNTEER,
    }
)


def _ensure_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.min.replace(tzinfo=UTC)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


@dataclass(frozen=True, slots=True)
class NeedsOfficerActorContext:
    """Server-resolved authorization context for WP7 Needs Officer Workspace."""

    principal: AuthenticatedPrincipal
    organization: Organization | None
    # None => org-wide access; frozenset => strictly branch-scoped
    allowed_branch_ids: frozenset[UUID] | None
    accessible_branches: tuple[OrganizationBranch, ...]

    # Role flags for primary organization
    has_officer_role: bool
    is_ngo_admin: bool
    is_field_submitter: bool
    primary_actor_role: str

    # Granular server-computed capabilities
    can_access_workspace: bool
    can_review_submissions: bool
    can_manage_groups: bool
    can_manage_drafts: bool
    can_approve_ordinary_needs: bool
    can_additional_approve: bool
    can_manage_collaborations: bool
    can_manage_approval_policy: bool
    can_submit_field_report: bool

    @property
    def organization_id(self) -> UUID | None:
        return self.organization.id if self.organization is not None else None

    @property
    def is_org_wide_scope(self) -> bool:
        return self.allowed_branch_ids is None

    @property
    def can_access_approval_queue(self) -> bool:
        return self.can_approve_ordinary_needs or self.can_additional_approve


class NeedsOfficerAuthorizationResolver:
    """Resolves verified NGO/branch scope and officer permissions strictly from DB state."""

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

    def _load_policy(self, organization_id: UUID) -> NgoNeedApprovalPolicy | None:
        if not self._has_table("ngo_need_approval_policies"):
            return None
        return self._session.execute(
            select(NgoNeedApprovalPolicy).where(
                NgoNeedApprovalPolicy.organization_id == organization_id
            )
        ).scalar_one_or_none()

    def resolve(self, principal: AuthenticatedPrincipal) -> NeedsOfficerActorContext:
        """Build strict backend-derived authorization context for the caller."""
        is_restricted = principal.is_restricted

        officer_org_ids: set[UUID] = set()
        officer_branches_by_org: dict[UUID, set[UUID]] = {}
        admin_org_ids: set[UUID] = set()
        submitter_org_ids: set[UUID] = set()
        submitter_branches_by_org: dict[UUID, set[UUID]] = {}
        roles_by_org: dict[UUID, set[RoleCode]] = {}

        for grant in principal.grants:
            if (
                grant.scope.scope_type == ScopeType.ORGANIZATION
                and grant.scope.scope_id
            ):
                oid = grant.scope.scope_id
                roles_by_org.setdefault(oid, set()).add(grant.role_code)
                if grant.role_code == RoleCode.NEEDS_OFFICER:
                    officer_org_ids.add(oid)
                if grant.role_code in (RoleCode.NGO_OWNER, RoleCode.NGO_HQ_ADMIN):
                    admin_org_ids.add(oid)
                if grant.role_code in _SUBMITTER_ORG_ROLES:
                    submitter_org_ids.add(oid)
            elif grant.scope.scope_type == ScopeType.BRANCH and grant.scope.scope_id:
                branch = self._branch_repo.get_by_id(grant.scope.scope_id)
                if branch is not None:
                    oid = branch.organization_id
                    roles_by_org.setdefault(oid, set()).add(grant.role_code)
                    if grant.role_code == RoleCode.NEEDS_OFFICER:
                        officer_branches_by_org.setdefault(oid, set()).add(branch.id)
                    if grant.role_code in _SUBMITTER_BRANCH_ROLES:
                        submitter_branches_by_org.setdefault(oid, set()).add(branch.id)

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
            for oid in owner_org_ids:
                admin_org_ids.add(oid)
                submitter_org_ids.add(oid)
                roles_by_org.setdefault(oid, set()).add(RoleCode.NGO_OWNER)

        candidate_org_ids = (
            officer_org_ids
            | set(officer_branches_by_org.keys())
            | admin_org_ids
            | submitter_org_ids
            | set(submitter_branches_by_org.keys())
        )

        operational_orgs: list[Organization] = []
        for oid in candidate_org_ids:
            org = self._org_repo.get_by_id(oid)
            if self._is_operational_org(org):
                assert org is not None
                operational_orgs.append(org)

        # Prefer org where caller holds NEEDS_OFFICER, then org-level admin, then newest
        operational_orgs.sort(
            key=lambda o: (
                0
                if (o.id in officer_org_ids or o.id in officer_branches_by_org)
                else (1 if o.id in admin_org_ids else 2),
                0 if o.id in officer_org_ids else 1,
                -_ensure_utc(o.updated_at).timestamp(),
                str(o.id),
            )
        )
        primary_org = operational_orgs[0] if operational_orgs else None

        if primary_org is None:
            return NeedsOfficerActorContext(
                principal=principal,
                organization=None,
                allowed_branch_ids=None,
                accessible_branches=(),
                has_officer_role=False,
                is_ngo_admin=False,
                is_field_submitter=False,
                primary_actor_role="unassigned",
                can_access_workspace=False,
                can_review_submissions=False,
                can_manage_groups=False,
                can_manage_drafts=False,
                can_approve_ordinary_needs=False,
                can_additional_approve=False,
                can_manage_collaborations=False,
                can_manage_approval_policy=False,
                can_submit_field_report=False,
            )

        oid = primary_org.id
        has_org_officer = oid in officer_org_ids
        branch_officer_ids = officer_branches_by_org.get(oid, set())
        has_officer_role = has_org_officer or bool(branch_officer_ids)
        is_ngo_admin = oid in admin_org_ids
        is_field_submitter = (oid in submitter_org_ids) or bool(
            submitter_branches_by_org.get(oid)
        )

        # Compute strict branch scope
        allowed_branch_ids: frozenset[UUID] | None
        if (
            has_org_officer
            or is_ngo_admin
            or (not has_officer_role and oid in submitter_org_ids)
        ):
            allowed_branch_ids = None
        elif has_officer_role:
            allowed_branch_ids = frozenset(branch_officer_ids)
        else:
            allowed_branch_ids = frozenset(submitter_branches_by_org.get(oid, set()))

        all_org_branches = list(
            self._session.execute(
                select(OrganizationBranch)
                .where(OrganizationBranch.organization_id == oid)
                .order_by(
                    OrganizationBranch.is_headquarters.desc(),
                    OrganizationBranch.name.asc(),
                )
            )
            .scalars()
            .all()
        )
        if allowed_branch_ids is None:
            accessible_branches = tuple(all_org_branches)
        else:
            accessible_branches = tuple(
                b for b in all_org_branches if b.id in allowed_branch_ids
            )

        policy = self._load_policy(oid)
        allow_admin_second = (
            policy.allow_ngo_admin_additional_approval if policy is not None else True
        )

        # Determine primary actor role string for audit/approval records
        org_roles = roles_by_org.get(oid, set())
        if RoleCode.NEEDS_OFFICER in org_roles:
            primary_role = RoleCode.NEEDS_OFFICER.value
        elif RoleCode.NGO_OWNER in org_roles:
            primary_role = RoleCode.NGO_OWNER.value
        elif RoleCode.NGO_HQ_ADMIN in org_roles:
            primary_role = RoleCode.NGO_HQ_ADMIN.value
        elif RoleCode.FIELD_COORDINATOR in org_roles:
            primary_role = RoleCode.FIELD_COORDINATOR.value
        elif RoleCode.BRANCH_ADMIN in org_roles:
            primary_role = RoleCode.BRANCH_ADMIN.value
        elif RoleCode.DEPARTMENT_OPERATIONS_MANAGER in org_roles:
            primary_role = RoleCode.DEPARTMENT_OPERATIONS_MANAGER.value
        elif RoleCode.VOLUNTEER in org_roles:
            primary_role = RoleCode.VOLUNTEER.value
        else:
            primary_role = "ngo_member"

        can_review = has_officer_role
        can_manage_groups = has_officer_role and not is_restricted
        can_manage_drafts = has_officer_role and not is_restricted
        can_approve_ordinary = has_officer_role and not is_restricted
        can_additional_approve = not is_restricted and (
            has_officer_role or (is_ngo_admin and allow_admin_second)
        )
        can_manage_collaborations = has_officer_role and not is_restricted
        can_manage_policy = is_ngo_admin and not is_restricted
        can_submit_report = is_field_submitter and not is_restricted

        return NeedsOfficerActorContext(
            principal=principal,
            organization=primary_org,
            allowed_branch_ids=allowed_branch_ids,
            accessible_branches=accessible_branches,
            has_officer_role=has_officer_role,
            is_ngo_admin=is_ngo_admin,
            is_field_submitter=is_field_submitter,
            primary_actor_role=primary_role,
            can_access_workspace=has_officer_role,
            can_review_submissions=can_review,
            can_manage_groups=can_manage_groups,
            can_manage_drafts=can_manage_drafts,
            can_approve_ordinary_needs=can_approve_ordinary,
            can_additional_approve=can_additional_approve,
            can_manage_collaborations=can_manage_collaborations,
            can_manage_approval_policy=can_manage_policy,
            can_submit_field_report=can_submit_report,
        )


def enforce_unrestricted(ctx: NeedsOfficerActorContext) -> None:
    """Deny mutations for restricted accounts."""
    if ctx.principal.is_restricted:
        raise NeedsOfficerRestrictedAccountError(
            "Restricted accounts cannot perform mutating operations in the Needs Officer Workspace."
        )


def enforce_officer_workspace_access(ctx: NeedsOfficerActorContext) -> None:
    """Require an active Needs Officer grant on an active, verified NGO."""
    if not ctx.can_access_workspace or ctx.organization is None:
        raise NeedsOfficerAuthorizationError(
            "Access to the Needs Officer Workspace requires an active Needs Officer permission on a verified NGO."
        )


def enforce_approval_queue_access(ctx: NeedsOfficerActorContext) -> None:
    """Allow Needs Officers, or NGO Admins permitted as additional approvers under policy."""
    if ctx.organization is None or not (
        ctx.has_officer_role or ctx.can_additional_approve
    ):
        raise NeedsOfficerAuthorizationError(
            "You do not have permission to access the Need Approval Queue."
        )


def enforce_policy_read_access(ctx: NeedsOfficerActorContext) -> None:
    """Allow Needs Officers and NGO Admins of the verified NGO to read approval policy."""
    if ctx.organization is None or not (ctx.has_officer_role or ctx.is_ngo_admin):
        raise NeedsOfficerAuthorizationError(
            "You do not have permission to view this organization's Need approval policy."
        )


def enforce_policy_manage_access(ctx: NeedsOfficerActorContext) -> None:
    """Restrict approval policy updates strictly to NGO Admins/Owners."""
    enforce_unrestricted(ctx)
    if ctx.organization is None or not ctx.can_manage_approval_policy:
        raise NeedsOfficerAuthorizationError(
            "Only an NGO Owner or HQ Administrator may update the Need approval policy."
        )


def enforce_entity_scope(
    ctx: NeedsOfficerActorContext,
    *,
    entity_org_id: UUID | None,
    entity_branch_id: UUID | None,
    entity_label: str = "record",
) -> None:
    """Enforce strict NGO tenant isolation and branch scoping."""
    if ctx.organization_id is None or entity_org_id != ctx.organization_id:
        raise NeedsOfficerAuthorizationError(
            f"You do not have permission to access this {entity_label}."
        )
    if ctx.allowed_branch_ids is not None and (
        entity_branch_id is None or entity_branch_id not in ctx.allowed_branch_ids
    ):
        raise NeedsOfficerAuthorizationError(
            f"Branch-scoped access does not permit viewing or modifying this {entity_label}."
        )


def resolve_branch_filter(
    ctx: NeedsOfficerActorContext,
    requested_branch_id: UUID | None,
) -> frozenset[UUID] | None:
    """Validate an optional branch filter against caller's authorized scope.

    Returns:
        - None when caller has org-wide scope and no branch filter was requested.
        - frozenset({requested_branch_id}) when a valid branch filter is specified.
        - ctx.allowed_branch_ids when caller is branch-scoped and no filter was requested.
    """
    if requested_branch_id is not None:
        accessible_ids = {b.id for b in ctx.accessible_branches}
        if requested_branch_id not in accessible_ids:
            raise NeedsOfficerAuthorizationError(
                "You do not have permission to filter by the requested branch."
            )
        return frozenset({requested_branch_id})
    return ctx.allowed_branch_ids


def resolve_branch_for_write(
    ctx: NeedsOfficerActorContext,
    requested_branch_id: UUID | None,
) -> UUID | None:
    """Resolve and authorize a branch_id for creation/mutation operations."""
    accessible_ids = {b.id for b in ctx.accessible_branches}
    if ctx.allowed_branch_ids is not None:
        if requested_branch_id is None:
            if len(ctx.allowed_branch_ids) == 1:
                return next(iter(ctx.allowed_branch_ids))
            raise NeedsOfficerAuthorizationError(
                "Branch-scoped users with multiple branches must specify a branch."
            )
        if requested_branch_id not in ctx.allowed_branch_ids:
            raise NeedsOfficerAuthorizationError(
                "You do not have permission to create or modify records in the requested branch."
            )
        return requested_branch_id

    if requested_branch_id is not None and requested_branch_id not in accessible_ids:
        raise NeedsOfficerAuthorizationError(
            "The specified branch does not belong to your organization."
        )
    return requested_branch_id
