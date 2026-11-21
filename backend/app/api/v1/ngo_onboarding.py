"""FastAPI router for NGO Onboarding, Applicant Provisioning, and Verification (WP6-B)."""

import base64
import io
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_client_ip
from app.auth.exceptions import (
    DuplicateCredentialError,
    PasswordPolicyViolationError,
    RateLimitExceededError,
    TokenInvalidOrExpiredError,
)
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.onboarding.applicant_provisioner import (
    AdminVerificationDisabledError,
    EmailDeliveryUnavailableError,
)
from app.onboarding.contracts import ApplicantAccountProvisioner
from app.onboarding.dependencies import (
    get_applicant_provisioner,
    get_onboarding_service,
    get_review_service,
    require_authenticated_applicant,
    require_platform_admin,
)
from app.onboarding.review_service import (
    ApplicationReviewService,
    ReviewAuthorizationError,
    ReviewValidationError,
)
from app.onboarding.schemas import (
    ApplicantEmailVerifyRequest,
    ApplicantEmailVerifyResponse,
    ApplicantRegistrationRequest,
    ApplicantRegistrationResponse,
    ApplicationDetailResponse,
    ApplicationDraftCreateRequest,
    ApplicationDraftUpdateRequest,
    ApplicationResubmitRequest,
    ApplicationRevisionResponse,
    ApplicationSubmitRequest,
    ApplicationSummaryResponse,
    ApplicationWithdrawRequest,
    CorrectionRequestPayload,
    DocumentResponseSchema,
    DocumentUploadRequest,
    PaginatedApplicationsResponse,
    PendingApplicantVerificationItem,
    PendingApplicantVerificationListResponse,
    ReviewApproveRequest,
    ReviewRejectRequest,
)
from app.onboarding.service import (
    ApplicationAlreadySubmittedError,
    ApplicationAuthorizationError,
    ApplicationValidationError,
    NgoOnboardingService,
)
from app.onboarding.supabase_storage import StorageProviderError

router = APIRouter()


# ==============================================================================
# Applicant Account Provisioning Endpoints (Public)
# ==============================================================================


@router.post(
    "/register",
    response_model=ApplicantRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initiate Applicant Registration",
)
@router.post(
    "/auth/register",
    response_model=ApplicantRegistrationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Initiate Applicant Registration (Alias)",
    include_in_schema=False,
)
def register_applicant(
    payload: ApplicantRegistrationRequest,
    request: Request,
    session: Annotated[Session, Depends(get_db)],
    provisioner: Annotated[
        ApplicantAccountProvisioner, Depends(get_applicant_provisioner)
    ],
) -> ApplicantRegistrationResponse:
    """Initiate applicant registration and dispatch email verification challenge."""
    client_ip = get_client_ip(request)
    try:
        result = provisioner.initiate_registration(
            email=payload.email,
            password=payload.password,
            full_name=payload.full_name,
            phone=payload.phone,
            client_ip=client_ip,
        )
        session.commit()
        return ApplicantRegistrationResponse(
            success=result.success,
            email=result.email,
            message=result.message,
            debug_raw_token=result.debug_raw_token,
            verification_mode=result.verification_mode,
        )
    except EmailDeliveryUnavailableError as exc:
        session.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": str(exc),
                "error_code": "VERIFICATION_UNAVAILABLE",
            },
            headers={"X-UniteCare-Error-Code": "VERIFICATION_UNAVAILABLE"},
        )
    except PasswordPolicyViolationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except RateLimitExceededError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.post(
    "/verify-email",
    response_model=ApplicantEmailVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Applicant Email and Provision Canonical Account",
)
@router.post(
    "/auth/verify-email",
    response_model=ApplicantEmailVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Applicant Email and Provision Canonical Account (Alias)",
    include_in_schema=False,
)
def verify_applicant_email(
    payload: ApplicantEmailVerifyRequest,
    session: Annotated[Session, Depends(get_db)],
    provisioner: Annotated[
        ApplicantAccountProvisioner, Depends(get_applicant_provisioner)
    ],
) -> ApplicantEmailVerifyResponse:
    """Redeem email verification token, create canonical UserAccount, and initialize password."""
    try:
        result = provisioner.verify_email_and_provision_account(raw_token=payload.token)
        session.commit()
        return ApplicantEmailVerifyResponse(
            success=result.success,
            user_id=result.user_id,
            email=result.email,
            message=result.message,
        )
    except TokenInvalidOrExpiredError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except DuplicateCredentialError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


