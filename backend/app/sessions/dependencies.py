"""FastAPI dependencies for session extraction, principal resolution, and CSRF defense."""

import hmac
import logging
from typing import Annotated
from urllib.parse import urlparse

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.sessions.contracts import CurrentSessionContext
from app.sessions.enums import ClientType
from app.sessions.exceptions import (
    InvalidSessionTokenError,
    SessionExpiredError,
    SessionRevokedError,
)
from app.sessions.service import SessionService
from app.sessions.tokens import validate_csrf_token

logger = logging.getLogger("unitecare.sessions")


def get_session_service(
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SessionService:
    """Dependency injecting a configured SessionService."""
    return SessionService(session=session, settings=settings)


def get_current_session(
    request: Request,
    service: Annotated[SessionService, Depends(get_session_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> CurrentSessionContext:
    """Extract and validate session credentials from Bearer header or HttpOnly cookie.

    Bearer tokens take absolute precedence and are exempt from CSRF checks.
    Cookie-authenticated requests strictly enforce Origin/Referer and CSRF token verification.
    """
    raw_token: str | None = None
    client_type: ClientType = ClientType.WEB
    is_bearer_auth = False

    # 1. Bearer Token Authentication (Mobile / Android / API)
    if authorization and authorization.strip().lower().startswith("bearer "):
        raw_token = authorization.strip()[7:].strip()
        is_bearer_auth = True
        client_type = ClientType.ANDROID

    # 2. Cookie Authentication (Web Browsers)
    elif "uc_session" in request.cookies:
        raw_token = request.cookies.get("uc_session")
        client_type = ClientType.WEB

    if not raw_token:
        logger.debug(
            "Session check: unauthenticated request (no session token or cookie)"
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required: no valid session token or cookie supplied.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        principal, session_record = service.validate_session(raw_token)
    except (InvalidSessionTokenError, SessionExpiredError, SessionRevokedError) as exc:
        logger.debug("Session validation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # Bind the request transport to the client type persisted when the session was issued.
    try:
        session_client_type = ClientType(session_record.client_type)
    except TypeError, ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session client type is invalid.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    # The generic interactive dependency supports Web cookies and Android Bearer tokens.
    # API sessions require a separately defined API authentication transport.
    if session_client_type == ClientType.API or session_client_type != client_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session client type does not match request transport.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Defense-in-Depth CSRF Enforcement for Cookie-Authenticated State-Changing Requests
    if not is_bearer_auth and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        _enforce_csrf(request, session_record.id, settings)

    return CurrentSessionContext(
        principal=principal,
        session_id=session_record.id,
        client_type=session_client_type,
    )


def _normalize_origin(
    value: str,
    *,
    allow_referer_path: bool = False,
) -> str | None:
    """Normalize an HTTP(S) origin without accepting arbitrary URL components."""
    if not value or value != value.strip():
        return None

    try:
        parsed = urlparse(value)
        scheme = parsed.scheme.lower()

        if scheme not in {"http", "https"}:
            return None

        if (
            not parsed.netloc
            or parsed.netloc.endswith(":")
            or parsed.username is not None
            or parsed.password is not None
        ):
            return None

        if not allow_referer_path and (
            parsed.path not in {"", "/"} or parsed.query or parsed.fragment
        ):
            return None

        hostname = parsed.hostname
        if not hostname:
            return None

        hostname = hostname.encode("idna").decode("ascii").lower()
        port = parsed.port

        if ":" in hostname:
            hostname = f"[{hostname}]"

        default_port = 80 if scheme == "http" else 443
        authority = hostname

        if port is not None and port != default_port:
            authority = f"{hostname}:{port}"

        return f"{scheme}://{authority}"

    except ValueError, UnicodeError:
        return None


def _enforce_csrf(request: Request, session_id, settings: Settings) -> None:
    """Validate configured origin trust and session-bound double-submit CSRF."""
    secret_key = settings.csrf_secret_key
    trusted_origins = settings.csrf_trusted_origins

    # Configuration errors must never fall back to another secret or origin list.
    if (
        not isinstance(secret_key, str)
        or len(secret_key) < 32
        or not isinstance(trusted_origins, list)
        or not trusted_origins
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CSRF protection is not configured.",
        )

    normalized_trusted_origins = [
        _normalize_origin(origin) if isinstance(origin, str) else None
        for origin in trusted_origins
    ]

    if any(origin is None for origin in normalized_trusted_origins):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="CSRF protection is not configured.",
        )

    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")

    if origin:
        request_origin = _normalize_origin(origin)
    elif referer:
        request_origin = _normalize_origin(referer, allow_referer_path=True)
    else:
        request_origin = None

    if not request_origin or request_origin not in normalized_trusted_origins:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF origin validation failed: untrusted or missing Origin/Referer.",
        )

    # Double-submit token validation.
    csrf_header = request.headers.get("X-CSRF-Token")
    csrf_cookie = request.cookies.get("uc_csrf_token")

    if (
        not csrf_header
        or not csrf_cookie
        or not hmac.compare_digest(csrf_header, csrf_cookie)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token validation failed: mismatched or missing token.",
        )

    # Validate signature binding to the current session ID.
    if not validate_csrf_token(csrf_header, session_id, secret_key):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token signature invalid or does not bind to current session.",
        )


def get_current_principal(
    context: Annotated[CurrentSessionContext, Depends(get_current_session)],
) -> AuthenticatedPrincipal:
    """Return the reconstructed AuthenticatedPrincipal from the current session."""
    return context.principal


def get_optional_principal(
    request: Request,
    service: Annotated[SessionService, Depends(get_session_service)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header(alias="Authorization")] = None,
) -> AuthenticatedPrincipal | None:
    """Resolve an AuthenticatedPrincipal if a valid session is supplied; otherwise return None.

    Used by unified entry endpoints (e.g., Path A membership requests and Path B first-time
    NGO registration) that support both unauthenticated new users and already-signed-in users.
    """
    raw_token: str | None = None
    client_type: ClientType = ClientType.WEB
    is_bearer_auth = False

    if authorization and authorization.strip().lower().startswith("bearer "):
        raw_token = authorization.strip()[7:].strip()
        is_bearer_auth = True
        client_type = ClientType.ANDROID
    elif "uc_session" in request.cookies:
        # For cookie-authenticated state-changing requests, only treat as an active
        # session if the caller also supplied a CSRF token header.
        if request.method in (
            "POST",
            "PUT",
            "PATCH",
            "DELETE",
        ) and not request.headers.get("X-CSRF-Token"):
            return None
        raw_token = request.cookies.get("uc_session")
        client_type = ClientType.WEB

    if not raw_token:
        return None

    try:
        principal, session_record = service.validate_session(raw_token)
        session_client_type = ClientType(session_record.client_type)
    except (
        InvalidSessionTokenError,
        SessionExpiredError,
        SessionRevokedError,
        TypeError,
        ValueError,
    ):
        return None

    if session_client_type == ClientType.API or session_client_type != client_type:
        return None

    if not principal.is_active:
        return None

    if not is_bearer_auth and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        _enforce_csrf(request, session_record.id, settings)

    return principal


def require_active_account(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> AuthenticatedPrincipal:
    """Enforce that the authenticated principal is in strictly ACTIVE standing."""
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account standing '{principal.status.value}' prohibits this action.",
        )
    return principal
