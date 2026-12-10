"""FastAPI v1 router for Verified Community Needs Pool, Independent Field Reporter
Distribution & Verification, Atomic Exclusive Acceptance, Private Evidence, Audit Trail,
and Multi-NGO Collaborations.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.needs.dependencies import get_needs_service
from app.needs.enums import (
    CollaborationStatus,
    NeedCategory,
    NeedDistributionMode,
    NeedStatus,
    NeedUrgency,
    NeedVerificationStatus,
)
from app.needs.exceptions import (
    CollaborationNotFoundError,
    DuplicateCollaborationRequestError,
    InvalidCollaborationTransitionError,
    NeedAlreadyClaimedError,
    NeedNotEligibleError,
    NeedNotFoundError,
    NeedsAuthorizationError,
    NeedsRateLimitError,
    NeedsValidationError,
    RestrictedNeedsMutationError,
)
from app.needs.schemas import (
    ActiveNeedsListResponse,
    CollaborationRequestCreate,
    CollaborationReviewRequest,
    CollaborationUpdateRequest,
    MyReporterNeedsListResponse,
    NeedAcceptRequest,
    NeedAuditLogListResponse,
    NeedCollaborationResponse,
    NeedCreateRequest,
    NeedDetailResponse,
    NeedEvidenceAttachmentSummary,
    NeedEvidenceUploadRequest,
    NeedInquiryResponseInput,
    NeedPoolListResponse,
    NeedReleaseRequest,
    NeedVerificationRequest,
    ReporterSubmissionQueueResponse,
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
    if isinstance(exc, NeedsRateLimitError):
        return HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        )
    if isinstance(
        exc,
        (
            DuplicateCollaborationRequestError,
            NeedNotEligibleError,
            InvalidCollaborationTransitionError,
            NeedAlreadyClaimedError,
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
    summary="List verified eligible community needs in the Verified Need Pool",
    description="Returns strictly verified, privacy-safe community needs eligible for NGO action, with backend-enforced verification and organization authorization.",
)
def list_need_pool(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    search: Annotated[str | None, Query(max_length=120)] = None,
    category: Annotated[NeedCategory | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    status_filter: Annotated[NeedStatus | None, Query(alias="status")] = None,
    city: Annotated[str | None, Query(max_length=100)] = None,
    available_only: Annotated[bool, Query()] = False,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> NeedPoolListResponse:
    """Browse strictly verified eligible needs in the Need Pool."""
    try:
        return service.list_need_pool(
            principal,
            search=search,
            category=category,
            urgency=urgency,
            status=status_filter,
            city=city,
            available_only=available_only,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.get(
    "/reporter-submissions",
    response_model=ReporterSubmissionQueueResponse,
    summary="List Independent Field Reporter submissions routed to this verified NGO",
    description="Returns Independent Field Reporter and Independent Social Worker submissions routed either directly to this NGO or distributed to all eligible NGOs for legitimacy verification.",
)
def list_reporter_submissions(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    verification_status: Annotated[NeedVerificationStatus | None, Query()] = None,
    distribution_mode: Annotated[NeedDistributionMode | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=120)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> ReporterSubmissionQueueResponse:
    try:
        return service.list_reporter_submissions(
            principal,
            verification_status=verification_status,
            distribution_mode=distribution_mode,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.get(
    "/my-submissions",
    response_model=MyReporterNeedsListResponse,
    summary="List needs submitted by the authenticated reporter",
    description="Returns all community need submissions authored by the calling Independent Field Reporter or Social Worker with live verification and occupancy statuses.",
)
def list_my_reporter_submissions(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
) -> MyReporterNeedsListResponse:
    try:
        return service.list_my_reporter_needs(principal)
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
    description="Permits verified NGOs, volunteers, independent social workers, field reporters, and Platform Admins to submit a privacy-safe community need. Independent reporter submissions enter NGO verification rather than the public pool.",
)
def create_community_need(
    payload: NeedCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDetailResponse:
    """Create a new community need (verified NGO direct or routed reporter submission)."""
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
    description="Returns full non-sensitive need details, respecting source disclosure, verification, occupancy, and organization routing isolation rules.",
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
    "/{need_id}/attachments",
    response_model=NeedEvidenceAttachmentSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Upload private supporting evidence to a submitted community need",
)
def upload_need_evidence(
    need_id: UUID,
    payload: NeedEvidenceUploadRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedEvidenceAttachmentSummary:
    try:
        result = service.upload_need_evidence(principal, need_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.get(
    "/{need_id}/attachments/{attachment_id}/download",
    summary="Download private supporting evidence for an authorized reviewer or submitter",
)
def download_need_evidence(
    need_id: UUID,
    attachment_id: str,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
) -> Response:
    try:
        content, mime_type, file_name = service.download_need_evidence(
            principal, need_id, attachment_id
        )
        safe_name = file_name.replace('"', "").replace("\n", "").replace("\r", "")
        return Response(
            content=content,
            media_type=mime_type,
            headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/inquiry-response",
    response_model=NeedDetailResponse,
    summary="Submit reporter clarification response for an active inquiry",
)
def respond_to_need_inquiry(
    need_id: UUID,
    payload: NeedInquiryResponseInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDetailResponse:
    try:
        result = service.respond_to_inquiry(principal, need_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/verify",
    response_model=NeedDetailResponse,
    summary="Verify legitimacy or reject an Independent Reporter submission",
    description="Records NGO legitimacy verification or rejection separately from operational responsibility acceptance.",
)
def verify_reporter_need(
    need_id: UUID,
    payload: NeedVerificationRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDetailResponse:
    try:
        result = service.verify_reporter_need(principal, need_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/accept",
    response_model=NeedDetailResponse,
    summary="Atomically accept exclusive operational responsibility for a verified need",
    description="Uses a database-atomic conditional claim so only the first verified NGO succeeds; concurrent or subsequent NGOs receive 409 Conflict.",
)
def accept_verified_need(
    need_id: UUID,
    payload: NeedAcceptRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDetailResponse:
    try:
        result = service.accept_verified_need(principal, need_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/release",
    response_model=NeedDetailResponse,
    summary="Decline or release operational responsibility into the Verified Need Pool",
    description="Publishes a verified need into the Verified Need Pool so other eligible NGOs can claim it. If already claimed, strictly restricted to the owning NGO.",
)
def release_verified_need(
    need_id: UUID,
    payload: NeedReleaseRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDetailResponse:
    try:
        result = service.release_verified_need(principal, need_id, payload)
        db.commit()
        return result
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.get(
    "/{need_id}/audit",
    response_model=NeedAuditLogListResponse,
    summary="Get immutable lifecycle audit history for a community need",
)
def list_need_audit_logs(
    need_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsService, Depends(get_needs_service)],
) -> NeedAuditLogListResponse:
    try:
        return service.list_need_audit_logs(principal, need_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_needs_exception(exc) from exc


@router.post(
    "/{need_id}/collaborations",
    response_model=NeedCollaborationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request collaboration on a verified community need",
    description="Creates a pending collaboration request ('requested') for the caller's verified NGO without auto-approving.",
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
    summary="Update, modify, or cancel own NGO's collaboration",
    description="Allows authorized users of the collaborating NGO to modify contribution details, withdraw a pending request, start work, update progress/notes, cancel an active commitment with a reason, or mark their own contribution completed.",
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
