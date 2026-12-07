"""Enumerations for Volunteer Onboarding Applications, Safeguarding & Consents."""

from enum import StrEnum


class VolunteerApplicationStatus(StrEnum):
    """Canonical lifecycle states for a public/applicant volunteer application."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    ADDITIONAL_INFO_REQUESTED = "additional_info_requested"
    RESUBMITTED = "resubmitted"
    APPROVED = "approved"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class BackgroundCheckStatus(StrEnum):
    """Controlled background/police verification statuses (never self-verified by applicant)."""

    NOT_REQUIRED = "not_required"
    NOT_STARTED = "not_started"
    PENDING = "pending"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    VERIFIED = "verified"
    REJECTED = "rejected"
    EXPIRED = "expired"


class VolunteerOccupation(StrEnum):
    """Occupation categories for volunteer onboarding."""

    STUDENT = "student"
    EMPLOYED = "employed"
    SELF_EMPLOYED = "self_employed"
    UNEMPLOYED = "unemployed"
    RETIRED = "retired"
    OTHER = "other"


class VolunteerDocumentCategory(StrEnum):
    """Categories for non-Gov-ID supporting documents uploaded with a volunteer application."""

    QUALIFICATION = "qualification"
    BACKGROUND_CHECK = "background_check"
    GUARDIAN_CONSENT = "guardian_consent"
    OTHER = "other"


class VolunteerConsentType(StrEnum):
    """Versioned consent & declaration agreements required for volunteer onboarding."""

    VOLUNTEER_DECLARATION = "volunteer_declaration"
    ACCURACY_DECLARATION = "accuracy_declaration"
    PRIVACY_DATA_CONSENT = "privacy_data_consent"
    DOCUMENT_PROCESSING_CONSENT = "document_processing_consent"
    NGO_VOLUNTEER_TERMS = "ngo_volunteer_terms"
    GUARDIAN_CONSENT = "guardian_consent"
