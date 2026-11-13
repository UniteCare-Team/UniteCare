"""Account recovery authorizer integration for WP5-C Mobile OTP Authentication.

Lost-phone recovery must preserve the canonical identity and all associated history.
Account recovery cannot be abused to take over an account merely by claiming a new phone.
Requires explicit authorization by an approved recovery process (e.g. NGO-assisted or WP5-B).
Fails closed when no recovery authorizer is configured.
"""

from typing import Protocol
from uuid import UUID

from app.auth.otp.exceptions import (
    InvalidRecoveryAuthorizationError,
    RecoveryAuthorizationUnavailableError,
)


class RecoveryAuthorizer(Protocol):
    """Protocol for authorizing account recovery and lost-phone rotation."""

    def authorize_recovery(
        self,
        user_id: UUID,
        recovery_token: str,
        new_phone: str,
    ) -> bool:
        """Verify that the account recovery request is authorized.

        Raises:
            RecoveryAuthorizationUnavailableError: If recovery authorizer is unconfigured.
            InvalidRecoveryAuthorizationError: If recovery token is invalid or expired.
        """
        ...


class FailClosedRecoveryAuthorizer:
    """Default recovery authorizer failing closed until recovery service is integrated."""

    def authorize_recovery(
        self,
        user_id: UUID,
        recovery_token: str,
        new_phone: str,
    ) -> bool:
        """Fail closed to prevent unauthorized account takeover."""
        raise RecoveryAuthorizationUnavailableError(
            "Account recovery authorization service is not configured. Failing closed."
        )


class MockRecoveryAuthorizer:
    """Mock recovery authorizer for automated tests."""

    def __init__(self) -> None:
        # Maps (user_id, recovery_token, new_phone) -> bool
        self._authorized: set[tuple[UUID, str, str]] = set()
        self.is_available: bool = True

    def register_authorization(
        self,
        user_id: UUID,
        recovery_token: str,
        new_phone: str,
    ) -> None:
        """Register an authorized recovery token for testing."""
        self._authorized.add((user_id, recovery_token, new_phone))

    def authorize_recovery(
        self,
        user_id: UUID,
        recovery_token: str,
        new_phone: str,
    ) -> bool:
        """Authorize recovery or raise appropriate exception."""
        if not self.is_available:
            raise RecoveryAuthorizationUnavailableError(
                "Recovery authorization service is unreachable."
            )
        if (user_id, recovery_token, new_phone) in self._authorized:
            return True
        raise InvalidRecoveryAuthorizationError(
            "Invalid or unauthorized recovery credentials."
        )


_default_recovery_authorizer: RecoveryAuthorizer = FailClosedRecoveryAuthorizer()


def get_recovery_authorizer() -> RecoveryAuthorizer:
    """Return the configured recovery authorizer."""
    return _default_recovery_authorizer


def set_recovery_authorizer(authorizer: RecoveryAuthorizer) -> None:
    """Set the active recovery authorizer."""
    global _default_recovery_authorizer
    _default_recovery_authorizer = authorizer