# ==============================================================================
# Applicant NGO Application Endpoints (Authenticated Applicant)
# ==============================================================================


@router.get(
    "/applications/mine",
    response_model=list[ApplicationSummaryResponse],
    summary="List Applicant's Own NGO Applications",
)
def list_my_applications(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> list[ApplicationSummaryResponse]:
    """Return all applications created by the authenticated applicant."""
    apps = service.list_own_applications(applicant_user_id=principal.user_id)
    return [ApplicationSummaryResponse.model_validate(app) for app in apps]


@router.post(
    "/applications",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Draft NGO Application",
)
def create_draft_application(
    payload: ApplicationDraftCreateRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Initialize a new NGO draft application."""
    try:
        app = service.create_draft_application(
            applicant_user_id=principal.user_id,
            legal_name=payload.legal_name,
            display_name=payload.display_name,
            ngo_category=payload.ngo_category,
            registration_number=payload.registration_number,
            registration_date=payload.registration_date,
            official_email=payload.official_email,
            official_phone=payload.official_phone,
            website_url=payload.website_url,
            address_line1=payload.address_line1,
            address_line2=payload.address_line2,
            city=payload.city,
            district=payload.district,
            state=payload.state,
            postal_code=payload.postal_code,
            country=payload.country,
            mission_statement=payload.mission_statement,
            assistance_categories=payload.assistance_categories,
            areas_of_operation=payload.areas_of_operation,
            primary_representative_name=payload.primary_representative_name,
            primary_representative_designation=payload.primary_representative_designation,
            primary_representative_email=payload.primary_representative_email,
            primary_representative_phone=payload.primary_representative_phone,
            previous_application_id=payload.previous_application_id,
        )
        session.commit()
        return ApplicationDetailResponse.model_validate(app)
    except ApplicationValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.get(
    "/applications/{application_id}",
    response_model=ApplicationDetailResponse,
    summary="Get NGO Application Detail",
)
def get_application_detail(
    application_id: UUID,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> ApplicationDetailResponse:
    """Retrieve application details (applicant can access only own; admin can access all)."""
    is_admin = principal.has_role("platform_admin")
    try:
        app = service.get_application(
            application_id=application_id,
            requesting_user_id=principal.user_id,
            is_platform_admin=is_admin,
        )
        return ApplicationDetailResponse.model_validate(app)
    except ApplicationAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.put(
    "/applications/{application_id}",
    response_model=ApplicationDetailResponse,
    summary="Save Draft Updates",
)
def update_draft_application(
    application_id: UUID,
    payload: ApplicationDraftUpdateRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Update fields on an in-progress draft or correction-requested application."""
    try:
        app = service.update_draft_application(
            application_id=application_id,
            applicant_user_id=principal.user_id,
            updates=payload.model_dump(exclude_unset=True),
        )
        session.commit()
        return ApplicationDetailResponse.model_validate(app)
    except ApplicationAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.post(
    "/applications/{application_id}/documents",
    response_model=DocumentResponseSchema,
    status_code=status.HTTP_201_CREATED,
    summary="Upload Compliance Document",
)
def upload_document(
    application_id: UUID,
    payload: DocumentUploadRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> DocumentResponseSchema:
    """Upload and validate compliance document metadata."""
    try:
        content = base64.b64decode(payload.file_content_base64)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 encoding for document content.",
        ) from exc

    try:
        doc = service.upload_document(
            application_id=application_id,
            applicant_user_id=principal.user_id,
            document_type=payload.document_type,
            filename=payload.file_name,
            file_content=content,
            mime_type=payload.mime_type,
        )
        session.commit()
        return DocumentResponseSchema.model_validate(doc)
    except ApplicationAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, ValueError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except StorageProviderError:
        session.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": "Document storage service is temporarily unavailable. Please try again shortly.",
                "error_code": "DOCUMENT_STORAGE_UNAVAILABLE",
            },
            headers={"X-UniteCare-Error-Code": "DOCUMENT_STORAGE_UNAVAILABLE"},
        )
    except Exception:
        session.rollback()
        raise


