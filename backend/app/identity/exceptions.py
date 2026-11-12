"""Domain exceptions for the UniteCare identity core.

These exceptions are framework-agnostic (independent of FastAPI HTTPException)
and avoid embedding raw credentials or unnecessary PII in error messages.
"""

from app.identity.enums import AccountStatus


class IdentityError(Exception):
    """Base exception for all identity domain errors."""

    code: str = "identity_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message


class UserNotFoundError(IdentityError):
    """Raised when a canonical user account cannot be found."""

    code = "user_not_found"


class IdentifierNotFoundError(IdentityError):
    """Raised when a login identifier record cannot be found."""

    code = "identifier_not_found"


class InvalidIdentifierError(IdentityError):
    """Raised when a login identifier fails format or normalization rules."""

    code = "invalid_identifier"


class DuplicateIdentifierError(IdentityError):
    """Raised when attempting to register an identifier that is already claimed."""

    code = "duplicate_identifier"


class IdentifierNotVerifiedError(IdentityError):
    """Raised when an operation requires a verified identifier but it is unverified."""

    code = "identifier_not_verified"


class InvalidAccountStatusError(IdentityError):
    """Raised when an account status value or transition input is invalid."""

    code = "invalid_account_status"


class AccountStatusBlockedError(IdentityError):
    """Raised when an account's lifecycle status prevents authentication."""

    code = "account_status_blocked"

    def __init__(
        self,
        status: AccountStatus,
        message: str | None = None,
    ) -> None:
        self.status = status
        resolved_message = (
            message
            or f"Account status '{status.value}' does not permit authentication."
        )
        super().__init__(resolved_message, code=f"account_{status.value}")


class InvalidRoleGrantError(IdentityError):
    """Raised when a role grant violates role, scope, or validation rules."""

    code = "invalid_role_grant"


class DuplicateRoleGrantError(IdentityError):
    """Raised when an identical active role grant already exists for the user."""

    code = "duplicate_role_grant"


class InvalidAuthMethodError(IdentityError):
    """Raised when an authentication method or session assurance combination is invalid."""

    code = "invalid_auth_method"
