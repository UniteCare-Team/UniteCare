"""FastAPI dependency injection and authorization guards for NGO Onboarding (WP6-B)."""

# ==============================================================================
# In-memory Notification & Adapter Implementations (Development / Fallback)
# ==============================================================================
import json
import logging
from typing import Annotated

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.rate_limit import RateLimiter
from app.auth.repository import PasswordCredentialRepository
from app.auth.security import PasswordHasher
from app.core.config import Settings, get_settings
from app.core.logging import redact_sensitive_data
from app.database.session import get_db
from app.identity import (
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    IdentityService,
    RoleCode,
)
from app.onboarding.applicant_provisioner import OnboardingApplicantProvisioner
from app.onboarding.contracts import (
    FileStorageService,
    OnboardingNotificationDispatcher,
    OrganizationCoreAdapter,
)
from app.onboarding.dashboard_service import NgoDashboardService
from app.onboarding.duplicate_detection import DuplicateDetectionEngine
from app.onboarding.org_adapter import AuthoritativeOrganizationCoreAdapter
from app.onboarding.repository import OnboardingRepository
from app.onboarding.review_service import ApplicationReviewService
from app.onboarding.service import NgoOnboardingService
from app.onboarding.storage import (
    BaseFileStorage,
    LocalDiskFileStorage,
    S3CloudflareR2FileStorage,
)
from app.onboarding.supabase_storage import (
    StorageConfigurationError,
    SupabaseFileStorage,
)
from app.sessions.dependencies import get_current_principal

logger = logging.getLogger("unitecare.onboarding.notifications")
audit_logger = logging.getLogger("unitecare.security.audit")


class ConsoleOnboardingNotificationDispatcher:
    """Default local notification dispatcher logging to console for testing/development."""

    def send_applicant_verification_email(
        self, *, email: str, full_name: str, raw_token: str, expires_at
    ) -> bool:
        logger.info(
            "[CONSOLE:VERIFICATION] Verification challenge created for recipient=%s",
            email,
        )
        return True

    def send_application_submitted_email(
        self, *, email: str, application_id, legal_name: str
    ) -> bool:
        return True

    def send_correction_requested_email(
        self,
        *,
        email: str,
        application_id,
        legal_name: str,
        comments: str,
        requested_changes,
    ) -> bool:
        return True

    def send_application_approved_email(
        self, *, email: str, application_id, legal_name: str
    ) -> bool:
        return True

    def send_application_rejected_email(
        self, *, email: str, application_id, legal_name: str, reason: str
    ) -> bool:
        return True


class DefaultSecurityAuditLogger:
    """Structured security audit logger for onboarding & verification actions.

    Redacts sensitive patterns before emitting so secrets, passwords, tokens,
    OTPs, or cookies are never written to application logs.
    """

    def _emit(
        self, category: str, event_name: str, *, user_id=None, details=None
    ) -> None:
        safe_details = (
            redact_sensitive_data(json.dumps(details, default=str)) if details else "{}"
        )
        audit_logger.info(
            "audit_event category=%s event=%s actor_user_id=%s details=%s",
            category,
            event_name,
            str(user_id) if user_id else "anonymous",
            safe_details,
        )

    def log_auth_event(self, event_name: str, *, user_id=None, details=None) -> None:
        self._emit("auth", event_name, user_id=user_id, details=details)

    def log_audit_event(self, event_name: str, *, user_id=None, details=None) -> None:
        self._emit("onboarding", event_name, user_id=user_id, details=details)


# Global singleton adapters
_notification_dispatcher = ConsoleOnboardingNotificationDispatcher()
_audit_logger = DefaultSecurityAuditLogger()
_org_core_adapter: OrganizationCoreAdapter | None = None


def set_notification_dispatcher(dispatcher: OnboardingNotificationDispatcher) -> None:
    """Set custom notification dispatcher."""
    global _notification_dispatcher
    _notification_dispatcher = dispatcher


def set_org_core_adapter(adapter: OrganizationCoreAdapter) -> None:
    """Set custom OrganizationCore adapter."""
    global _org_core_adapter
    _org_core_adapter = adapter


# ==============================================================================
# Dependency Factories
# ==============================================================================


def get_onboarding_repo(
    session: Annotated[Session, Depends(get_db)],
) -> OnboardingRepository:
    """Dependency injecting OnboardingRepository."""
    return OnboardingRepository(session)


