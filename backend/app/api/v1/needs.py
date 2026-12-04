"""FastAPI v1 router for Community Needs, Need Pool, and Multi-NGO Collaborations."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.needs.dependencies import get_needs_service
from app.needs.enums import (
    CollaborationStatus,
    NeedCategory,
    NeedStatus,
    NeedUrgency,
)
from app.needs.exceptions import (
    CollaborationNotFoundError,
    DuplicateCollaborationRequestError,
    InvalidCollaborationTransitionError,
    NeedNotEligibleError,
    NeedNotFoundError,
    NeedsAuthorizationError,
    NeedsValidationError,
    RestrictedNeedsMutationError,
)
from app.needs.schemas import (
    ActiveNeedsListResponse,
    CollaborationRequestCreate,
    CollaborationReviewRequest,
    CollaborationUpdateRequest,
    NeedCollaborationResponse,
    NeedCreateRequest,
    NeedDetailResponse,
    NeedPoolListResponse,
)
from app.needs.service import NeedsService
from app.sessions.dependencies import get_current_principal

router = APIRouter()


def _map_needs_exception(exc: Exception) -> HTTPException:
    """Translate domain errors into standard HTTP responses."""
    if isinstance(exc, (NeedsAuthorizationError, RestrictedNeedsMutationError)):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, (NeedNotFoundError, CollaborationNotFoundError)):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(
        exc,
        (
            DuplicateCollaborationRequestError,
            NeedNotEligibleError,
            InvalidCollaborationTransitionError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, NeedsValidationError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred while processing the needs request.",
    )


@router.get(
    "/pool",
    response_model=NeedPoolListResponse,
    summary="List eligible community needs in the Need Pool",
    description="Returns privacy-safe community needs eligible for multi-NGO collaboration, with backend-enforced organization and branch authorization.",
)
def list_need_pool(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[NeedCategory | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    status_filter: Annotated[NeedStatus | None, Query(alias="status")] = None,
    city: Annotated[str | None, Query(max_length=100)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> NeedPoolListResponse:
    """Browse eligible needs in the Need Pool."""
    try:
        return service.list_need_pool(
            principal,
            search=search,
            category=category,
            urgency=urgency,
            status=status_filter,
            city=city,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.get(
    "/active",
    response_model=ActiveNeedsListResponse,
    summary="List My Active Needs for the authenticated NGO",
    description="Returns only accepted, in-progress, or completed commitments for the caller's backend-resolved organization. Unapproved collaboration requests are excluded.",
)
def list_my_active_needs(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    status_filter: Annotated[CollaborationStatus | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ActiveNeedsListResponse:
    """List needs the current NGO has accepted, committed to, or completed."""
    try:
        return service.list_my_active_needs(
            principal,
            status_filter=status_filter,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "",
    response_model=NeedDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a community need from an authorized UniteCare source",
    description="Permits verified NGOs, volunteers, independent social workers, field reporters, and Platform Admins to submit a privacy-safe community need.",
)
def create_community_need(
    payload: NeedCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDetailResponse:
    """Create a new community need in the Need Pool."""
    try:
        result = service.create_need(principal, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.get(
    "/{need_id}",
    response_model=NeedDetailResponse,
    summary="Get privacy-safe community need details",
    description="Returns full non-sensitive need details, respecting source disclosure rules and showing incoming collaboration requests only to authorized reviewers.",
)
def get_need_detail(
    need_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
) -> NeedDetailResponse:
    """Inspect a single community need."""
    try:
        return service.get_need_detail(principal, need_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/collaborations",
    response_model=NeedCollaborationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request collaboration on a community need",
    description="Creates a pending collaboration request ('requested') for the caller's verified NGO without auto-approving or claiming exclusive ownership.",
)
def request_need_collaboration(
    need_id: UUID,
    payload: CollaborationRequestCreate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedCollaborationResponse:
    """Submit a collaboration request for the authenticated NGO."""
    try:
        result = service.request_collaboration(principal, need_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/collaborations/{collaboration_id}/review",
    response_model=NeedCollaborationResponse,
    summary="Approve or decline a pending collaboration request",
    description="Restricted to Platform Admins or HQ Admins of the submitting NGO (anti-self-approval enforced).",
)
def review_need_collaboration(
    need_id: UUID,
    collaboration_id: UUID,
    payload: CollaborationReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedCollaborationResponse:
    """Approve or decline an NGO's pending collaboration request."""
    try:
        result = service.review_collaboration_request(
            principal, need_id, collaboration_id, payload
        )
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.patch(
    "/{need_id}/collaborations/{collaboration_id}",
    response_model=NeedCollaborationResponse,
    summary="Update own NGO's collaboration status or progress",
    description="Allows authorized users of the collaborating NGO to withdraw a pending request, start work, update progress/notes, or mark their own contribution completed.",
)
def update_need_collaboration(
    need_id: UUID,
    collaboration_id: UUID,
    payload: CollaborationUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedCollaborationResponse:
    """Update status or progress of the calling NGO's collaboration."""
    try:
        result = service.update_own_collaboration(
            principal, need_id, collaboration_id, payload
        )
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc
