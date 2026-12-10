"""FastAPI v1 endpoints for the WP7 Needs Officer Workspace."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.needs.enums import NeedCategory, NeedDistributionMode, NeedUrgency
from app.needs.exceptions import (
    CollaborationNotFoundError,
    InvalidCollaborationTransitionError,
    NeedNotEligibleError,
    NeedNotFoundError,
    NeedsAuthorizationError,
    NeedsValidationError,
    RestrictedNeedsMutationError,
)
from app.needs.schemas import CollaborationReviewRequest
from app.needs_officer.dependencies import get_needs_officer_service
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    CollaborationRequestStatus,
    DuplicateReviewState,
    FieldSubmissionStatus,
    SubmissionVerificationState,
)
from app.needs_officer.exceptions import (
    NeedsOfficerAuthorizationError,
    NeedsOfficerConflictError,
    NeedsOfficerError,
    NeedsOfficerNotFoundError,
    NeedsOfficerRestrictedAccountError,
    NeedsOfficerValidationError,
)
from app.needs_officer.matching_worker import run_matching_job_in_background
from app.needs_officer.schemas import (
    ApprovalDetailResponse,
    ApprovalQueueListResponse,
    ApprovedNeedFollowUpUpdateRequest,
    ApprovedNeedsListResponse,
    AssessmentGroupAddSubmissionRequest,
    AssessmentGroupCreateRequest,
    AssessmentGroupDeleteResponse,
    AssessmentGroupDetailResponse,
    AssessmentGroupFinalizeRequest,
    AssessmentGroupListResponse,
    AssessmentGroupMergeRequest,
    AssessmentGroupMoveSubmissionRequest,
    AssessmentGroupReviewRequest,
    AssessmentGroupSplitRequest,
    AssessmentGroupUpdateRequest,
    AssessmentGroupUpdateSubmissionRequest,
    AttachmentMetadataResponse,
    AttachmentUploadRequest,
    CategorySkillsCatalogResponse,
    CollaborationRequestCompleteInput,
    CollaborationRequestCreateInput,
    CollaborationRequestDetailResponse,
    CollaborationRequestIssueInput,
    CollaborationRequestListResponse,
    FieldSubmissionCreateRequest,
    FieldSubmissionDetailResponse,
    FieldSubmissionListResponse,
    InventoryAssistanceResponse,
    InventoryCatalogResponse,
    InventoryRecommendRequest,
    MatchingEngineStatusResponse,
    MatchingReconcileResponse,
    MultilingualTranslateRequest,
    MultilingualTranslateResponse,
    NeedApprovalDecisionRequest,
    NeedApprovalSensitivityUpdateRequest,
    NeedDraftAiAssistRequest,
    NeedDraftAiAssistResponse,
    NeedDraftCreateRequest,
    NeedDraftDetailResponse,
    NeedDraftListResponse,
    NeedDraftUpdateRequest,
    NeedIntakeAiExtractRequest,
    NeedIntakeAiExtractResponse,
    NeedRequestAcceptInput,
    NeedRequestAcceptResponse,
    NeedRequestInquiryInput,
    NeedRequestInvalidInput,
    NeedRequestStatusFilter,
    NgoNeedApprovalPolicyResponse,
    NgoNeedApprovalPolicyUpdateRequest,
    OfficerContextResponse,
    OfficerNeedRequestDetailResponse,
    OfficerNeedRequestListResponse,
    OfficerOverviewResponse,
    SimilarityMatchDecisionRequest,
    SimilarityMatchItem,
    SubmissionClarificationRequest,
    SubmissionClarificationResponseInput,
    SubmissionClinicalReviewRequest,
    SubmissionContactLogCreateRequest,
    SubmissionCorrectionRequest,
    SubmissionDuplicateRequest,
    SubmissionDuplicateReviewRequest,
    SubmissionIntakeExtractRequest,
    SubmissionIntakeExtractResponse,
    SubmissionLinkNeedRequest,
    SubmissionQueueScope,
    SubmissionRejectRequest,
    SubmissionReviewNotesUpdate,
    SubmissionStartReviewRequest,
    SubmissionUnderstandRequest,
    SubmissionVerificationUpdateRequest,
    SubmissionWorkOrderApproveRequest,
    TranslationCapabilitiesResponse,
)
from app.needs_officer.service import NeedsOfficerService
from app.sessions.dependencies import get_current_principal

router = APIRouter()


def _map_exception(exc: Exception) -> HTTPException:
    if isinstance(
        exc,
        (
            NeedsOfficerRestrictedAccountError,
            NeedsOfficerAuthorizationError,
            RestrictedNeedsMutationError,
            NeedsAuthorizationError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(
        exc,
        (NeedsOfficerNotFoundError, NeedNotFoundError, CollaborationNotFoundError),
    ):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(
        exc,
        (
            NeedsOfficerConflictError,
            NeedNotEligibleError,
            InvalidCollaborationTransitionError,
        ),
    ):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, (NeedsOfficerValidationError, NeedsValidationError)):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if isinstance(exc, NeedsOfficerError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="An unexpected error occurred in the Needs Officer Workspace.",
    )


def _content_disposition(disposition: str, filename: str) -> str:
    cleaned = filename.replace("\r", "").replace("\n", "").replace('"', "'").strip()
    if not cleaned:
        cleaned = "attachment"
    ascii_fallback = (
        cleaned.encode("ascii", "ignore").decode("ascii").strip() or "attachment"
    )
    encoded = quote(cleaned, safe="")
    return f"{disposition}; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"


# =============================================================================
# Context & Reference Catalog
# =============================================================================


@router.get("/context", response_model=OfficerContextResponse)
def get_officer_context(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> OfficerContextResponse:
    """Return server-computed Needs Officer permissions, NGO scope, and accessible branches."""
    try:
        return service.get_officer_context(principal)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get(
    "/reference/categories-skills", response_model=CategorySkillsCatalogResponse
)
def get_categories_skills_catalog(
    _principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> CategorySkillsCatalogResponse:
    """Return centralized category-to-skills reference catalog."""
    return NeedsOfficerService.get_categories_skills_catalog()


@router.get("/reference/inventory-catalog", response_model=InventoryCatalogResponse)
def get_inventory_catalog(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    category: Annotated[NeedCategory | None, Query()] = None,
) -> InventoryCatalogResponse:
    """Return active, verified resource items and kits strictly for authorized NGO officers."""
    try:
        return service.get_inventory_catalog(principal, category=category)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/inventory/recommend", response_model=InventoryAssistanceResponse)
def recommend_inventory_items(
    payload: InventoryRecommendRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> InventoryAssistanceResponse:
    """Recommend verified catalog items and kits without inventing stock or mutating inventory."""
    try:
        res = service.recommend_inventory(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get(
    "/reference/translation-languages",
    response_model=TranslationCapabilitiesResponse,
)
def get_translation_languages_catalog(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> TranslationCapabilitiesResponse:
    """Return active Phase 8 multilingual language support and audio deferral status."""
    try:
        return service.get_translation_capabilities(principal)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/translate", response_model=MultilingualTranslateResponse)
def translate_operational_content(
    payload: MultilingualTranslateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> MultilingualTranslateResponse:
    """Translate minimized operational text via UnifiedAIGateway with preserved originals."""
    try:
        res = service.translate_operational_text(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen A — Officer Overview
# =============================================================================


@router.get("/overview", response_model=OfficerOverviewResponse)
def get_officer_overview(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    branch_id: Annotated[UUID | None, Query()] = None,
) -> OfficerOverviewResponse:
    """Return compact aggregate counts, priority work, and recent activity."""
    try:
        return service.get_overview(principal, branch_id=branch_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen B — Field Submissions & Private Attachments
# =============================================================================


@router.get("/submissions", response_model=FieldSubmissionListResponse)
def list_field_submissions(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    status_filter: Annotated[
        FieldSubmissionStatus | None, Query(alias="status")
    ] = None,
    queue_scope: Annotated[SubmissionQueueScope | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    category: Annotated[NeedCategory | None, Query()] = None,
    verification_state: Annotated[SubmissionVerificationState | None, Query()] = None,
    duplicate_review_state: Annotated[DuplicateReviewState | None, Query()] = None,
    sort_by: Annotated[
        Literal["triage_priority", "urgency", "submitted_at", "updated_at"],
        Query(),
    ] = "triage_priority",
    branch_id: Annotated[UUID | None, Query()] = None,
    date_from: Annotated[datetime | None, Query()] = None,
    date_to: Annotated[datetime | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> FieldSubmissionListResponse:
    try:
        return service.list_field_submissions(
            principal,
            status=status_filter,
            queue_scope=queue_scope,
            urgency=urgency,
            category=category,
            verification_state=verification_state,
            duplicate_review_state=duplicate_review_state,
            sort_by=sort_by,
            branch_id=branch_id,
            date_from=date_from,
            date_to=date_to,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions",
    response_model=FieldSubmissionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_field_submission(
    payload: FieldSubmissionCreateRequest,
    background_tasks: BackgroundTasks,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.create_field_submission(principal, payload)
        db.commit()
        bind = db.get_bind()
        for job_id in service.pending_matching_job_ids:
            background_tasks.add_task(run_matching_job_in_background, job_id, bind)
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/intake/extract",
    response_model=SubmissionIntakeExtractResponse,
)
def extract_submission_intake(
    payload: SubmissionIntakeExtractRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> SubmissionIntakeExtractResponse:
    """AI/OCR-assisted document, image, or survey-notes extraction (server-side only)."""
    try:
        return service.extract_submission_intake(principal, payload)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/intake/ai-extract",
    response_model=NeedIntakeAiExtractResponse,
)
def extract_need_intake_with_ai(
    payload: NeedIntakeAiExtractRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedIntakeAiExtractResponse:
    """Generative AI Need Intake extraction for unstructured NGO requirements."""
    try:
        res = service.extract_need_intake_with_ai(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.patch(
    "/submissions/{submission_id}/correct",
    response_model=FieldSubmissionDetailResponse,
)
def correct_field_submission(
    submission_id: UUID,
    payload: SubmissionCorrectionRequest,
    background_tasks: BackgroundTasks,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    """Authorized correction of matching-relevant fields; preserves original snapshot and re-enqueues matching."""
    try:
        res = service.correct_field_submission(principal, submission_id, payload)
        db.commit()
        bind = db.get_bind()
        for job_id in service.pending_matching_job_ids:
            background_tasks.add_task(run_matching_job_in_background, job_id, bind)
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get(
    "/submissions/{submission_id}", response_model=FieldSubmissionDetailResponse
)
def get_field_submission_detail(
    submission_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> FieldSubmissionDetailResponse:
    try:
        return service.get_field_submission_detail(principal, submission_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/attachments",
    response_model=AttachmentMetadataResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_submission_attachment(
    submission_id: UUID,
    payload: AttachmentUploadRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AttachmentMetadataResponse:
    try:
        res = service.upload_submission_attachment(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get(
    "/submissions/{submission_id}/attachments/{attachment_id}/download",
    response_model=None,
)
def download_submission_attachment(
    submission_id: UUID,
    attachment_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    inline: Annotated[bool, Query()] = False,
) -> Response:
    try:
        att, content = service.download_submission_attachment(
            principal, submission_id, attachment_id
        )
        safe_inline_types = {
            "image/png",
            "image/jpeg",
            "image/jpg",
            "image/webp",
            "image/gif",
            "application/pdf",
            "text/plain",
        }
        mime_lower = (
            (att.mime_type or "application/octet-stream").lower().split(";")[0].strip()
        )
        allow_inline = bool(inline and mime_lower in safe_inline_types)
        disposition = "inline" if allow_inline else "attachment"
        return Response(
            content=content,
            media_type=att.mime_type or "application/octet-stream",
            headers={
                "Content-Disposition": _content_disposition(disposition, att.file_name),
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "sandbox; default-src 'none'",
            },
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/start-review",
    response_model=FieldSubmissionDetailResponse,
)
def start_submission_review(
    submission_id: UUID,
    payload: SubmissionStartReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.start_submission_review(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/request-clarification",
    response_model=FieldSubmissionDetailResponse,
)
def request_submission_clarification(
    submission_id: UUID,
    payload: SubmissionClarificationRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.request_submission_clarification(
            principal, submission_id, payload
        )
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/respond-clarification",
    response_model=FieldSubmissionDetailResponse,
)
def respond_to_submission_clarification(
    submission_id: UUID,
    payload: SubmissionClarificationResponseInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.respond_to_clarification(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/mark-duplicate",
    response_model=FieldSubmissionDetailResponse,
)
def mark_submission_duplicate(
    submission_id: UUID,
    payload: SubmissionDuplicateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.mark_submission_duplicate(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/reject",
    response_model=FieldSubmissionDetailResponse,
)
def reject_submission(
    submission_id: UUID,
    payload: SubmissionRejectRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.reject_submission(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/link-need",
    response_model=FieldSubmissionDetailResponse,
)
def link_submission_to_need(
    submission_id: UUID,
    payload: SubmissionLinkNeedRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.link_submission_to_need(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.patch(
    "/submissions/{submission_id}/notes",
    response_model=FieldSubmissionDetailResponse,
)
def update_submission_review_notes(
    submission_id: UUID,
    payload: SubmissionReviewNotesUpdate,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.update_submission_review_notes(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/verification",
    response_model=FieldSubmissionDetailResponse,
)
def update_submission_verification(
    submission_id: UUID,
    payload: SubmissionVerificationUpdateRequest,
    background_tasks: BackgroundTasks,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.update_submission_verification(principal, submission_id, payload)
        db.commit()
        bind = db.get_bind()
        for job_id in service.pending_matching_job_ids:
            background_tasks.add_task(run_matching_job_in_background, job_id, bind)
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/contact-logs",
    response_model=FieldSubmissionDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_submission_contact_log(
    submission_id: UUID,
    payload: SubmissionContactLogCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.add_submission_contact_log(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/clinical-review",
    response_model=FieldSubmissionDetailResponse,
)
def update_submission_clinical_review(
    submission_id: UUID,
    payload: SubmissionClinicalReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.update_submission_clinical_review(
            principal, submission_id, payload
        )
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/duplicate-review",
    response_model=FieldSubmissionDetailResponse,
)
def review_submission_duplicates(
    submission_id: UUID,
    payload: SubmissionDuplicateReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.review_submission_duplicates(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/actions/approve-work-order",
    response_model=FieldSubmissionDetailResponse,
)
def approve_submission_work_order(
    submission_id: UUID,
    payload: SubmissionWorkOrderApproveRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> FieldSubmissionDetailResponse:
    try:
        res = service.approve_submission_work_order(principal, submission_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/submissions/{submission_id}/understand",
    response_model=FieldSubmissionDetailResponse,
)
def understand_field_submission(
    submission_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
    payload: SubmissionUnderstandRequest | None = None,
) -> FieldSubmissionDetailResponse:
    """Run privacy-safe, gateway-routed Phase 6 document/field-report understanding."""
    try:
        res = service.understand_field_submission(
            principal,
            submission_id,
            payload or SubmissionUnderstandRequest(),
        )
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen C — Assessment Groups
# =============================================================================


@router.get("/groups", response_model=AssessmentGroupListResponse)
def list_assessment_groups(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    status_filter: Annotated[
        AssessmentGroupStatus | None, Query(alias="status")
    ] = None,
    category: Annotated[NeedCategory | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    sort_by: Annotated[
        Literal["priority", "updated_at", "report_count"], Query()
    ] = "priority",
    branch_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> AssessmentGroupListResponse:
    try:
        return service.list_assessment_groups(
            principal,
            status=status_filter,
            category=category,
            urgency=urgency,
            sort_by=sort_by,
            branch_id=branch_id,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups",
    response_model=AssessmentGroupDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_assessment_group(
    payload: AssessmentGroupCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.create_assessment_group(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get("/groups/{group_id}", response_model=AssessmentGroupDetailResponse)
def get_assessment_group_detail(
    group_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> AssessmentGroupDetailResponse:
    try:
        return service.get_assessment_group_detail(principal, group_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.patch("/groups/{group_id}", response_model=AssessmentGroupDetailResponse)
def update_assessment_group(
    group_id: UUID,
    payload: AssessmentGroupUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.update_assessment_group(principal, group_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.delete("/groups/{group_id}", response_model=AssessmentGroupDeleteResponse)
def delete_assessment_group(
    group_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
    reason: Annotated[str | None, Query(max_length=500)] = None,
) -> AssessmentGroupDeleteResponse:
    try:
        res = service.delete_assessment_group(principal, group_id, reason=reason)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/submissions", response_model=AssessmentGroupDetailResponse
)
def add_submission_to_group(
    group_id: UUID,
    payload: AssessmentGroupAddSubmissionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.add_submission_to_group(principal, group_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.patch(
    "/groups/{group_id}/submissions/{submission_id}",
    response_model=AssessmentGroupDetailResponse,
)
def update_group_submission_relation(
    group_id: UUID,
    submission_id: UUID,
    payload: AssessmentGroupUpdateSubmissionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.update_group_submission_relation(
            principal, group_id, submission_id, payload
        )
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.delete(
    "/groups/{group_id}/submissions/{submission_id}",
    response_model=AssessmentGroupDetailResponse,
)
def remove_submission_from_group(
    group_id: UUID,
    submission_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.remove_submission_from_group(principal, group_id, submission_id)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/finalize",
    response_model=AssessmentGroupDetailResponse,
)
def finalize_assessment_group(
    group_id: UUID,
    payload: AssessmentGroupFinalizeRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.finalize_assessment_group(principal, group_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/split",
    response_model=AssessmentGroupDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def split_assessment_group(
    group_id: UUID,
    payload: AssessmentGroupSplitRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.split_assessment_group(principal, group_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/merge",
    response_model=AssessmentGroupDetailResponse,
)
def merge_assessment_groups(
    payload: AssessmentGroupMergeRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.merge_assessment_groups(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/move-submission",
    response_model=AssessmentGroupDetailResponse,
)
def move_submission_between_groups(
    group_id: UUID,
    payload: AssessmentGroupMoveSubmissionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    try:
        res = service.move_submission_between_groups(principal, group_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/generate-draft",
    response_model=NeedDraftDetailResponse,
)
def generate_draft_from_finalized_group(
    group_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDraftDetailResponse:
    """Create (or idempotently return) exactly one AI-assisted Need Draft for a finalized group."""
    try:
        res = service.generate_draft_from_finalized_group(principal, group_id)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/verify",
    response_model=AssessmentGroupDetailResponse,
)
def verify_assessment_group(
    group_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    """Run task-specific AI group context verification for a candidate Assessment Group."""
    try:
        res = service.verify_assessment_group(principal, group_id)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/groups/{group_id}/review",
    response_model=AssessmentGroupDetailResponse,
)
def review_assessment_group(
    group_id: UUID,
    payload: AssessmentGroupReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> AssessmentGroupDetailResponse:
    """Record explicit human officer confirmation or rejection for a candidate cluster."""
    try:
        res = service.review_assessment_group(principal, group_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/matches/{match_id}/decision",
    response_model=SimilarityMatchItem,
)
def decide_similarity_match(
    match_id: UUID,
    payload: SimilarityMatchDecisionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> SimilarityMatchItem:
    try:
        res = service.decide_similarity_match(principal, match_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/matches/{match_id}/verify",
    response_model=SimilarityMatchItem,
)
def verify_similarity_match(
    match_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> SimilarityMatchItem:
    """Run task-specific AI context verification for a candidate similarity match."""
    try:
        res = service.verify_similarity_match(principal, match_id)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get("/matching/status", response_model=MatchingEngineStatusResponse)
def get_matching_status(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    branch_id: Annotated[UUID | None, Query()] = None,
) -> MatchingEngineStatusResponse:
    try:
        return service.get_matching_status(principal, branch_id=branch_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/matching/reconcile", response_model=MatchingReconcileResponse)
def reconcile_matching_jobs(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> MatchingReconcileResponse:
    try:
        res = service.reconcile_matching_jobs(principal)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen D — Need Drafts & Formal Need Editor
# =============================================================================


@router.get("/drafts", response_model=NeedDraftListResponse)
def list_need_drafts(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    branch_id: Annotated[UUID | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> NeedDraftListResponse:
    try:
        return service.list_need_drafts(
            principal,
            branch_id=branch_id,
            urgency=urgency,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/drafts",
    response_model=NeedDraftDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_need_draft(
    payload: NeedDraftCreateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDraftDetailResponse:
    try:
        res = service.create_need_draft(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/drafts/assist", response_model=NeedDraftAiAssistResponse)
def assist_need_draft_with_ai(
    payload: NeedDraftAiAssistRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDraftAiAssistResponse:
    try:
        res = service.assist_need_draft_with_ai(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get("/drafts/{need_id}", response_model=NeedDraftDetailResponse)
def get_need_draft_detail(
    need_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> NeedDraftDetailResponse:
    try:
        return service.get_need_draft_detail(principal, need_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.patch("/drafts/{need_id}", response_model=NeedDraftDetailResponse)
def update_need_draft(
    need_id: UUID,
    payload: NeedDraftUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDraftDetailResponse:
    try:
        res = service.update_need_draft(principal, need_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/drafts/{need_id}/submit", response_model=NeedDraftDetailResponse)
def submit_need_for_approval(
    need_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDraftDetailResponse:
    try:
        res = service.submit_need_for_approval(principal, need_id)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen E — Approval Queue & NGO Approval Policy
# =============================================================================


@router.get("/approvals", response_model=ApprovalQueueListResponse)
def list_approval_queue(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    branch_id: Annotated[UUID | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ApprovalQueueListResponse:
    try:
        return service.list_approval_queue(
            principal,
            branch_id=branch_id,
            urgency=urgency,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get("/approvals/{need_id}", response_model=ApprovalDetailResponse)
def get_approval_detail(
    need_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> ApprovalDetailResponse:
    try:
        return service.get_approval_detail(principal, need_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/approvals/{need_id}/decision", response_model=ApprovalDetailResponse)
def decide_need_approval(
    need_id: UUID,
    payload: NeedApprovalDecisionRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> ApprovalDetailResponse:
    try:
        res = service.decide_need_approval(principal, need_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.patch("/approvals/{need_id}/sensitivity", response_model=ApprovalDetailResponse)
def update_need_approval_sensitivity(
    need_id: UUID,
    payload: NeedApprovalSensitivityUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> ApprovalDetailResponse:
    try:
        res = service.update_need_approval_sensitivity(principal, need_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get("/policy", response_model=NgoNeedApprovalPolicyResponse)
def get_need_approval_policy(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> NgoNeedApprovalPolicyResponse:
    try:
        return service.get_approval_policy(principal)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.put("/policy", response_model=NgoNeedApprovalPolicyResponse)
def update_need_approval_policy(
    payload: NgoNeedApprovalPolicyUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NgoNeedApprovalPolicyResponse:
    try:
        res = service.update_approval_policy(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen F — Approved Needs
# =============================================================================


@router.get("/approved", response_model=ApprovedNeedsListResponse)
def list_approved_needs(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    branch_id: Annotated[UUID | None, Query()] = None,
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ApprovedNeedsListResponse:
    try:
        return service.list_approved_needs(
            principal,
            branch_id=branch_id,
            urgency=urgency,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/approved/{need_id}/follow-up-update", response_model=NeedDraftDetailResponse
)
def apply_follow_up_update(
    need_id: UUID,
    payload: ApprovedNeedFollowUpUpdateRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> NeedDraftDetailResponse:
    try:
        res = service.apply_follow_up_update_to_approved_need(
            principal, need_id, payload
        )
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen G — Collaboration Requests
# =============================================================================


@router.get("/collaborations", response_model=CollaborationRequestListResponse)
def list_collaboration_requests(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    status_filter: Annotated[
        CollaborationRequestStatus | None, Query(alias="status")
    ] = None,
    branch_id: Annotated[UUID | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> CollaborationRequestListResponse:
    try:
        return service.list_collaboration_requests(
            principal,
            status=status_filter,
            branch_id=branch_id,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/collaborations",
    response_model=CollaborationRequestDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_collaboration_request(
    payload: CollaborationRequestCreateInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> CollaborationRequestDetailResponse:
    try:
        res = service.create_collaboration_request(principal, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get(
    "/collaborations/{request_id}", response_model=CollaborationRequestDetailResponse
)
def get_collaboration_request_detail(
    request_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> CollaborationRequestDetailResponse:
    try:
        return service.get_collaboration_request_detail(principal, request_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/collaborations/{request_id}/publish",
    response_model=CollaborationRequestDetailResponse,
)
def publish_collaboration_request(
    request_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> CollaborationRequestDetailResponse:
    try:
        res = service.publish_collaboration_request(principal, request_id)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/collaborations/{request_id}/responses/{collaboration_id}/review",
    response_model=CollaborationRequestDetailResponse,
)
def review_collaboration_request_response(
    request_id: UUID,
    collaboration_id: UUID,
    payload: CollaborationReviewRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> CollaborationRequestDetailResponse:
    try:
        res = service.review_collaboration_request_response(
            principal, request_id, collaboration_id, payload
        )
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/collaborations/{request_id}/complete",
    response_model=CollaborationRequestDetailResponse,
)
def complete_collaboration_request(
    request_id: UUID,
    payload: CollaborationRequestCompleteInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> CollaborationRequestDetailResponse:
    try:
        res = service.complete_collaboration_request(principal, request_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/collaborations/{request_id}/raise-issue",
    response_model=CollaborationRequestDetailResponse,
)
def raise_collaboration_issue(
    request_id: UUID,
    payload: CollaborationRequestIssueInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> CollaborationRequestDetailResponse:
    try:
        res = service.raise_collaboration_issue(principal, request_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


# =============================================================================
# Screen H — Need Requests (Independent Field Reporter Intake Queue)
# =============================================================================


@router.get("/requests", response_model=OfficerNeedRequestListResponse)
def list_need_requests(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    status_filter: Annotated[NeedRequestStatusFilter, Query(alias="status")] = "all",
    urgency: Annotated[NeedUrgency | None, Query()] = None,
    category: Annotated[NeedCategory | None, Query()] = None,
    distribution_mode: Annotated[NeedDistributionMode | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=150)] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> OfficerNeedRequestListResponse:
    """List independent field reporter requests ranked by urgency (Critical -> High -> Moderate -> Low)."""
    try:
        return service.list_need_requests(
            principal,
            status_filter=status_filter,
            urgency=urgency,
            category=category,
            distribution_mode=distribution_mode,
            search=search,
            skip=skip,
            limit=limit,
        )
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.get("/requests/{need_id}", response_model=OfficerNeedRequestDetailResponse)
def get_need_request_detail(
    need_id: UUID,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
) -> OfficerNeedRequestDetailResponse:
    try:
        return service.get_need_request_detail(principal, need_id)
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post("/requests/{need_id}/accept", response_model=NeedRequestAcceptResponse)
def accept_need_request(
    need_id: UUID,
    payload: NeedRequestAcceptInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    background_tasks: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
) -> NeedRequestAcceptResponse:
    """Atomically accept a reporter request and spawn a Field Submission entering the officer workflow."""
    try:
        res = service.accept_need_request(principal, need_id, payload)
        db.commit()
        bind = db.get_bind()
        for job_id in service.pending_matching_job_ids:
            background_tasks.add_task(run_matching_job_in_background, job_id, bind)
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/requests/{need_id}/inquire", response_model=OfficerNeedRequestDetailResponse
)
def request_inquiry_on_need_request(
    need_id: UUID,
    payload: NeedRequestInquiryInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> OfficerNeedRequestDetailResponse:
    """Request clarification/inquiry from the original independent reporter."""
    try:
        res = service.request_inquiry_on_need_request(principal, need_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc


@router.post(
    "/requests/{need_id}/invalid", response_model=OfficerNeedRequestDetailResponse
)
def mark_need_request_invalid(
    need_id: UUID,
    payload: NeedRequestInvalidInput,
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    service: Annotated[NeedsOfficerService, Depends(get_needs_officer_service)],
    db: Annotated[Session, Depends(get_db)],
) -> OfficerNeedRequestDetailResponse:
    """Mark an independent reporter request as invalid/rejected while preserving audit history."""
    try:
        res = service.mark_need_request_invalid(principal, need_id, payload)
        db.commit()
        return res
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        raise _map_exception(exc) from exc
