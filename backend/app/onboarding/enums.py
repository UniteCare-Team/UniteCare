"""Domain enumerations for NGO Onboarding and Verification (WP6-B)."""

from enum import Enum


class ApplicationStatus(str, Enum):
    """Lifecycle statuses for an NGO onboarding application."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CORRECTION_REQUESTED = "correction_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"

    @property
    def is_terminal(self) -> bool:
        """Return True if this status is terminal and cannot transition."""
        return self in (
            ApplicationStatus.APPROVED,
            ApplicationStatus.REJECTED,
            ApplicationStatus.WITHDRAWN,
        )

    @property
    def allows_applicant_edit(self) -> bool:
        """Return True if the applicant can edit and save changes."""
        return self in (ApplicationStatus.DRAFT, ApplicationStatus.CORRECTION_REQUESTED)

    @property
    def allows_review(self) -> bool:
        """Return True if reviewer can act on this application."""
        return self in (ApplicationStatus.SUBMITTED, ApplicationStatus.UNDER_REVIEW)


class VerificationStatus(str, Enum):
    """Organization verification statuses independent of application lifecycle."""

    NOT_SUBMITTED = "not_submitted"
    PENDING = "pending"
    VERIFIED = "verified"
    REVERIFICATION_REQUIRED = "reverification_required"
    REVOKED = "revoked"


class NgoCategory(str, Enum):
    """Legal organization categories for Indian NGOs."""

    SOCIETY = "society"
    TRUST = "trust"
    SECTION_8 = "section_8"
    COOPERATIVE = "cooperative"
    OTHER = "other"


class DocumentType(str, Enum):
    """Allowed document types for NGO verification."""

    REGISTRATION_CERTIFICATE = "registration_certificate"
    PAN_CARD = "pan_card"
    SECTION_12A_80G = "section_12a_80g"
    FCRA_CERTIFICATE = "fcra_certificate"
    BYLAWS_TRUST_DEED = "bylaws_trust_deed"
    ADDRESS_PROOF = "address_proof"
    ANNUAL_REPORT = "annual_report"
    OTHER = "other"


class DocumentScanStatus(str, Enum):
    """Antivirus and integrity processing scan statuses."""

    PENDING = "pending"
    CLEAN = "clean"
    FLAGGED = "flagged"


class DocumentVerificationStatus(str, Enum):
    """Document-level verification outcomes."""

    PENDING = "pending"
    VERIFIED = "verified"
    REJECTED = "rejected"


class ReviewDecision(str, Enum):
    """Platform Admin review decision choices."""

    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_CORRECTION = "request_correction"


class CorrectionStatus(str, Enum):
    """Status of application correction requests."""

    PENDING = "pending"
    RESOLVED = "resolved"
