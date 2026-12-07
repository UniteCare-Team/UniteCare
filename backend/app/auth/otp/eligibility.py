"""Volunteer NGO membership eligibility provider abstraction.

Ensures volunteer role grants are not mistaken for verified active NGO membership
without explicit domain verification from the approved WP7/WP6 provider.
Fails closed when the external provider is unavailable.
"""

from typing import Any, Protocol
from uuid import UUID

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.auth.otp.exceptions import (
    InactiveNGOMembershipError,
    NGOMembershipUnavailableError,
)
from app.identity.contracts import RoleGrantDTO, ScopeContext
from app.identity.enums import RoleCode, ScopeType
from app.identity.models import UserRoleGrant

_NON_ACTIVE_LIFECYCLE_STATES: frozenset[str] = frozenset(
    {
        "pending_activation",
        "suspended",
        "inactive",
        "closure_pending",
        "closed",
    }
)


class VolunteerEligibilityProvider(Protocol):
    """Protocol for validating active NGO or branch membership for volunteers."""

    def verify_active_membership(
        self,
        user_id: UUID,
        scope: ScopeContext,
    ) -> bool:
        """Verify whether the user has active, approved NGO/branch membership.

        Raises:
            NGOMembershipUnavailableError: If the WP7/WP6 service cannot be reached.
            InactiveNGOMembershipError: If membership is expired, suspended, or rejected.
        """
        ...


# Backwards compatibility alias
NGOMembershipProvider = VolunteerEligibilityProvider


class FailClosedVolunteerEligibilityProvider:
    """Default provider failing closed when WP7/WP6 is not yet integrated."""

    def verify_active_membership(
        self,
        user_id: UUID,
        scope: ScopeContext,
    ) -> bool:
        """Fail closed when external WP7 membership service is missing."""
        raise NGOMembershipUnavailableError(
            "WP7 NGO membership integration is unavailable. Failing closed."
        )


FailClosedNGOMembershipProvider = FailClosedVolunteerEligibilityProvider


