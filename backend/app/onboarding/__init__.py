"""Public exports for UniteCare NGO Onboarding and Verification (WP6-B)."""

from app.onboarding.applicant_provisioner import OnboardingApplicantProvisioner
from app.onboarding.contracts import (
    ApplicantAccountProvisioner,
    ApplicantProvisionResult,
    ApplicantRegistrationResult,
    DuplicateCandidateDTO,
    FileStorageService,
    OnboardingNotificationDispatcher,
    OrganizationCoreAdapter,
    SecurityAuditLogger,
)
from app.onboarding.dependencies import (
    get_applicant_provisioner,
    get_onboarding_service,
    get_review_service,
    require_authenticated_applicant,
    require_platform_admin,
    set_notification_dispatcher,
    set_org_core_adapter,
)
from app.onboarding.duplicate_detection import DuplicateDetectionEngine
from app.onboarding.enums import (
    ApplicationStatus,
    CorrectionStatus,
    DocumentScanStatus,
    DocumentType,
    DocumentVerificationStatus,
    NgoCategory,
    ReviewDecision,
    VerificationStatus,
)
from app.onboarding.org_adapter import AuthoritativeOrganizationCoreAdapter
from app.onboarding.models import (
    ApplicantEmailVerificationChallenge,
    ApplicationCorrectionRequest,
    ApplicationRevision,
    DuplicateOrganizationCandidate,
    OrganizationApplication,
    OrganizationDocument,
    OrganizationVerificationReview,
)
from app.onboarding.repository import OnboardingRepository
from app.onboarding.review_service import ApplicationReviewService
from app.onboarding.service import (
    ApplicationAuthorizationError,
    ApplicationValidationError,
    NgoOnboardingService,
)
from app.onboarding.storage import LocalDiskFileStorage

__all__ = [
    "ApplicantAccountProvisioner",
    "ApplicantEmailVerificationChallenge",
    "ApplicantProvisionResult",
    "ApplicantRegistrationResult",
    "ApplicationAuthorizationError",
    "ApplicationCorrectionRequest",
    "ApplicationReviewService",
    "ApplicationRevision",
    "ApplicationStatus",
    "ApplicationValidationError",
    "AuthoritativeOrganizationCoreAdapter",
    "CorrectionStatus",
    "DocumentScanStatus",
    "DocumentType",
    "DocumentVerificationStatus",
    "DuplicateCandidateDTO",
    "DuplicateDetectionEngine",
    "DuplicateOrganizationCandidate",
    "FileStorageService",
    "LocalDiskFileStorage",
    "NgoCategory",
    "NgoOnboardingService",
    "OnboardingApplicantProvisioner",
    "OnboardingNotificationDispatcher",
    "OnboardingRepository",
    "OrganizationApplication",
    "OrganizationCoreAdapter",
    "OrganizationDocument",
    "OrganizationVerificationReview",
    "ReviewDecision",
    "SecurityAuditLogger",
    "VerificationStatus",
    "get_applicant_provisioner",
    "get_onboarding_service",
    "get_review_service",
    "require_authenticated_applicant",
    "require_platform_admin",
    "set_notification_dispatcher",
    "set_org_core_adapter",
]