def get_file_storage(
    settings: Annotated[Settings, Depends(get_settings)],
) -> BaseFileStorage:
    """Dependency injecting private FileStorageService (Supabase, Cloudflare R2, or LocalDisk)."""
    doc_backend = settings.document_storage_backend.strip().lower()
    legacy_backend = settings.storage_backend.strip().lower()
    if doc_backend == "supabase" or legacy_backend == "supabase":
        try:
            return SupabaseFileStorage(settings=settings)
        except ValueError as exc:
            raise StorageConfigurationError(
                str(exc),
                diagnostic_reason="invalid_supabase_configuration",
            ) from exc
    if legacy_backend in ("r2", "s3"):
        return S3CloudflareR2FileStorage(settings=settings)
    return LocalDiskFileStorage(settings=settings)


def get_duplicate_engine(
    session: Annotated[Session, Depends(get_db)],
) -> DuplicateDetectionEngine:
    """Dependency injecting DuplicateDetectionEngine."""
    return DuplicateDetectionEngine(session)


def get_applicant_provisioner(
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OnboardingApplicantProvisioner:
    """Dependency injecting OnboardingApplicantProvisioner extending WP5."""
    identity_service = IdentityService(session)
    password_repo = PasswordCredentialRepository(session)
    password_hasher = PasswordHasher(settings=settings)
    rate_limiter = RateLimiter(session, settings=settings)

    return OnboardingApplicantProvisioner(
        session=session,
        identity_service=identity_service,
        password_repo=password_repo,
        password_hasher=password_hasher,
        notification_dispatcher=_notification_dispatcher,
        rate_limiter=rate_limiter,
        audit_logger=_audit_logger,
        settings=settings,
    )


def get_onboarding_service(
    session: Annotated[Session, Depends(get_db)],
    repo: Annotated[OnboardingRepository, Depends(get_onboarding_repo)],
    storage: Annotated[FileStorageService, Depends(get_file_storage)],
    duplicate_engine: Annotated[
        DuplicateDetectionEngine, Depends(get_duplicate_engine)
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> NgoOnboardingService:
    """Dependency injecting NgoOnboardingService."""
    adapter = _org_core_adapter or AuthoritativeOrganizationCoreAdapter(session)
    return NgoOnboardingService(
        repository=repo,
        storage_service=storage,
        duplicate_engine=duplicate_engine,
        organization_core_adapter=adapter,
        notification_dispatcher=_notification_dispatcher,
        audit_logger=_audit_logger,
        settings=settings,
    )


def get_review_service(
    session: Annotated[Session, Depends(get_db)],
    repo: Annotated[OnboardingRepository, Depends(get_onboarding_repo)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ApplicationReviewService:
    """Dependency injecting ApplicationReviewService."""
    adapter = _org_core_adapter or AuthoritativeOrganizationCoreAdapter(session)
    return ApplicationReviewService(
        repository=repo,
        organization_core_adapter=adapter,
        notification_dispatcher=_notification_dispatcher,
        audit_logger=_audit_logger,
        settings=settings,
    )


def get_dashboard_service(
    session: Annotated[Session, Depends(get_db)],
    storage: Annotated[BaseFileStorage, Depends(get_file_storage)],
) -> NgoDashboardService:
    """Dependency injecting organization-scoped NgoDashboardService."""
    return NgoDashboardService(
        session=session,
        storage_provider_name=getattr(storage, "provider_name", None),
        storage_bucket_name=getattr(storage, "bucket_name", None),
    )


# ==============================================================================
# Authorization Guards
# ==============================================================================


def require_authenticated_applicant(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> AuthenticatedPrincipal:
    """Ensure the user is authenticated and active."""
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account status '{principal.status.value}' prohibits this action.",
        )
    return principal


def require_platform_admin(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
) -> AuthenticatedPrincipal:
    """Ensure the principal holds Platform Admin role in platform scope with verified MFA (AAL2)."""
    if not principal.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account status '{principal.status.value}' prohibits administrative actions.",
        )

    if not principal.has_role(RoleCode.PLATFORM_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Admin authorization is required to access verification workspace.",
        )

    if (
        principal.assurance_level != AuthAssuranceLevel.AAL2
        or not principal.mfa_verified
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Admin MFA verification (AAL2) is required for administrative actions.",
        )

    return principal