@router.delete(
    "/applications/{application_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete Uploaded Document",
)
def delete_document(
    application_id: UUID,
    document_id: UUID,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> None:
    """Delete an uploaded document while in draft."""
    try:
        service.delete_document(
            application_id=application_id,
            document_id=document_id,
            applicant_user_id=principal.user_id,
        )
        session.commit()
    except ApplicationAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except StorageProviderError:
        session.rollback()
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": "Document storage service is temporarily unavailable. Please try again shortly.",
                "error_code": "DOCUMENT_STORAGE_UNAVAILABLE",
            },
            headers={"X-UniteCare-Error-Code": "DOCUMENT_STORAGE_UNAVAILABLE"},
        )
    except Exception:
        session.rollback()
        raise


@router.get(
    "/applications/{application_id}/documents/{document_id}/download",
    summary="Download Compliance Document",
)
def download_document(
    application_id: UUID,
    document_id: UUID,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> StreamingResponse:
    """Authorized download of document bytes."""
    is_admin = principal.has_role("platform_admin")
    try:
        content, filename, mime_type = service.download_document(
            application_id=application_id,
            document_id=document_id,
            requesting_user_id=principal.user_id,
            is_platform_admin=is_admin,
        )
        return StreamingResponse(
            io.BytesIO(content),
            media_type=mime_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ApplicationAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StorageProviderError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "detail": "Document storage service is temporarily unavailable. Please try again shortly.",
                "error_code": "DOCUMENT_STORAGE_UNAVAILABLE",
            },
            headers={"X-UniteCare-Error-Code": "DOCUMENT_STORAGE_UNAVAILABLE"},
        )


