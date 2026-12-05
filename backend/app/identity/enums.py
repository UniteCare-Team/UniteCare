"""Stable identity, account status, role, and scope vocabularies for UniteCare.

These enumerations form part of the shared WP5 identity contract consumed by
WP5-A, WP5-B, WP5-C, WP5-D, and downstream domain modules (WP6, WP7, WP12).
"""

from enum import StrEnum
from typing import Final


class AccountStatus(StrEnum):
    """Canonical lifecycle states for a human account.

    Policy:
    - active: Normal standing; allows authentication and full authorized access.
    - restricted: May authenticate (e.g., to complete KYC, view pending reviews, or
      perform self-service remediation), but does NOT automatically receive unrestricted
      access. WP5-D authorization middleware must enforce read-only / self-service
      restrictions.
    - suspended, deactivated, banned: Cannot authenticate. Any existing sessions
      must be rejected or revoked by WP5-D.
    """

    ACTIVE = "active"
    RESTRICTED = "restricted"
    SUSPENDED = "suspended"
    DEACTIVATED = "deactivated"
    BANNED = "banned"

    @property
    def allows_authentication(self) -> bool:
        """Return True if an account in this status may authenticate.

        Restricted accounts may authenticate for self-service / read-only flows,
        while suspended, deactivated, and banned accounts are blocked completely.
        """
        return self in (AccountStatus.ACTIVE, AccountStatus.RESTRICTED)

    @property
    def is_restricted(self) -> bool:
        """Return True if the account is under active capability restrictions.

        Signals WP5-D middleware to restrict access to read-only or self-service
        remediation workflows.
        """
        return self == AccountStatus.RESTRICTED


class IdentifierType(StrEnum):
    """Supported login identifier channels."""

    EMAIL = "email"
    PHONE = "phone"


class ScopeType(StrEnum):
    """Authorization and role assignment boundary types."""

    PLATFORM = "platform"
    ORGANIZATION = "organization"
    BRANCH = "branch"
    GOVERNMENT_JURISDICTION = "government_jurisdiction"


class RoleCode(StrEnum):
    """Stable capability role codes across UniteCare."""

    PLATFORM_ADMIN = "platform_admin"
    NGO_OWNER = "ngo_owner"
    NGO_HQ_ADMIN = "ngo_hq_admin"
    BRANCH_ADMIN = "branch_admin"
    DEPARTMENT_OPERATIONS_MANAGER = "department_operations_manager"
    FINANCE_MANAGER = "finance_manager"
    NEEDS_OFFICER = "needs_officer"
    FIELD_COORDINATOR = "field_coordinator"
    VOLUNTEER = "volunteer"
    INDEPENDENT_SOCIAL_WORKER = "independent_social_worker"
    FIELD_REPORTER = "field_reporter"
    DONOR = "donor"
    GOVERNMENT_DISTRICT = "government_district"
    GOVERNMENT_STATE = "government_state"
    GOVERNMENT_CENTRAL = "government_central"


class AuthMethod(StrEnum):
    """Authentication mechanism used to establish an identity claim."""

    PASSWORD = "password"
    OTP = "otp"
    SESSION = "session"


class AuthAssuranceLevel(StrEnum):
    """Authentication assurance level (NIST-inspired single vs multi-factor)."""

    AAL1 = "aal1"
    AAL2 = "aal2"


ROLE_ALLOWED_SCOPES: Final[dict[RoleCode, frozenset[ScopeType]]] = {
    RoleCode.PLATFORM_ADMIN: frozenset({ScopeType.PLATFORM}),
    RoleCode.NGO_OWNER: frozenset({ScopeType.ORGANIZATION}),
    RoleCode.NGO_HQ_ADMIN: frozenset({ScopeType.ORGANIZATION}),
    RoleCode.BRANCH_ADMIN: frozenset({ScopeType.BRANCH}),
    RoleCode.DEPARTMENT_OPERATIONS_MANAGER: frozenset(
        {ScopeType.ORGANIZATION, ScopeType.BRANCH}
    ),
    RoleCode.FINANCE_MANAGER: frozenset({ScopeType.ORGANIZATION, ScopeType.BRANCH}),
    RoleCode.NEEDS_OFFICER: frozenset({ScopeType.ORGANIZATION, ScopeType.BRANCH}),
    RoleCode.FIELD_COORDINATOR: frozenset({ScopeType.ORGANIZATION, ScopeType.BRANCH}),
    RoleCode.VOLUNTEER: frozenset(
        {ScopeType.PLATFORM, ScopeType.ORGANIZATION, ScopeType.BRANCH}
    ),
    RoleCode.INDEPENDENT_SOCIAL_WORKER: frozenset({ScopeType.PLATFORM}),
    RoleCode.FIELD_REPORTER: frozenset({ScopeType.PLATFORM}),
    RoleCode.DONOR: frozenset({ScopeType.PLATFORM}),
    RoleCode.GOVERNMENT_DISTRICT: frozenset({ScopeType.GOVERNMENT_JURISDICTION}),
    RoleCode.GOVERNMENT_STATE: frozenset({ScopeType.GOVERNMENT_JURISDICTION}),
    RoleCode.GOVERNMENT_CENTRAL: frozenset({ScopeType.GOVERNMENT_JURISDICTION}),
}
