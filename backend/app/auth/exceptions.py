"""Domain and repository exceptions for the WP5-B Authentication & Credentials module.

These exceptions are framework-agnostic (independent of FastAPI HTTPException)
and strictly avoid embedding raw credentials, passwords, or hashes in error messages.
"""


class AuthError(Exception):
    """Base exception for all authentication domain and repository errors."""

    code: str = "auth_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code
        self.message = message


class InvalidCredentialsError(AuthError):
    """Raised when authentication credentials, eligibility, or requested scopes fail.

    Always exposes a generic error message to prevent account enumeration,
    while optionally storing internal failure context for secure server-side diagnosis.
    """

    code = "invalid_credentials"

    def __init__(
        self,
        message: str = "Invalid email or password.",
        *,
        internal_reason: str | None = None,
    ) -> None:
        super().__init__(message, code="invalid_credentials")
        self.internal_reason = internal_reason


class CredentialNotFoundError(AuthError):
    """Raised when a user password credential does not exist."""

    code = "credential_not_found"


class DuplicateCredentialError(AuthError):
    """Raised when attempting to create a second password credential for a user."""

    code = "duplicate_credential"


class InvalidCredentialStateError(AuthError):
    """Raised when an operation is attempted on a credential in an invalid state."""

    code = "invalid_credential_state"


# ==============================================================================
# MFA Domain & Challenge Exceptions
# ==============================================================================


class MfaChallengeError(AuthError):
    """Base exception for MFA challenge lifecycle failures."""

    code = "mfa_challenge_error"


class MfaChallengeNotFoundError(MfaChallengeError):
    """Raised when an MFA challenge token cannot be found by its hash."""

    code = "mfa_challenge_not_found"


class MfaChallengeExpiredError(MfaChallengeError):
    """Raised when attempting to use an MFA challenge whose expiration has passed."""

    code = "mfa_challenge_expired"


class MfaChallengeExhaustedError(MfaChallengeError):
    """Raised when an MFA challenge has exceeded its maximum failed verification attempts."""

    code = "mfa_challenge_exhausted"


class MfaChallengeConsumedError(MfaChallengeError):
    """Raised when an MFA challenge has already been consumed and cannot be reused."""

    code = "mfa_challenge_consumed"


class MfaFactorNotFoundError(AuthError):
    """Raised when an operation requires an active MFA credential, but none exists."""

    code = "mfa_factor_not_found"


class MfaFactorRevokedError(AuthError):
    """Raised when an operation references a revoked or replaced MFA credential."""

    code = "mfa_factor_revoked"


class MfaReauthRequiredError(AuthError):
    """Raised when factor management operations lack recent re-authentication proof."""

    code = "mfa_reauth_required"


# ==============================================================================
# Password Reset, Policy & Invitation Exceptions
# ==============================================================================


class PasswordPolicyViolationError(AuthError):
    """Raised when a proposed password violates the length or complexity policy."""

    code = "password_policy_violation"


class TokenInvalidOrExpiredError(AuthError):
    """Raised when a reset or invitation token is not found, expired, or already consumed."""

    code = "token_invalid_or_expired"


class RateLimitExceededError(AuthError):
    """Raised when request frequency exceeds rate limiting thresholds."""

    code = "rate_limit_exceeded"


class InvitationError(AuthError):
    """Raised when NGO administrator invitation validation or redemption fails."""

    code = "invitation_error"


class AssuranceLevelRequiredError(AuthError):
    """Raised when an operation requires higher assurance level (e.g. AAL2 for Platform Admin)."""

    code = "assurance_level_required"
