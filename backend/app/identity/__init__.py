"""Public exports for the UniteCare WP5-A Identity Core module."""

from app.identity.contracts import (
    AuthenticatedPrincipal,
    RoleGrantDTO,
    ScopeContext,
)
from app.identity.enums import (
    ROLE_ALLOWED_SCOPES,
    AccountStatus,
    AuthAssuranceLevel,
    AuthMethod,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.exceptions import (
    AccountStatusBlockedError,
    DuplicateIdentifierError,
    DuplicateRoleGrantError,
    IdentifierNotFoundError,
    IdentifierNotVerifiedError,
    IdentityError,
    InvalidAccountStatusError,
    InvalidAuthMethodError,
    InvalidIdentifierError,
    InvalidRoleGrantError,
    UserNotFoundError,
)
from app.identity.models import UserAccount, UserIdentifier, UserRoleGrant
from app.identity.normalizers import (
    build_scope_key,
    normalize_email,
    normalize_identifier,
    normalize_jurisdiction_code,
    normalize_phone,
    validate_role_scope,
)
from app.identity.repository import IdentityRepository
from app.identity.service import IdentityService

__all__ = [
    "ROLE_ALLOWED_SCOPES",
    "AccountStatus",
    "AccountStatusBlockedError",
    "AuthAssuranceLevel",
    "AuthMethod",
    "AuthenticatedPrincipal",
    "DuplicateIdentifierError",
    "DuplicateRoleGrantError",
    "IdentifierNotFoundError",
    "IdentifierNotVerifiedError",
    "IdentifierType",
    "IdentityError",
    "IdentityRepository",
    "IdentityService",
    "InvalidAccountStatusError",
    "InvalidAuthMethodError",
    "InvalidIdentifierError",
    "InvalidRoleGrantError",
    "RoleCode",
    "RoleGrantDTO",
    "ScopeContext",
    "ScopeType",
    "UserAccount",
    "UserIdentifier",
    "UserNotFoundError",
    "UserRoleGrant",
    "build_scope_key",
    "normalize_email",
    "normalize_identifier",
    "normalize_jurisdiction_code",
    "normalize_phone",
    "validate_role_scope",
]
