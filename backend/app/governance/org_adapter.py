"""Organization and branch integration adapters for WP6-C.

Provides a decoupled validation interface against WP6-A organization and branch entities.
Allows standalone operation and testing without prematurely creating competing tables.
"""

from collections.abc import Set as AbstractSet
from uuid import UUID

from app.governance.contracts import OrganizationValidator


class DefaultOrganizationValidator(OrganizationValidator):
    """Configurable organization and branch validator.

    Can be primed with known organizations, branches, and active statuses,
    or configured to allow dynamic testing during development.
    """

    def __init__(
        self,
        *,
        known_organizations: AbstractSet[UUID] | None = None,
        known_branches: dict[UUID, UUID] | None = None,  # branch_id -> organization_id
        inactive_organizations: AbstractSet[UUID] | None = None,
        allow_all_in_dev: bool = True,
    ) -> None:
        self._known_orgs = set(known_organizations or ())
        self._known_branches = dict(known_branches or {})
        self._inactive_orgs = set(inactive_organizations or ())
        self._allow_all_in_dev = allow_all_in_dev

    def register_organization(
        self, organization_id: UUID, *, is_active: bool = True
    ) -> None:
        """Register a known organization for validation."""
        self._known_orgs.add(organization_id)
        if not is_active:
            self._inactive_orgs.add(organization_id)
        elif organization_id in self._inactive_orgs:
            self._inactive_orgs.remove(organization_id)

    def register_branch(self, branch_id: UUID, organization_id: UUID) -> None:
        """Register a known branch belonging to an organization."""
        self._known_branches[branch_id] = organization_id
        self._known_orgs.add(organization_id)

    def validate_organization(self, organization_id: UUID) -> bool:
        """Return True if organization exists and is recognized."""
        if organization_id in self._known_orgs:
            return True
        return self._allow_all_in_dev

    def validate_branch(self, branch_id: UUID, organization_id: UUID) -> bool:
        """Return True if branch belongs to the specified organization."""
        if branch_id in self._known_branches:
            return self._known_branches[branch_id] == organization_id
        return self._allow_all_in_dev

    def is_organization_active(self, organization_id: UUID) -> bool:
        """Return True if the organization is active."""
        return organization_id not in self._inactive_orgs