class DatabaseVolunteerEligibilityProvider:
    """Authoritative database-backed volunteer NGO membership validator.

    Verifies that a VOLUNTEER role grant corresponds to:
    1. An active, Platform-Admin-verified Organization (and operational branch if branch-scoped).
    2. Active (non-suspended / non-closed) lifecycle standing where lifecycle tables exist.
    3. An active, unrevoked VOLUNTEER UserRoleGrant matching the exact scope.
    4. Verified NGO approval provenance (an approved OrganizationMembershipRequest or
       accepted OrganizationAdminInvitation for the organization/branch).

    Fails closed with NGOMembershipUnavailableError if core organization tables are missing.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def _is_lifecycle_non_active(
        self,
        inspector: Any,
        *,
        organization_id: UUID,
        branch_id: UUID | None = None,
    ) -> bool:
        if not inspector.has_table("lifecycle_entity_states"):
            return False
        from app.lifecycle.models import LifecycleEntityState

        org_state = self._session.execute(
            select(LifecycleEntityState.current_state).where(
                LifecycleEntityState.organization_id == organization_id,
                LifecycleEntityState.branch_id.is_(None),
            )
        ).scalar_one_or_none()
        if org_state in _NON_ACTIVE_LIFECYCLE_STATES:
            return True

        if branch_id is not None:
            branch_state = self._session.execute(
                select(LifecycleEntityState.current_state).where(
                    LifecycleEntityState.branch_id == branch_id
                )
            ).scalar_one_or_none()
            if branch_state in _NON_ACTIVE_LIFECYCLE_STATES:
                return True

        return False

    def _has_verified_approval_provenance(
        self,
        inspector: Any,
        *,
        user_id: UUID,
        organization_id: UUID,
        branch_id: UUID | None = None,
    ) -> bool:
        if inspector.has_table("organization_membership_requests"):
            from app.governance.enums import MembershipRequestStatus
            from app.governance.models import OrganizationMembershipRequest

            req_stmt = (
                select(OrganizationMembershipRequest.id)
                .where(OrganizationMembershipRequest.organization_id == organization_id)
                .where(OrganizationMembershipRequest.applicant_user_id == user_id)
                .where(
                    OrganizationMembershipRequest.status
                    == MembershipRequestStatus.APPROVED.value
                )
                .where(
                    or_(
                        OrganizationMembershipRequest.assigned_role
                        == RoleCode.VOLUNTEER.value,
                        (
                            OrganizationMembershipRequest.assigned_role.is_(None)
                            & (
                                OrganizationMembershipRequest.requested_role
                                == RoleCode.VOLUNTEER.value
                            )
                        ),
                    )
                )
            )
            if branch_id is not None:
                req_stmt = req_stmt.where(
                    or_(
                        OrganizationMembershipRequest.branch_id.is_(None),
                        OrganizationMembershipRequest.branch_id == branch_id,
                    )
                )
            if (
                self._session.execute(req_stmt.limit(1)).scalar_one_or_none()
                is not None
            ):
                return True

        if inspector.has_table("organization_admin_invitations"):
            from app.governance.enums import InvitationStatus
            from app.governance.models import OrganizationAdminInvitation

            inv_stmt = (
                select(OrganizationAdminInvitation.id)
                .where(OrganizationAdminInvitation.organization_id == organization_id)
                .where(OrganizationAdminInvitation.intended_user_id == user_id)
                .where(
                    OrganizationAdminInvitation.intended_role
                    == RoleCode.VOLUNTEER.value
                )
                .where(
                    OrganizationAdminInvitation.status
                    == InvitationStatus.ACCEPTED.value
                )
            )
            if branch_id is not None:
                inv_stmt = inv_stmt.where(
                    or_(
                        OrganizationAdminInvitation.branch_id.is_(None),
                        OrganizationAdminInvitation.branch_id == branch_id,
                    )
                )
            if (
                self._session.execute(inv_stmt.limit(1)).scalar_one_or_none()
                is not None
            ):
                return True

        if inspector.has_table("organization_memberships"):
            from app.members.enums import MembershipStatus
            from app.members.models import OrganizationMembership

            mem_stmt = (
                select(OrganizationMembership.id)
                .where(OrganizationMembership.organization_id == organization_id)
                .where(OrganizationMembership.user_id == user_id)
                .where(OrganizationMembership.role_code == RoleCode.VOLUNTEER.value)
                .where(OrganizationMembership.status == MembershipStatus.ACTIVE.value)
            )
            if branch_id is not None:
                mem_stmt = mem_stmt.where(
                    or_(
                        OrganizationMembership.branch_id.is_(None),
                        OrganizationMembership.branch_id == branch_id,
                    )
                )
            if (
                self._session.execute(mem_stmt.limit(1)).scalar_one_or_none()
                is not None
            ):
                return True

        return False

    def verify_active_membership(
        self,
        user_id: UUID,
        scope: ScopeContext,
    ) -> bool:
        """Verify active, approved NGO or branch membership for a volunteer."""
        inspector = sa_inspect(self._session.connection())
        if not (
            inspector.has_table("organizations")
            and inspector.has_table("organization_branches")
            and inspector.has_table("user_role_grants")
        ):
            raise NGOMembershipUnavailableError(
                "NGO membership verification storage is unavailable. Failing closed."
            )

        if scope.scope_id is None:
            raise InactiveNGOMembershipError(
                "Volunteer membership requires a valid organization or branch scope."
            )

        from app.organizations.enums import (
            BranchOperationalStatus,
            OrganizationStatus,
            VerificationStatus,
        )
        from app.organizations.models import Organization, OrganizationBranch

        if scope.scope_type == ScopeType.ORGANIZATION:
            org = self._session.get(Organization, scope.scope_id)
            if (
                org is None
                or org.status != OrganizationStatus.ACTIVE.value
                or org.verification_status != VerificationStatus.VERIFIED.value
            ):
                raise InactiveNGOMembershipError(
                    "Volunteer NGO membership is inactive or the organization is not verified."
                )

            if self._is_lifecycle_non_active(inspector, organization_id=org.id):
                raise InactiveNGOMembershipError(
                    "Organization lifecycle state is not active for volunteer access."
                )

            active_grant = self._session.execute(
                select(UserRoleGrant.id)
                .where(UserRoleGrant.user_id == user_id)
                .where(UserRoleGrant.role_code == RoleCode.VOLUNTEER.value)
                .where(UserRoleGrant.scope_type == ScopeType.ORGANIZATION.value)
                .where(UserRoleGrant.scope_id == org.id)
                .where(UserRoleGrant.revoked_at.is_(None))
                .limit(1)
            ).scalar_one_or_none()
            if active_grant is None:
                raise InactiveNGOMembershipError(
                    "Volunteer role grant for this organization is inactive or revoked."
                )

            if not self._has_verified_approval_provenance(
                inspector,
                user_id=user_id,
                organization_id=org.id,
            ):
                raise InactiveNGOMembershipError(
                    "Volunteer membership has not been approved by an NGO administrator."
                )

            return True

        if scope.scope_type == ScopeType.BRANCH:
            branch = self._session.get(OrganizationBranch, scope.scope_id)
            if branch is None or branch.operational_status not in (
                BranchOperationalStatus.ACTIVE.value,
                BranchOperationalStatus.STANDBY.value,
            ):
                raise InactiveNGOMembershipError(
                    "Volunteer branch membership is inactive or the branch is unavailable."
                )

            org = self._session.get(Organization, branch.organization_id)
            if (
                org is None
                or org.status != OrganizationStatus.ACTIVE.value
                or org.verification_status != VerificationStatus.VERIFIED.value
            ):
                raise InactiveNGOMembershipError(
                    "Parent NGO organization is inactive or not verified."
                )

            if self._is_lifecycle_non_active(
                inspector,
                organization_id=org.id,
                branch_id=branch.id,
            ):
                raise InactiveNGOMembershipError(
                    "Organization or branch lifecycle state is not active for volunteer access."
                )

            active_grant = self._session.execute(
                select(UserRoleGrant.id)
                .where(UserRoleGrant.user_id == user_id)
                .where(UserRoleGrant.role_code == RoleCode.VOLUNTEER.value)
                .where(UserRoleGrant.scope_type == ScopeType.BRANCH.value)
                .where(UserRoleGrant.scope_id == branch.id)
                .where(UserRoleGrant.revoked_at.is_(None))
                .limit(1)
            ).scalar_one_or_none()
            if active_grant is None:
                raise InactiveNGOMembershipError(
                    "Volunteer role grant for this branch is inactive or revoked."
                )

            if not self._has_verified_approval_provenance(
                inspector,
                user_id=user_id,
                organization_id=org.id,
                branch_id=branch.id,
            ):
                raise InactiveNGOMembershipError(
                    "Volunteer branch membership has not been approved by an NGO administrator."
                )

            return True

        raise InactiveNGOMembershipError(
            "Volunteer role requires active membership in an organization or branch."
        )


class MockVolunteerEligibilityProvider:
    """Configurable mock membership provider for unit and integration testing."""

    def __init__(self) -> None:
        # Maps (user_id, scope_type, scope_id) -> bool
        self._memberships: set[tuple[UUID, str, UUID | None]] = set()
        self.is_available: bool = True

    def register_active_membership(
        self,
        user_id: UUID,
        scope_type: ScopeType | str,
        scope_id: UUID | None = None,
    ) -> None:
        """Register an active membership for testing."""
        resolved_type = ScopeType(scope_type).value
        self._memberships.add((user_id, resolved_type, scope_id))

    def verify_active_membership(
        self,
        user_id: UUID,
        scope: ScopeContext,
    ) -> bool:
        """Verify active membership or raise appropriate errors."""
        if not self.is_available:
            raise NGOMembershipUnavailableError(
                "WP7 membership service is unreachable."
            )

        key = (user_id, scope.scope_type.value, scope.scope_id)
        if key in self._memberships:
            return True
        raise InactiveNGOMembershipError(
            f"User '{user_id}' does not have active membership in {scope.scope_type.value} scope."
        )


MockNGOMembershipProvider = MockVolunteerEligibilityProvider

_default_membership_provider: VolunteerEligibilityProvider = (
    FailClosedVolunteerEligibilityProvider()
)


def get_membership_provider() -> VolunteerEligibilityProvider:
    """Return the active NGO membership provider."""
    return _default_membership_provider


def set_membership_provider(provider: VolunteerEligibilityProvider) -> None:
    """Set the active NGO membership provider."""
    global _default_membership_provider
    _default_membership_provider = provider


def check_volunteer_membership_eligibility(
    user_id: UUID,
    grants: tuple[Any, ...],
    provider: VolunteerEligibilityProvider | None = None,
) -> bool:
    """Enforce membership checks for any volunteer role grants.

    Supports both ORM UserRoleGrant instances and RoleGrantDTO objects.
    A volunteer role grant alone is NOT proof of active NGO membership.
    Fails closed if the external provider is unavailable.
    """
    resolved_provider = provider or get_membership_provider()

    for grant in grants:
        # Determine if this grant is for the volunteer role and is active
        if isinstance(grant, UserRoleGrant):
            if not grant.is_active:
                continue
            role_code_str = (
                grant.role_code.value
                if isinstance(grant.role_code, RoleCode)
                else str(grant.role_code)
            )
            scope = ScopeContext(
                scope_type=ScopeType(grant.scope_type),
                scope_id=grant.scope_id,
                jurisdiction_code=grant.jurisdiction_code,
            )
        elif isinstance(grant, RoleGrantDTO):
            role_code_str = (
                grant.role_code.value
                if isinstance(grant.role_code, RoleCode)
                else str(grant.role_code)
            )
            scope = grant.scope
        else:
            continue

        if role_code_str == RoleCode.VOLUNTEER.value:
            if scope.scope_type in (ScopeType.ORGANIZATION, ScopeType.BRANCH):
                resolved_provider.verify_active_membership(user_id, scope)
            else:
                # Volunteer role at platform scope without NGO/branch membership is invalid
                raise InactiveNGOMembershipError(
                    "Volunteer role requires active membership in an organization or branch."
                )

    return True
