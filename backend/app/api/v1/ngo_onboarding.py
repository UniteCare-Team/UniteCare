"""FastAPI router for NGO Onboarding, Applicant Provisioning, and Verification (WP6-B)."""

import base64
import io
import logging
from dataclasses import asdict
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.auth import _issue_web_session
from app.api.v1.governance import _map_governance_exception
from app.auth.contracts import SessionIssuer, SessionRevoker
from app.auth.dependencies import (
    get_client_ip,
    get_session_issuer,
    get_session_revoker,
)
from app.auth.exceptions import (
    DuplicateCredentialError,
    PasswordPolicyViolationError,
    RateLimitExceededError,
    TokenInvalidOrExpiredError,
)
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.governance.dependencies import get_governance_service
from app.governance.exceptions import (
    DuplicateMembershipRequestError,
    GovernanceError,
)
from app.governance.schemas import (
    MembershipRequestListResponse,
    MembershipRequestResponse,
)
from app.governance.service import GovernanceService
from app.identity import (
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    InvalidIdentifierError,
    ScopeContext,
    ScopeType,
    normalize_email,
)
from app.identity.contracts import AuthenticatedPrincipal
from app.onboarding.applicant_provisioner import (
    ExistingAccountSignInRequiredError,
    OnboardingApplicantProvisioner,
)
from app.onboarding.contracts import ApplicantAccountProvisioner
from app.onboarding.dashboard_service import (
    DashboardAuthorizationError,
    DashboardNotFoundError,
    NgoDashboardService,
)
from app.onboarding.dependencies import (
    get_applicant_provisioner,
    get_dashboard_service,
    get_file_storage,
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
    DocumentReplaceRequest,
    DocumentResponseSchema,
    DocumentSignedUrlResponse,
    DocumentUploadRequest,
    EligibleOrganizationItem,
    EligibleOrganizationListResponse,
    FirstTimeNgoRegistrationRequest,
    IntegratedMembershipRequestCreate,
    NgoDashboardResponse,
    PaginatedApplicationsResponse,
    ReviewApproveRequest,
    ReviewRejectRequest,
    StorageHealthResponse,
)
from app.onboarding.service import (
    ApplicationAlreadySubmittedError,
    ApplicationAuthorizationError,
    ApplicationValidationError,
    DuplicateActiveOrganizationError,
    NgoOnboardingService,
)
from app.onboarding.supabase_storage import (
    StorageConfigurationError,
    StorageProviderError,
    SupabaseFileStorage,
)
from app.organizations.dependencies import get_organization_service
from app.organizations.service import OrganizationService
from app.sessions.dependencies import get_optional_principal

router = APIRouter()


def _storage_error_response(
    exc: StorageProviderError,
    *,
    preserve_existing_hint: bool = False,
) -> JSONResponse:
    """Build a sanitized, structured HTTP response for storage provider/config errors."""
    detail = exc.user_message
    if preserve_existing_hint and exc.http_status >= 500:
        detail = f"{detail} Your existing document remains safely stored."
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "detail": detail,
            "error_code": exc.error_code,
        },
        headers={"X-UniteCare-Error-Code": exc.error_code},
    )


