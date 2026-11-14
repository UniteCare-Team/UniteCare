"""Domain exceptions for WP5-C Mobile OTP Authentication."""


class OTPError(Exception):
    """Base exception for all OTP domain errors."""


class InvalidPhoneError(OTPError):
    """Raised when a phone number format is invalid or missing international prefix."""


class ResendCooldownActiveError(OTPError):
    """Raised when an OTP request is made before the cooldown period has elapsed."""

    def __init__(self, message: str, retry_after_seconds: int) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class RateLimitExceededError(OTPError):
    """Raised when an OTP request exceeds window, daily, or source rate limits."""

    def __init__(self, message: str, retry_after_seconds: int = 3600) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class ChallengeNotFoundError(OTPError):
    """Raised when a challenge ID cannot be found."""


class ChallengeExpiredError(OTPError):
    """Raised when an OTP verification attempt occurs after challenge expiration."""


class ChallengeLockedError(OTPError):
    """Raised when maximum verification attempts have been reached."""


class ChallengeAlreadyConsumedError(OTPError):
    """Raised when an OTP challenge has already been verified, consumed, or superseded."""


class InvalidOTPError(OTPError):
    """Raised when the submitted OTP code does not match the stored digest."""

    def __init__(self, message: str, attempts_remaining: int) -> None:
        super().__init__(message)
        self.attempts_remaining = attempts_remaining


class SMSDeliveryError(OTPError):
    """Raised when an external SMS delivery provider fails to transmit the OTP."""


class PrivilegedRoleAssignmentForbiddenError(OTPError):
    """Raised when a client attempts self-assigning a privileged or admin role during OTP registration."""


class NGOMembershipUnavailableError(OTPError):
    """Raised when external WP7 NGO membership verification service is unavailable."""


class InactiveNGOMembershipError(OTPError):
    """Raised when a volunteer lacks active NGO membership for an organization or branch scope."""


class SessionServiceUnavailableError(OTPError):
    """Raised when WP5-D session issuance is required but session provider is unconfigured."""


class RecoveryAuthorizationUnavailableError(OTPError):
    """Raised when account recovery authorizer service is unconfigured or unreachable."""


class InvalidRecoveryAuthorizationError(OTPError):
    """Raised when account recovery authorization credentials or tokens are invalid."""