@router.post(
    "/applications/{application_id}/submit",
    response_model=ApplicationRevisionResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit Application for Review",
)
def submit_application(
    application_id: UUID,
    payload: ApplicationSubmitRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRevisionResponse:
    """Submit draft application, freezing revision 1 snapshot."""
    try:
        revision = service.submit_application(
            application_id=application_id,
            applicant_user_id=principal.user_id,
            submission_notes=payload.submission_notes,
        )
        session.commit()
        return ApplicationRevisionResponse.model_validate(revision)
    except ApplicationAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationAlreadySubmittedError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.post(
    "/applications/{application_id}/resubmit",
    response_model=ApplicationRevisionResponse,
    status_code=status.HTTP_200_OK,
    summary="Resubmit Application After Corrections",
)
def resubmit_application(
    application_id: UUID,
    payload: ApplicationResubmitRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRevisionResponse:
    """Resubmit corrected application, creating a new revision snapshot."""
    try:
        revision = service.resubmit_application(
            application_id=application_id,
            applicant_user_id=principal.user_id,
            submission_notes=payload.submission_notes,
        )
        session.commit()
        return ApplicationRevisionResponse.model_validate(revision)
    except ApplicationAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationAlreadySubmittedError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.post(
    "/applications/{application_id}/withdraw",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Withdraw Application",
)
def withdraw_application(
    application_id: UUID,
    payload: ApplicationWithdrawRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Withdraw an in-progress application."""
    try:
        app = service.withdraw_application(
            application_id=application_id,
            applicant_user_id=principal.user_id,
            reason=payload.reason,
        )
        session.commit()
        return ApplicationDetailResponse.model_validate(app)
    except ApplicationAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


# ==============================================================================
# Platform Admin Controlled Applicant Verification (Non-Production Only)
# ==============================================================================


@router.get(
    "/admin/pending-applicants",
    response_model=PendingApplicantVerificationListResponse,
    summary="List Pending Applicant Verifications (Non-Production Only)",
)
def list_pending_applicant_verifications(
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    provisioner: Annotated[
        ApplicantAccountProvisioner, Depends(get_applicant_provisioner)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> PendingApplicantVerificationListResponse:
    """List pending applicant account verifications when controlled staging mode is enabled."""
    if not settings.can_use_admin_applicant_verification:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "detail": "Admin-assisted applicant verification is disabled in this environment.",
                "error_code": "ADMIN_VERIFICATION_DISABLED",
            },
            headers={"X-UniteCare-Error-Code": "ADMIN_VERIFICATION_DISABLED"},
        )
    try:
        items = provisioner.list_pending_verifications()
        return PendingApplicantVerificationListResponse(
            enabled=True,
            items=[
                PendingApplicantVerificationItem.model_validate(item) for item in items
            ],
        )
    except AdminVerificationDisabledError as exc:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "detail": str(exc),
                "error_code": "ADMIN_VERIFICATION_DISABLED",
            },
            headers={"X-UniteCare-Error-Code": "ADMIN_VERIFICATION_DISABLED"},
        )


@router.post(
    "/admin/pending-applicants/{challenge_id}/verify",
    response_model=ApplicantEmailVerifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Verify Pending Applicant Account (Non-Production Only)",
)
def admin_verify_pending_applicant(
    challenge_id: UUID,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    session: Annotated[Session, Depends(get_db)],
    provisioner: Annotated[
        ApplicantAccountProvisioner, Depends(get_applicant_provisioner)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicantEmailVerifyResponse:
    """Verify a pending applicant registration in controlled non-production environments."""
    if not settings.can_use_admin_applicant_verification:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "detail": "Admin-assisted applicant verification is disabled in this environment.",
                "error_code": "ADMIN_VERIFICATION_DISABLED",
            },
            headers={"X-UniteCare-Error-Code": "ADMIN_VERIFICATION_DISABLED"},
        )
    try:
        result = provisioner.admin_verify_and_provision_account(
            challenge_id,
            reviewer_user_id=admin.user_id,
        )
        session.commit()
        return ApplicantEmailVerifyResponse(
            success=result.success,
            user_id=result.user_id,
            email=result.email,
            message=result.message,
        )
    except AdminVerificationDisabledError as exc:
        session.rollback()
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={
                "detail": str(exc),
                "error_code": "ADMIN_VERIFICATION_DISABLED",
            },
            headers={"X-UniteCare-Error-Code": "ADMIN_VERIFICATION_DISABLED"},
        )
    except TokenInvalidOrExpiredError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except DuplicateCredentialError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


# ==============================================================================
# Platform Admin Verification Workspace Endpoints
# ==============================================================================


@router.get(
    "/admin/applications",
    response_model=PaginatedApplicationsResponse,
    summary="List NGO Applications for Verification Review",
)
def list_applications_for_review(
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    review_service: Annotated[ApplicationReviewService, Depends(get_review_service)],
    status: str | None = Query(default=None),
    category: str | None = Query(default=None),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    search: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedApplicationsResponse:
    """List applications with server-side pagination and filters for Platform Admins."""
    items, total = review_service.list_applications(
        status=status,
        category=category,
        state=state,
        district=district,
        search=search,
        page=page,
        page_size=page_size,
    )
    total_pages = max(1, (total + page_size - 1) // page_size)
    return PaginatedApplicationsResponse(
        items=[ApplicationSummaryResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/admin/applications/{application_id}",
    response_model=ApplicationDetailResponse,
    summary="Retrieve Full Review Bundle",
)
def get_application_review_bundle(
    application_id: UUID,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    review_service: Annotated[ApplicationReviewService, Depends(get_review_service)],
) -> ApplicationDetailResponse:
    """Retrieve full application bundle including revisions, documents, reviews, and duplicates."""
    try:
        app = review_service.get_application_review_bundle(application_id)
        return ApplicationDetailResponse.model_validate(app)
    except ReviewValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/admin/applications/{application_id}/approve",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Approve NGO Application",
)
def approve_application(
    application_id: UUID,
    payload: ReviewApproveRequest,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    review_service: Annotated[ApplicationReviewService, Depends(get_review_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Approve application, setting status to approved and organization to verified."""
    try:
        app = review_service.approve_application(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
            decision_reason=payload.decision_reason,
            review_checklist=payload.review_checklist,
        )
        session.commit()
        return ApplicationDetailResponse.model_validate(app)
    except ReviewAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ReviewValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.post(
    "/admin/applications/{application_id}/request-correction",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Request Corrections on Application",
)
def request_application_correction(
    application_id: UUID,
    payload: CorrectionRequestPayload,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    review_service: Annotated[ApplicationReviewService, Depends(get_review_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Request itemized corrections from applicant."""
    try:
        app = review_service.request_correction(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
            general_comments=payload.general_comments,
            requested_changes=[item.model_dump() for item in payload.requested_changes],
        )
        session.commit()
        return ApplicationDetailResponse.model_validate(app)
    except ReviewAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ReviewValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise


@router.post(
    "/admin/applications/{application_id}/reject",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Reject NGO Application",
)
def reject_application(
    application_id: UUID,
    payload: ReviewRejectRequest,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    review_service: Annotated[ApplicationReviewService, Depends(get_review_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Formally reject NGO application with recorded reasoning."""
    try:
        app = review_service.reject_application(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
            rejection_reason=payload.rejection_reason,
        )
        session.commit()
        return ApplicationDetailResponse.model_validate(app)
    except ReviewAuthorizationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ReviewValidationError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except Exception:
        session.rollback()
        raise
