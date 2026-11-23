"""FastAPI API routes for session lifecycle management."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.sessions.contracts import ClientSessionResponse, CurrentSessionContext
from app.sessions.dependencies import get_current_session, get_session_service
from app.sessions.enums import SessionRevocationReason
from app.sessions.service import SessionService

router = APIRouter()


@router.get(
    "/session",
    response_model=ClientSessionResponse,
    summary="Get current session metadata",
    description="Retrieve safe public metadata for the active authenticated session.",
)
def get_current_session_metadata(
    context: Annotated[CurrentSessionContext, Depends(get_current_session)],
    service: Annotated[SessionService, Depends(get_session_service)],
) -> ClientSessionResponse:
    """Return safe metadata for the active session."""
    metadata = service.get_session_metadata(context.session_id)
    assert metadata is not None

    return ClientSessionResponse(
        session_id=metadata.session_id,
        user_id=metadata.user_id,
        client_type=metadata.client_type,
        original_auth_method=metadata.original_auth_method.value,
        assurance_level=metadata.assurance_level.value,
        mfa_verified=metadata.mfa_verified,
        created_at=metadata.created_at,
        expires_at=metadata.expires_at,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    summary="Logout current session",
    description="Explicitly revoke the current active session and clear browser cookies.",
)
def logout_current_session(
    response: Response,
    context: Annotated[CurrentSessionContext, Depends(get_current_session)],
    service: Annotated[SessionService, Depends(get_session_service)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    """Revoke the current active session and commit."""
    service.revoke_session(
        context.session_id,
        reason=SessionRevocationReason.USER_LOGOUT,
        revoked_by_user_id=context.principal.user_id,
    )
    db.commit()

    # Clear session and CSRF cookies on web clients with matching attributes
    response.delete_cookie(
        key="uc_session",
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key="uc_csrf_token",
        path="/",
        secure=True,
        httponly=False,
        samesite="lax",
    )

    return {"status": "ok", "message": "Session successfully terminated."}


@router.post(
    "/logout-all",
    status_code=status.HTTP_200_OK,
    summary="Logout all active sessions",
    description="Revoke all active sessions across all devices for the current user.",
)
def logout_all_sessions(
    response: Response,
    context: Annotated[CurrentSessionContext, Depends(get_current_session)],
    service: Annotated[SessionService, Depends(get_session_service)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str | int]:
    """Revoke every active session for the authenticated user."""
    revoked_count = service.revoke_user_sessions(
        context.principal.user_id,
        reason=SessionRevocationReason.USER_LOGOUT_ALL,
        revoked_by_user_id=context.principal.user_id,
    )
    db.commit()

    # Clear session and CSRF cookies on current client with matching attributes
    response.delete_cookie(
        key="uc_session",
        path="/",
        secure=True,
        httponly=True,
        samesite="lax",
    )
    response.delete_cookie(
        key="uc_csrf_token",
        path="/",
        secure=True,
        httponly=False,
        samesite="lax",
    )

    return {
        "status": "ok",
        "message": "All active sessions have been terminated.",
        "revoked_count": revoked_count,
    }
