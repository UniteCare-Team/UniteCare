"""Public exports for the UniteCare WP5-D sessions module."""

from app.sessions.contracts import (
    AdminSessionViewDTO,
    ClientSessionResponse,
    CurrentSessionContext,
    SessionHandoffResult,
    SessionMetadataDTO,
)
from app.sessions.dependencies import (
    get_current_principal,
    get_current_session,
    get_session_service,
    require_active_account,
)
from app.sessions.enums import ClientType, SessionRevocationReason
from app.sessions.exceptions import (
    CSRFOriginMismatchError,
    CSRFValidationError,
    InvalidActiveScopeError,
    InvalidSessionTokenError,
    MissingTransportSinkError,
    MissingVerifiedIdentifierError,
    SessionError,
    SessionExpiredError,
    SessionRevokedError,
    SessionServiceUnavailableError,
)
from app.sessions.models import UserSession
from app.sessions.repository import SessionRepository
from app.sessions.service import SessionService
from app.sessions.tokens import (
    compute_token_hash,
    generate_csrf_token,
    generate_session_token,
    validate_csrf_token,
)
from app.sessions.transport import (
    BaseStagedTokenSink,
    MobileMemoryTokenSink,
    TestingTokenSink,
    TokenTransportSink,
    WebCookieTransportSink,
)

__all__ = [
    "AdminSessionViewDTO",
    "BaseStagedTokenSink",
    "CSRFOriginMismatchError",
    "CSRFValidationError",
    "ClientSessionResponse",
    "ClientType",
    "CurrentSessionContext",
    "InvalidActiveScopeError",
    "InvalidSessionTokenError",
    "MissingTransportSinkError",
    "MissingVerifiedIdentifierError",
    "MobileMemoryTokenSink",
    "SessionError",
    "SessionExpiredError",
    "SessionHandoffResult",
    "SessionMetadataDTO",
    "SessionRepository",
    "SessionRevocationReason",
    "SessionRevokedError",
    "SessionService",
    "SessionServiceUnavailableError",
    "TestingTokenSink",
    "TokenTransportSink",
    "UserSession",
    "WebCookieTransportSink",
    "compute_token_hash",
    "generate_csrf_token",
    "generate_session_token",
    "get_current_principal",
    "get_current_session",
    "get_session_service",
    "require_active_account",
    "validate_csrf_token",
]