def _metadata_persistence_error_response() -> JSONResponse:
    """Return a structured, secret-free response when DB metadata persistence fails."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "detail": (
                "Document metadata could not be saved. Any uploaded file was rolled back safely; "
                "please try again."
            ),
            "error_code": "DOCUMENT_METADATA_PERSISTENCE_FAILED",
        },
        headers={"X-UniteCare-Error-Code": "DOCUMENT_METADATA_PERSISTENCE_FAILED"},
    )


# ==============================================================================
# Organization-First Public NGO Discovery & Unified Registration Endpoints
# ==============================================================================


@router.get(
    "/organizations",
    response_model=EligibleOrganizationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Verified Active NGOs for Path A Membership Selection (Public)",
)
def list_eligible_onboarding_organizations(
    org_service: Annotated[OrganizationService, Depends(get_organization_service)],
    search: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> EligibleOrganizationListResponse:
    """Return minimal public identifying fields for verified, active NGOs."""
    items, total = org_service.list_eligible_organizations_for_joining(
        search=search,
        category=category,
        skip=skip,
        limit=limit,
    )
    return EligibleOrganizationListResponse(
        items=[EligibleOrganizationItem(**item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.post(
    "/membership-requests",
    response_model=MembershipRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Membership Request to Join an Existing NGO (Path A)",
)
def submit_membership_request_to_join_ngo(
    payload: IntegratedMembershipRequestCreate,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ],
    provisioner: Annotated[
        OnboardingApplicantProvisioner, Depends(get_applicant_provisioner)
    ],
    governance_service: Annotated[GovernanceService, Depends(get_governance_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MembershipRequestResponse | JSONResponse:
    """Apply to join a verified, active NGO (Path A).

    - When unauthenticated: creates the individual account + Argon2id password credential
      and submits the membership request atomically, issuing an authenticated web session.
      If the email already belongs to an existing account, returns 409 Conflict directing
      the person to sign in with their existing account without overwriting credentials.
    - When already authenticated: uses the caller's existing account to submit the request.
    """
    client_ip = get_client_ip(request)
    identity_service = IdentityService(session)
    created_new_account = False
    identifier = None

    try:
        if principal is not None:
            user = identity_service.get_user(principal.user_id, raise_if_missing=True)
            assert user is not None

            email_identifiers = identity_service.repository.list_user_identifiers(
                user.id,
                identifier_type=IdentifierType.EMAIL,
            )
            user_emails = {i.normalized_value for i in email_identifiers}
            primary_email = next(
                (i.normalized_value for i in email_identifiers if i.is_primary),
                email_identifiers[0].normalized_value if email_identifiers else None,
            )

            submitted_raw_email = (payload.applicant_email or "").strip()
            if submitted_raw_email:
                try:
                    submitted_email = normalize_email(submitted_raw_email)
                except InvalidIdentifierError as exc:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid email address: {exc}",
                    ) from exc

                if user_emails and submitted_email not in user_emails:
                    session.rollback()
                    return JSONResponse(
                        status_code=status.HTTP_409_CONFLICT,
                        content={
                            "detail": (
                                f"You are currently signed in as {primary_email}, which does not "
                                f"match '{submitted_email}'. Please sign out first to submit an "
                                "application for a different email address, or submit using your "
                                "signed-in account."
                            ),
                            "error_code": "SIGNED_IN_ACCOUNT_MISMATCH",
                        },
                        headers={
                            "X-UniteCare-Error-Code": "SIGNED_IN_ACCOUNT_MISMATCH"
                        },
                    )

                if not user_emails:
                    existing_owner = identity_service.find_user_by_identifier(
                        IdentifierType.EMAIL,
                        submitted_email,
                        require_verified=False,
                    )
                    if existing_owner is not None and existing_owner[0].id != user.id:
                        session.rollback()
                        return JSONResponse(
                            status_code=status.HTTP_409_CONFLICT,
                            content={
                                "detail": (
                                    f"You are currently signed in to a different account that does "
                                    f"not own '{submitted_email}'. Please sign out first and sign in "
                                    "with the matching account to submit this application."
                                ),
                                "error_code": "SIGNED_IN_ACCOUNT_MISMATCH",
                            },
                            headers={
                                "X-UniteCare-Error-Code": "SIGNED_IN_ACCOUNT_MISMATCH"
                            },
                        )

                applicant_email = submitted_email
            else:
                applicant_email = primary_email or ""

            if not applicant_email:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="An email address is required to submit a membership request.",
                )

            if not user.full_name and payload.applicant_full_name:
                user.full_name = payload.applicant_full_name.strip()
            applicant_user_id = user.id
        else:
            if not payload.applicant_email or not payload.password:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Email address and password are required when applying without an active session.",
                )
            user, identifier = provisioner.provision_or_require_existing_sign_in(
                email=payload.applicant_email,
                password=payload.password,
                full_name=payload.applicant_full_name,
                phone=payload.applicant_phone,
                client_ip=client_ip,
            )
            applicant_user_id = user.id
            applicant_email = identifier.normalized_value
            created_new_account = True

        dto = governance_service.submit_membership_request(
            organization_id=payload.organization_id,
            applicant_user_id=applicant_user_id,
            applicant_full_name=payload.applicant_full_name,
            applicant_email=applicant_email,
            applicant_phone=payload.applicant_phone,
            requested_role=payload.requested_role,
            branch_id=payload.branch_id,
            message=payload.message,
        )

        if created_new_account:
            new_principal = identity_service.build_authenticated_principal(
                applicant_user_id,
                verified_identifier=identifier,
                allow_unverified_identifier=True,
            )
            _issue_web_session(
                new_principal,
                session_issuer,
                session_revoker,
                response,
                session,
                settings,
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent"),
            )
        else:
            session.commit()

        return MembershipRequestResponse(**asdict(dto))
    except ExistingAccountSignInRequiredError as exc:
        session.rollback()
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": str(exc),
                "error_code": "EXISTING_ACCOUNT_SIGN_IN_REQUIRED",
            },
            headers={"X-UniteCare-Error-Code": "EXISTING_ACCOUNT_SIGN_IN_REQUIRED"},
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
    except DuplicateMembershipRequestError as exc:
        session.rollback()
        if exc.error_code:
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content={
                    "detail": str(exc),
                    "error_code": exc.error_code,
                },
                headers={"X-UniteCare-Error-Code": exc.error_code},
            )
        raise _map_governance_exception(exc) from exc
    except GovernanceError as exc:
        session.rollback()
        raise _map_governance_exception(exc) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except HTTPException:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


@router.get(
    "/membership-requests/mine",
    response_model=MembershipRequestListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Caller's Own NGO Membership Requests",
)
def list_my_membership_requests(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    governance_service: Annotated[GovernanceService, Depends(get_governance_service)],
) -> MembershipRequestListResponse:
    """Return all NGO membership requests submitted by the authenticated user."""
    items = governance_service.list_my_membership_requests(
        applicant_user_id=principal.user_id
    )
    return MembershipRequestListResponse(
        items=[MembershipRequestResponse(**asdict(r)) for r in items],
        total=len(items),
    )


@router.post(
    "/register-ngo",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a New NGO and Initial Administrator Atomically (Path B)",
)
def register_first_time_ngo(
    payload: FirstTimeNgoRegistrationRequest,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    principal: Annotated[
        AuthenticatedPrincipal | None, Depends(get_optional_principal)
    ],
    provisioner: Annotated[
        OnboardingApplicantProvisioner, Depends(get_applicant_provisioner)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session_issuer: Annotated[SessionIssuer, Depends(get_session_issuer)],
    session_revoker: Annotated[SessionRevoker, Depends(get_session_revoker)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationDetailResponse | JSONResponse:
    """Atomically register a new NGO, create/link its initial administrator, and submit or save draft (Path B).

    - Executes inside a single transaction with compensating storage deletion so any failure
      leaves zero partial accounts, zero orphan organizations, and zero leaked storage objects.
    - Links the initial administrator via OrganizationOwner(is_primary_representative=True)
      and UserRoleGrant(NGO_OWNER) while keeping Organization.status='pending' until
      Platform Admin approval.
    """
    client_ip = get_client_ip(request)
    identity_service = IdentityService(session)
    created_new_account = False
    identifier = None
    uploaded_storage_paths: list[str] = []

    def _compensate_uploaded_files() -> None:
        for storage_path in uploaded_storage_paths:
            try:
                service._storage.delete_file(storage_path)
            except OSError, RuntimeError, StorageProviderError:
                logging.getLogger("unitecare.onboarding").warning(
                    "Failed to delete compensated storage object path=%s after rollback",
                    storage_path,
                )

    try:
        # Reject duplicate registration against an already verified, active NGO
        dup_check = getattr(
            service._org_core,
            "has_active_organization_with_registration_number",
            None,
        )
        if callable(dup_check) and dup_check(payload.registration_number):
            raise DuplicateActiveOrganizationError(
                "An active, verified NGO with this registration number already exists on UniteCare. "
                "Please apply to join the existing organization instead."
            )

        if principal is not None:
            user = identity_service.get_user(principal.user_id, raise_if_missing=True)
            assert user is not None
            if not user.full_name and payload.primary_representative_name:
                user.full_name = payload.primary_representative_name.strip()
            founder_user_id = user.id
        else:
            if not payload.password:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Initial administrator login password is required when registering without an active session.",
                )
            user, identifier = provisioner.provision_or_require_existing_sign_in(
                email=payload.primary_representative_email,
                password=payload.password,
                full_name=payload.primary_representative_name,
                phone=payload.primary_representative_phone,
                client_ip=client_ip,
            )
            founder_user_id = user.id
            created_new_account = True

        app = service.create_draft_application(
            applicant_user_id=founder_user_id,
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

        for doc_payload in payload.documents:
            try:
                content = base64.b64decode(doc_payload.file_content_base64)
            except Exception as exc:
                raise ApplicationValidationError(
                    f"Invalid base64 encoding for document '{doc_payload.file_name}'."
                ) from exc

            service.upload_document(
                application_id=app.id,
                applicant_user_id=founder_user_id,
                document_type=doc_payload.document_type,
                filename=doc_payload.file_name,
                file_content=content,
                mime_type=doc_payload.mime_type,
            )
            if service.last_uploaded_new_storage_path:
                uploaded_storage_paths.append(service.last_uploaded_new_storage_path)

        session.flush()
        session.expire(app)

        if payload.submit_immediately:
            service.submit_application(
                application_id=app.id,
                applicant_user_id=founder_user_id,
                submission_notes=payload.submission_notes,
            )
            session.flush()
            session.expire(app)

        refreshed_app = service.get_application(
            application_id=app.id,
            requesting_user_id=founder_user_id,
        )
        result_schema = ApplicationDetailResponse.model_validate(refreshed_app)
        result_schema.duplicate_candidates = []
        storage_provider = getattr(service._storage, "provider_name", None)
        storage_bucket = getattr(service._storage, "bucket_name", None)
        for d in result_schema.documents:
            d.storage_provider = storage_provider
            d.storage_bucket = storage_bucket

        if created_new_account:
            active_scope = (
                ScopeContext(
                    scope_type=ScopeType.ORGANIZATION,
                    scope_id=refreshed_app.organization_id,
                )
                if refreshed_app.organization_id is not None
                else None
            )
            new_principal = identity_service.build_authenticated_principal(
                founder_user_id,
                verified_identifier=identifier,
                active_scope=active_scope,
                allow_unverified_identifier=True,
            )
            _issue_web_session(
                new_principal,
                session_issuer,
                session_revoker,
                response,
                session,
                settings,
                ip_address=client_ip,
                user_agent=request.headers.get("user-agent"),
            )
        else:
            session.commit()

        return result_schema
    except DuplicateActiveOrganizationError as exc:
        session.rollback()
        _compensate_uploaded_files()
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": str(exc),
                "error_code": "DUPLICATE_ORGANIZATION_REGISTRATION",
            },
            headers={"X-UniteCare-Error-Code": "DUPLICATE_ORGANIZATION_REGISTRATION"},
        )
    except ExistingAccountSignInRequiredError as exc:
        session.rollback()
        _compensate_uploaded_files()
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "detail": str(exc),
                "error_code": "EXISTING_ACCOUNT_SIGN_IN_REQUIRED",
            },
            headers={"X-UniteCare-Error-Code": "EXISTING_ACCOUNT_SIGN_IN_REQUIRED"},
        )
    except PasswordPolicyViolationError as exc:
        session.rollback()
        _compensate_uploaded_files()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc
    except RateLimitExceededError as exc:
        session.rollback()
        _compensate_uploaded_files()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        session.rollback()
        _compensate_uploaded_files()
        return _storage_error_response(exc)
    except (ApplicationValidationError, ValueError) as exc:
        session.rollback()
        _compensate_uploaded_files()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except SQLAlchemyError:
        session.rollback()
        _compensate_uploaded_files()
        logging.getLogger("unitecare.onboarding").exception(
            "Database error during atomic NGO registration"
        )
        return _metadata_persistence_error_response()
    except HTTPException:
        session.rollback()
        _compensate_uploaded_files()
        raise
    except Exception:
        session.rollback()
        _compensate_uploaded_files()
        raise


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
    """Create canonical applicant account immediately for direct sign-in."""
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
            email_verified=result.email_verified,
            debug_raw_token=result.debug_raw_token,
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
# Individual NGO Dashboard Endpoint (Authenticated NGO / Applicant)
# ==============================================================================


@router.get(
    "/dashboard",
    response_model=NgoDashboardResponse,
    summary="Get Authenticated User's Individual NGO Dashboard",
)
def get_my_ngo_dashboard(
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    dashboard_service: Annotated[NgoDashboardService, Depends(get_dashboard_service)],
    organization_id: Annotated[UUID | None, Query()] = None,
) -> NgoDashboardResponse:
    """Return the strictly scoped individual NGO dashboard for the authenticated user."""
    try:
        return dashboard_service.get_dashboard(
            principal,
            organization_id=organization_id,
        )
    except DashboardAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except DashboardNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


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


def _is_verified_platform_admin(principal: AuthenticatedPrincipal) -> bool:
    """Return True only when principal holds PLATFORM_ADMIN with verified AAL2 MFA."""
    return (
        principal.has_role("platform_admin")
        and principal.assurance_level == AuthAssuranceLevel.AAL2
        and principal.mfa_verified
    )


def _enrich_document_schema(
    doc_schema: DocumentResponseSchema,
    service: NgoOnboardingService,
) -> DocumentResponseSchema:
    doc_schema.storage_provider = getattr(service._storage, "provider_name", None)
    doc_schema.storage_bucket = getattr(service._storage, "bucket_name", None)
    return doc_schema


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
    """Retrieve application details (applicant can access only own; AAL2 admin can access all)."""
    is_admin = _is_verified_platform_admin(principal)
    try:
        app = service.get_application(
            application_id=application_id,
            requesting_user_id=principal.user_id,
            is_platform_admin=is_admin,
        )
        result = ApplicationDetailResponse.model_validate(app)
        if not is_admin:
            result.duplicate_candidates = []
        for doc in result.documents:
            _enrich_document_schema(doc, service)
        return result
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
) -> DocumentResponseSchema | JSONResponse:
    """Upload and validate compliance document atomically with rollback compensation."""
    try:
        content = base64.b64decode(payload.file_content_base64)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 encoding for document content.",
        ) from exc

    newly_uploaded_path: str | None = None
    try:
        doc = service.upload_document(
            application_id=application_id,
            applicant_user_id=principal.user_id,
            document_type=payload.document_type,
            filename=payload.file_name,
            file_content=content,
            mime_type=payload.mime_type,
            replace_existing=payload.replace_existing,
            defer_old_file_cleanup=True,
        )
        newly_uploaded_path = service.last_uploaded_new_storage_path
        result = _enrich_document_schema(
            DocumentResponseSchema.model_validate(doc), service
        )
        session.commit()
        service.cleanup_deferred_files()
        return result
    except ApplicationAuthorizationError as exc:
        session.rollback()
        service.discard_deferred_files()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, ValueError) as exc:
        session.rollback()
        service.discard_deferred_files()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        session.rollback()
        service.discard_deferred_files()
        return _storage_error_response(exc)
    except SQLAlchemyError:
        session.rollback()
        service.discard_deferred_files()
        if newly_uploaded_path:
            try:
                service._storage.delete_file(newly_uploaded_path)
            except OSError, RuntimeError, StorageProviderError:
                logging.getLogger("unitecare.onboarding").warning(
                    "Failed compensating storage delete path=%s after DB persistence failure",
                    newly_uploaded_path,
                )
        logging.getLogger("unitecare.onboarding").exception(
            "Database metadata persistence failed for document upload application_id=%s",
            application_id,
        )
        return _metadata_persistence_error_response()
    except Exception:
        session.rollback()
        service.discard_deferred_files()
        if newly_uploaded_path:
            try:
                service._storage.delete_file(newly_uploaded_path)
            except OSError, RuntimeError, StorageProviderError:
                logging.getLogger("unitecare.onboarding").warning(
                    "Failed compensating storage delete path=%s after commit failure",
                    newly_uploaded_path,
                )
        raise


@router.put(
    "/applications/{application_id}/documents/{document_id}",
    response_model=DocumentResponseSchema,
    status_code=status.HTTP_200_OK,
    summary="Atomically Replace Compliance Document",
)
def replace_document(
    application_id: UUID,
    document_id: UUID,
    payload: DocumentReplaceRequest,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> DocumentResponseSchema | JSONResponse:
    """Upload replacement document first and swap metadata atomically without losing existing document on failure."""
    try:
        content = base64.b64decode(payload.file_content_base64)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid base64 encoding for document content.",
        ) from exc

    newly_uploaded_path: str | None = None
    try:
        doc = service.replace_document(
            application_id=application_id,
            document_id=document_id,
            applicant_user_id=principal.user_id,
            filename=payload.file_name,
            file_content=content,
            mime_type=payload.mime_type,
            defer_old_file_cleanup=True,
        )
        newly_uploaded_path = service.last_uploaded_new_storage_path
        result = _enrich_document_schema(
            DocumentResponseSchema.model_validate(doc), service
        )
        session.commit()
        service.cleanup_deferred_files()
        return result
    except ApplicationAuthorizationError as exc:
        session.rollback()
        service.discard_deferred_files()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, ValueError) as exc:
        session.rollback()
        service.discard_deferred_files()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        session.rollback()
        service.discard_deferred_files()
        return _storage_error_response(exc, preserve_existing_hint=True)
    except SQLAlchemyError:
        session.rollback()
        service.discard_deferred_files()
        if newly_uploaded_path:
            try:
                service._storage.delete_file(newly_uploaded_path)
            except OSError, RuntimeError, StorageProviderError:
                logging.getLogger("unitecare.onboarding").warning(
                    "Failed compensating storage delete path=%s after DB replace failure",
                    newly_uploaded_path,
                )
        logging.getLogger("unitecare.onboarding").exception(
            "Database metadata persistence failed for document replacement application_id=%s",
            application_id,
        )
        return _metadata_persistence_error_response()
    except Exception:
        session.rollback()
        service.discard_deferred_files()
        if newly_uploaded_path:
            try:
                service._storage.delete_file(newly_uploaded_path)
            except OSError, RuntimeError, StorageProviderError:
                logging.getLogger("unitecare.onboarding").warning(
                    "Failed compensating storage delete path=%s after replace failure",
                    newly_uploaded_path,
                )
        raise


@router.delete(
    "/applications/{application_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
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
) -> Response:
    """Delete an uploaded document while in editable state."""
    try:
        service.delete_document(
            application_id=application_id,
            document_id=document_id,
            applicant_user_id=principal.user_id,
            defer_file_cleanup=True,
        )
        session.commit()
        service.cleanup_deferred_files()
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except ApplicationAuthorizationError as exc:
        session.rollback()
        service.discard_deferred_files()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except ApplicationValidationError as exc:
        session.rollback()
        service.discard_deferred_files()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        session.rollback()
        service.discard_deferred_files()
        return _storage_error_response(exc)
    except Exception:
        session.rollback()
        service.discard_deferred_files()
        raise


@router.get(
    "/applications/{application_id}/documents/{document_id}/signed-url",
    response_model=DocumentSignedUrlResponse,
    summary="Generate Short-Lived Authorized Document Download URL",
)
def get_document_signed_url(
    application_id: UUID,
    document_id: UUID,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    expires_in: Annotated[int, Query(ge=30, le=900)] = 300,
) -> DocumentSignedUrlResponse | JSONResponse:
    """Return a short-lived signed URL (for private cloud storage) or authenticated download endpoint."""
    is_admin = _is_verified_platform_admin(principal)
    try:
        signed_url, file_name, ttl = service.generate_document_signed_url(
            application_id=application_id,
            document_id=document_id,
            requesting_user_id=principal.user_id,
            is_platform_admin=is_admin,
            expires_in=expires_in,
        )
        if signed_url:
            return DocumentSignedUrlResponse(
                document_id=document_id,
                file_name=file_name,
                download_url=signed_url,
                expires_in_seconds=ttl,
                is_direct_signed_url=True,
            )
        return DocumentSignedUrlResponse(
            document_id=document_id,
            file_name=file_name,
            download_url=f"/api/v1/onboarding/applications/{application_id}/documents/{document_id}/download",
            expires_in_seconds=ttl,
            is_direct_signed_url=False,
        )
    except ApplicationAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        return _storage_error_response(exc)


def _build_content_disposition(disposition: str, filename: str) -> str:
    """Build a safe Content-Disposition header preserving the original filename."""
    cleaned = filename.replace("\r", "").replace("\n", "").replace('"', "'").strip()
    if not cleaned:
        cleaned = "document"
    ascii_fallback = (
        cleaned.encode("ascii", "ignore").decode("ascii").strip() or "document"
    )
    encoded = quote(cleaned, safe="")
    return f"{disposition}; filename=\"{ascii_fallback}\"; filename*=UTF-8''{encoded}"


@router.get(
    "/applications/{application_id}/documents/{document_id}/download",
    response_model=None,
    summary="Download Compliance Document",
)
def download_document(
    application_id: UUID,
    document_id: UUID,
    principal: Annotated[
        AuthenticatedPrincipal, Depends(require_authenticated_applicant)
    ],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> StreamingResponse | JSONResponse:
    """Authorized download of document bytes."""
    is_admin = _is_verified_platform_admin(principal)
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
            headers={
                "Content-Disposition": _build_content_disposition(
                    "attachment", filename
                ),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )
    except ApplicationAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        return _storage_error_response(exc)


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
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> ApplicationDetailResponse:
    """Retrieve full application bundle including revisions, documents, reviews, and duplicates."""
    try:
        app = review_service.get_application_review_bundle(application_id)
        result = ApplicationDetailResponse.model_validate(app)
        for doc in result.documents:
            _enrich_document_schema(doc, service)
        return result
    except ReviewValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.post(
    "/admin/applications/{application_id}/start-review",
    response_model=ApplicationDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Mark Submitted Application as Under Review",
)
def start_application_review(
    application_id: UUID,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    review_service: Annotated[ApplicationReviewService, Depends(get_review_service)],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Transition a submitted application to under_review."""
    try:
        review_service.start_review(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
        )
        session.commit()
        refreshed = review_service.get_application_review_bundle(application_id)
        result = ApplicationDetailResponse.model_validate(refreshed)
        for doc in result.documents:
            _enrich_document_schema(doc, service)
        return result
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


