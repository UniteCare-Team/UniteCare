"""Interface contracts and DTOs for NGO Onboarding and Verification (WP6-B)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol, runtime_checkable
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ApplicantRegistrationResult:
    """Outcome of initiating applicant self-registration."""

    success: bool
    email: str
    message: str
    challenge_id: UUID | None = None
    debug_raw_token: str | None = None  # Populated only in non-production/testing
    verification_mode: str = "email"  # "email" or "admin_approval"


@dataclass(frozen=True, slots=True)
class ApplicantProvisionResult:
    """Outcome of verifying email and provisioning the canonical user account."""

    success: bool
    user_id: UUID
    email: str
    message: str


@dataclass(frozen=True, slots=True)
class DuplicateCandidateDTO:
    """Suspected duplicate organization or application record."""

    matched_application_id: UUID | None
    matched_organization_id: UUID | None
    match_signals: list[dict[str, Any]]
    confidence_score: float


@runtime_checkable
class ApplicantAccountProvisioner(Protocol):
    """Consumer interface for self-service applicant provisioning extending WP5."""

    def initiate_registration(
        self,
        *,
        email: str,
        password: str,
        full_name: str,
        phone: str | None = None,
        client_ip: str | None = None,
    ) -> ApplicantRegistrationResult:
        """Validate applicant credentials and issue an email verification challenge."""
        ...

    def verify_email_and_provision_account(
        self,
        raw_token: str,
    ) -> ApplicantProvisionResult:
        """Validate token, create canonical UserAccount + verified email, and initialize password."""
        ...

    def list_pending_verifications(self) -> list[Any]:
        """List unconsumed, unexpired applicant verifications (controlled non-production admin workflow)."""
        ...

    def admin_verify_and_provision_account(
        self,
        challenge_id: UUID,
        *,
        reviewer_user_id: UUID,
    ) -> ApplicantProvisionResult:
        """Verify an applicant challenge via Platform Admin action in non-production environments."""
        ...


@runtime_checkable
class OrganizationCoreAdapter(Protocol):
    """Clean integration boundary with Krishnendu's WP6-A Organization Core."""

    def create_draft_organization(
        self,
        *,
        legal_name: str,
        display_name: str,
        category: str,
        registration_number: str,
        official_email: str,
        official_phone: str,
    ) -> UUID:
        """Create or reference a draft organization entity in Organization Core."""
        ...

    def activate_organization(
        self,
        organization_id: UUID,
        *,
        reviewer_user_id: UUID | None = None,
        applicant_user_id: UUID | None = None,
    ) -> None:
        """Transition organization from draft/pending to verified and active."""
        ...

    def get_organization(
        self,
        organization_id: UUID,
    ) -> dict[str, Any] | None:
        """Retrieve organization summary from Organization Core."""
        ...


@runtime_checkable
class FileStorageService(Protocol):
    """Private storage service for uploaded compliance documents."""

    def save_file(
        self,
        file_content: bytes,
        filename: str,
        application_id: UUID,
    ) -> tuple[str, str, int]:
        """Save file bytes privately; returns (storage_path, checksum_sha256, file_size_bytes)."""
        ...

    def read_file(
        self,
        storage_path: str,
    ) -> bytes:
        """Read private file bytes."""
        ...

    def delete_file(
        self,
        storage_path: str,
    ) -> bool:
        """Delete file from private storage."""
        ...


@runtime_checkable
class OnboardingNotificationDispatcher(Protocol):
    """Dispatches application and verification notifications."""

    def send_applicant_verification_email(
        self,
        *,
        email: str,
        full_name: str,
        raw_token: str,
        expires_at: datetime,
    ) -> bool:
        """Dispatch account verification email with secure single-use link."""
        ...

    def send_application_submitted_email(
        self,
        *,
        email: str,
        application_id: UUID,
        legal_name: str,
    ) -> bool:
        """Dispatch confirmation that application has been received for review."""
        ...

    def send_correction_requested_email(
        self,
        *,
        email: str,
        application_id: UUID,
        legal_name: str,
        comments: str,
        requested_changes: list[dict[str, str]],
    ) -> bool:
        """Dispatch notification that reviewer has requested corrections."""
        ...

    def send_application_approved_email(
        self,
        *,
        email: str,
        application_id: UUID,
        legal_name: str,
    ) -> bool:
        """Dispatch approval congratulations and next onboarding steps."""
        ...

    def send_application_rejected_email(
        self,
        *,
        email: str,
        application_id: UUID,
        legal_name: str,
        reason: str,
    ) -> bool:
        """Dispatch formal rejection notification with explanatory reason."""
        ...


@runtime_checkable
class SecurityAuditLogger(Protocol):
    """Consumer interface for recording immutable security and compliance audit events."""

    def log_audit_event(
        self,
        event_name: str,
        *,
        user_id: UUID | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        """Record an immutable audit log entry."""
        ...
