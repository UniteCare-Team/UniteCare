"""FastAPI dependencies for session extraction, principal resolution, and CSRF defense."""

import hmac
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required: no valid session token or cookie supplied.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        principal, session_record = service.validate_session(raw_token)
    except (InvalidSessionTokenError, SessionExpiredError, SessionRevokedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # 3. Defense-in-Depth CSRF Enforcement for Cookie-Authenticated State-Changing Requests
    if not is_bearer_auth and request.method in ("POST", "PUT", "PATCH", "DELETE"):
        _enforce_csrf(request, session_record.id, settings)

    return CurrentSessionContext(
        principal=principal,
        session_id=session_record.id,
        client_type=client_type,
    )


def _enforce_csrf(request: Request, session_id, settings: Settings) -> None:
    """Validate Origin/Referer headers and double-submit CSRF token."""
    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")

    trusted_origins = getattr(settings, "cors_allowed_origins", None) or [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    request_origin: str | None = None
    if origin:
        request_origin = origin.rstrip("/")
    elif referer:
        parsed = urlparse(referer)
        request_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")

    if not request_origin or request_origin not in [
        o.rstrip("/") for o in trusted_origins
    ]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF origin validation failed: untrusted or missing Origin/Referer.",
        )

    # Double-submit token validation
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

    # Validate signature binding to current session ID
    secret_key = (
        getattr(settings, "session_secret_key", None)
        or getattr(settings, "secret_key", None)
        or getattr(settings, "otp_hmac_secret", None)
        or "unitecare-dev-secret-key-minimum-32-chars-long"
    )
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
