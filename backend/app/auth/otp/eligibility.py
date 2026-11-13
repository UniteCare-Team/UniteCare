"""Volunteer NGO membership eligibility provider abstraction.

Ensures volunteer role grants are not mistaken for verified active NGO membership
without explicit domain verification from the approved WP7/WP6 provider.
Fails closed when the external provider is unavailable.
"""

from typing import Any, Protocol
from uuid import UUID

from app.auth.otp.exceptions import (
    InactiveNGOMembershipError,
    NGOMembershipUnavailableError,
)
from app.identity.contracts import RoleGrantDTO, ScopeContext
from app.identity.enums import RoleCode, ScopeType
from app.identity.models import UserRoleGrant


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