@router.get(
    "/admin/applications/{application_id}/documents/{document_id}/preview",
    response_model=None,
    summary="Platform Admin Authorized Document Inline Preview (AAL2)",
)
def admin_preview_document(
    application_id: UUID,
    document_id: UUID,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> StreamingResponse | JSONResponse:
    """Authorized Platform Admin (AAL2) inline preview of compliance document bytes."""
    try:
        content, filename, mime_type = service.download_document(
            application_id=application_id,
            document_id=document_id,
            requesting_user_id=admin.user_id,
            is_platform_admin=True,
        )
        return StreamingResponse(
            io.BytesIO(content),
            media_type=mime_type,
            headers={
                "Content-Disposition": _build_content_disposition("inline", filename),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )
    except ApplicationAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        return _storage_error_response(exc)


@router.get(
    "/admin/applications/{application_id}/documents/{document_id}/download",
    response_model=None,
    summary="Platform Admin Authorized Document Download (AAL2)",
)
def admin_download_document(
    application_id: UUID,
    document_id: UUID,
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
) -> StreamingResponse | JSONResponse:
    """Authorized Platform Admin (AAL2) download of compliance document bytes."""
    try:
        content, filename, mime_type = service.download_document(
            application_id=application_id,
            document_id=document_id,
            requesting_user_id=admin.user_id,
            is_platform_admin=True,
        )
        return StreamingResponse(
            io.BytesIO(content),
            media_type=mime_type,
            headers={
                "Content-Disposition": _build_content_disposition(
                    "attachment", filename
                ),
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "private, no-store",
            },
        )
    except ApplicationAuthorizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except (ApplicationValidationError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except StorageProviderError as exc:
        return _storage_error_response(exc)


@router.get(
    "/admin/storage/health",
    response_model=StorageHealthResponse,
    summary="Platform Admin Private Document Storage Health Diagnostics (AAL2)",
)
def get_admin_storage_health(
    admin: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> StorageHealthResponse:
    """Read-only diagnostic check of the configured private document storage backend.

    Never mutates bucket objects and never exposes secrets or raw credentials.
    """
    _ = admin  # AAL2 guard enforced via dependency
    try:
        storage = get_file_storage(settings)
    except StorageConfigurationError as exc:
        return StorageHealthResponse(
            provider="supabase",
            bucket=settings.supabase_storage_bucket or None,
            configured=False,
            reachable=False,
            bucket_exists=False,
            access_verified=False,
            status="misconfigured",
            diagnostic_code=exc.error_code,
            diagnostic_message=exc.user_message,
            recommended_action=(
                "Verify UNITECARE_DOCUMENT_STORAGE_BACKEND=supabase, SUPABASE_URL, "
                "SUPABASE_SERVICE_ROLE_KEY (service_role JWT or sb_secret_), and set "
                "SUPABASE_STORAGE_BUCKET to the exact internal Bucket ID for 'Unite Care Documents' "
                "from your Supabase project (Storage -> Buckets)."
            ),
        )

    if isinstance(storage, SupabaseFileStorage):
        return StorageHealthResponse(**storage.check_health())

    return StorageHealthResponse(
        provider=getattr(storage, "provider_name", "local"),
        bucket=getattr(storage, "bucket_name", None),
        configured=True,
        reachable=True,
        bucket_exists=True,
        bucket_is_private=True,
        access_verified=True,
        encrypted_upload_compatible=True,
        recommended_action=None,
        status="healthy",
        diagnostic_code="STORAGE_HEALTHY",
        diagnostic_message=(
            f"Private storage provider '{getattr(storage, 'provider_name', 'local')}' is configured and ready."
        ),
    )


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
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Approve application, setting status to approved and organization to verified."""
    try:
        review_service.approve_application(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
            decision_reason=payload.decision_reason,
            review_checklist=payload.review_checklist,
        )
        session.commit()
        refreshed = review_service.get_application_review_bundle(application_id)
        result = ApplicationDetailResponse.model_validate(refreshed)
        for doc in result.documents:
            _enrich_document_schema(doc, service)
        return result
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
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Request itemized corrections from applicant."""
    try:
        review_service.request_correction(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
            general_comments=payload.general_comments,
            requested_changes=[item.model_dump() for item in payload.requested_changes],
        )
        session.commit()
        refreshed = review_service.get_application_review_bundle(application_id)
        result = ApplicationDetailResponse.model_validate(refreshed)
        for doc in result.documents:
            _enrich_document_schema(doc, service)
        return result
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
    service: Annotated[NgoOnboardingService, Depends(get_onboarding_service)],
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDetailResponse:
    """Formally reject NGO application with recorded reasoning."""
    try:
        review_service.reject_application(
            application_id=application_id,
            reviewer_user_id=admin.user_id,
            rejection_reason=payload.rejection_reason,
        )
        session.commit()
        refreshed = review_service.get_application_review_bundle(application_id)
        result = ApplicationDetailResponse.model_validate(refreshed)
        for doc in result.documents:
            _enrich_document_schema(doc, service)
        return result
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
