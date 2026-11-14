"""Domain-specific exceptions for UniteCare session management."""


class SessionError(Exception):
    """Base exception for all session-related failures."""


class InvalidSessionTokenError(SessionError):
    """Raised when a supplied session token is malformed, unrecognized, or corrupted."""


class SessionExpiredError(SessionError):
    """Raised when an authenticated session has exceeded its idle or absolute lifetime."""


class SessionRevokedError(SessionError):
    """Raised when an authenticated session has been explicitly revoked."""


class InvalidActiveScopeError(SessionError):
    """Raised when session issuance requests a scope without a current active role grant."""


class MissingTransportSinkError(SessionError):
    """Raised when session issuance is attempted without a valid TokenTransportSink."""


class MissingVerifiedIdentifierError(SessionError):
    """Raised when session issuance is attempted for a principal without a verified identifier."""


class CSRFValidationError(SessionError):
    """Raised when a cookie-authenticated state-changing request fails CSRF verification."""


class CSRFOriginMismatchError(CSRFValidationError):
    """Raised when the Origin/Referer header does not match trusted web origins."""


class SessionServiceUnavailableError(SessionError):
    """Raised when the session service cannot fulfill an operation due to a service outage."""
