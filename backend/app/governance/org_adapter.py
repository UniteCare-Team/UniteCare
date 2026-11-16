"""Organization and branch integration adapters for WP6-C.

Provides authoritative validation against WP6-A organization and branch entities,
strictly failing closed on unconfigured or unreachable external dependencies in production.
Fake/mock validators are isolated for testing.
"""

from collections.abc import Set as AbstractSet
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.governance.contracts import OrganizationValidator
from app.governance.exceptions import OrganizationServiceUnavailableError


class AuthoritativeOrganizationValidator(OrganizationValidator):
    """Authoritative WP6-A organization and branch validator querying database entities.

    Verifies:
    1. Organization exists, is verified, and in 'active' status.
    2. Branch exists, belongs to exactly the specified organization,
       and is in a permitted operational status ('active', 'standby').

    Fails closed if authoritative tables or database are unavailable in production.
    """

    def __init__(
        self,
        session: Session,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()

    def validate_organization(self, organization_id: UUID) -> bool:
        """Return True if organization exists in WP6-A database."""
        stmt = text("SELECT id FROM organizations WHERE id = :org_id")
        try:
            row = self._session.execute(stmt, {"org_id": organization_id}).first()
            return row is not None
        except Exception as exc:
            if self._settings.is_production:
                raise OrganizationServiceUnavailableError(
                    "Authoritative WP6-A organization service is unavailable. Failing closed."
                ) from exc
            return False

    def is_organization_active(self, organization_id: UUID) -> bool:
        """Return True if organization is active and verified."""
        stmt = text(
            "SELECT status, verification_status FROM organizations WHERE id = :org_id"
        )
        try:
            row = self._session.execute(stmt, {"org_id": organization_id}).first()
            if row is None:
                return False
            status_val = getattr(row, "status", None) or row[0]
            verif_val = getattr(row, "verification_status", None) or row[1]
            return status_val == "active" and verif_val == "verified"
        except Exception as exc:
            if self._settings.is_production:
                raise OrganizationServiceUnavailableError(
                    "Authoritative WP6-A organization service is unavailable. Failing closed."
                ) from exc
            return False

    def validate_branch(self, branch_id: UUID, organization_id: UUID) -> bool:
        """Return True if branch exists, belongs to target organization, and is operational."""
        # Query WP6-A organization_branches table (or branches if named so)
        stmt = text(
            "SELECT organization_id, operational_status FROM organization_branches WHERE id = :branch_id"
        )
        try:
            row = self._session.execute(stmt, {"branch_id": branch_id}).first()
            if row is None:
                return False
            branch_org_id = getattr(row, "organization_id", None) or row[0]
            op_status = getattr(row, "operational_status", None) or row[1]
            return str(branch_org_id) == str(organization_id) and op_status in (
                "active",
                "standby",
            )
        except Exception as exc:
            if self._settings.is_production:
                raise OrganizationServiceUnavailableError(
                    "Authoritative WP6-A branch service is unavailable. Failing closed."
                ) from exc
            return False


class FailClosedOrganizationValidator(OrganizationValidator):
    """Default fail-closed validator when authoritative WP6-A integration is missing."""

    def validate_organization(self, organization_id: UUID) -> bool:
        raise OrganizationServiceUnavailableError(
            "Authoritative WP6-A organization service is unconfigured. Failing closed."
        )

    def is_organization_active(self, organization_id: UUID) -> bool:
        raise OrganizationServiceUnavailableError(
            "Authoritative WP6-A organization service is unconfigured. Failing closed."
        )

    def validate_branch(self, branch_id: UUID, organization_id: UUID) -> bool:
        raise OrganizationServiceUnavailableError(
            "Authoritative WP6-A branch service is unconfigured. Failing closed."
        )


class MockOrganizationValidator(OrganizationValidator):
    """Explicit mock validator for unit and integration testing.

    Never accepts arbitrary unknown IDs by default (allow_all_in_dev=False).
    All test organizations and branches must be explicitly registered.
    """

    def __init__(
        self,
        *,
        known_organizations: AbstractSet[UUID] | None = None,
        known_branches: dict[UUID, UUID] | None = None,
        inactive_organizations: AbstractSet[UUID] | None = None,
        unverified_organizations: AbstractSet[UUID] | None = None,
        non_operational_branches: AbstractSet[UUID] | None = None,
        allow_all_in_dev: bool = False,
    ) -> None:
        self._known_orgs = set(known_organizations or ())
        self._known_branches = dict(known_branches or {})
        self._inactive_orgs = set(inactive_organizations or ())
        self._unverified_orgs = set(unverified_organizations or ())
        self._non_operational_branches = set(non_operational_branches or ())
        self._allow_all_in_dev = allow_all_in_dev

    def register_organization(
        self,
        organization_id: UUID,
        *,
        is_active: bool = True,
        is_verified: bool = True,
    ) -> None:
        """Register a known organization for testing."""
        self._known_orgs.add(organization_id)
        if not is_active:
            self._inactive_orgs.add(organization_id)
        elif organization_id in self._inactive_orgs:
            self._inactive_orgs.remove(organization_id)

        if not is_verified:
            self._unverified_orgs.add(organization_id)
        elif organization_id in self._unverified_orgs:
            self._unverified_orgs.remove(organization_id)

    def register_branch(
        self,
        branch_id: UUID,
        organization_id: UUID,
        *,
        is_operational: bool = True,
    ) -> None:
        """Register a known branch belonging to an organization for testing."""
        self._known_branches[branch_id] = organization_id
        self._known_orgs.add(organization_id)
        if not is_operational:
            self._non_operational_branches.add(branch_id)
        elif branch_id in self._non_operational_branches:
            self._non_operational_branches.remove(branch_id)

    def validate_organization(self, organization_id: UUID) -> bool:
        """Return True if organization is explicitly registered."""
        if organization_id in self._known_orgs:
            return True
        return self._allow_all_in_dev

    def is_organization_active(self, organization_id: UUID) -> bool:
        """Return True if the organization is active and verified."""
        if organization_id in self._inactive_orgs:
            return False
        if organization_id in self._unverified_orgs:
            return False
        if organization_id in self._known_orgs:
            return True
        return self._allow_all_in_dev

    def validate_branch(self, branch_id: UUID, organization_id: UUID) -> bool:
        """Return True if branch belongs to organization and is operational."""
        if branch_id in self._non_operational_branches:
            return False
        if branch_id in self._known_branches:
            return self._known_branches[branch_id] == organization_id
        return self._allow_all_in_dev


# Test compatibility alias
DefaultOrganizationValidator = MockOrganizationValidator
