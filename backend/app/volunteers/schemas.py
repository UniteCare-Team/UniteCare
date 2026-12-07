"""Pydantic v2 schemas for Volunteer Onboarding Applications, Direct Registration, Invitations & Dashboard."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.members.enums import (
    GovernmentIDType,
    GovernmentIDVerificationStatus,
    MembershipStatus,
    VolunteerInvitationStatus,
)
from app.volunteers.enums import (
    BackgroundCheckStatus,
    VolunteerApplicationStatus,
    VolunteerConsentType,
    VolunteerDocumentCategory,
    VolunteerOccupation,
)


class QualificationEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=2, max_length=200)
    institution: str | None = Field(default=None, max_length=200)
    year: str | None = Field(default=None, max_length=16)
    details: str | None = Field(default=None, max_length=500)


class ExperienceEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_name: str | None = Field(default=None, max_length=200)
    duration: str | None = Field(default=None, max_length=100)
    role: str | None = Field(default=None, max_length=150)
    responsibilities: str | None = Field(default=None, max_length=1000)
    description: str | None = Field(default=None, max_length=1500)


class ConsentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent_type: VolunteerConsentType
    agreement_version: str = Field(..., min_length=1, max_length=32)
    accepted: bool


class InlineGovIDInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: GovernmentIDType
    document_number: str | None = Field(default=None, max_length=64)
    front_file_name: str = Field(..., min_length=1, max_length=255)
    front_mime_type: str = Field(..., min_length=3, max_length=128)
    front_content_base64: str = Field(..., min_length=4)
    back_file_name: str | None = Field(default=None, max_length=255)
    back_mime_type: str | None = Field(default=None, max_length=128)
    back_content_base64: str | None = None


class InlineSupportingDocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: VolunteerDocumentCategory = VolunteerDocumentCategory.QUALIFICATION
    title: str | None = Field(default=None, max_length=255)
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=128)
    content_base64: str = Field(..., min_length=4)


class VolunteerApplicationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Section 1: NGO & optional branch
    organization_id: UUID
    branch_id: UUID | None = None

    # Section 2: Personal information (age is calculated server-side from date_of_birth)
    full_name: str = Field(..., min_length=2, max_length=255)
    date_of_birth: date
    gender: str | None = Field(default=None, max_length=32)

    # Section 3: Contact information
    primary_phone: str = Field(..., min_length=8, max_length=32)
    whatsapp_same_as_primary: bool = True
    whatsapp_phone: str | None = Field(default=None, max_length=32)
    email: str = Field(..., min_length=5, max_length=320)

    # Section 4: Residential address
    address_line: str = Field(..., min_length=3, max_length=500)
    city_locality: str = Field(..., min_length=2, max_length=128)
    district: str = Field(..., min_length=2, max_length=128)
    state: str = Field(default="West Bengal", min_length=2, max_length=128)
    pin_code: str = Field(..., min_length=4, max_length=32)
    country: str = Field(default="India", min_length=2, max_length=100)

    # Section 5: Emergency contact
    emergency_contact_name: str = Field(..., min_length=2, max_length=255)
    emergency_contact_relationship: str = Field(..., min_length=2, max_length=100)
    emergency_contact_phone: str = Field(..., min_length=8, max_length=32)
    emergency_contact_alternate: str | None = Field(default=None, max_length=255)

    # Section 6: Availability
    availability_days: list[str] = Field(default_factory=list)
    availability_time_slots: list[str] = Field(default_factory=list)
    preferred_hours_per_week: int | None = Field(default=None, ge=1, le=168)
    availability_notes: str | None = Field(default=None, max_length=1000)

    # Section 7: Areas of interest
    areas_of_interest: list[str] = Field(default_factory=list)

    # Section 8: Skills & qualifications
    skills: list[str] = Field(default_factory=list)
    qualifications: list[QualificationEntry] = Field(default_factory=list)

    # Section 9: Occupation
    occupation: VolunteerOccupation = VolunteerOccupation.OTHER
    occupation_details: str | None = Field(default=None, max_length=255)

    # Section 10: Volunteering experience
    has_prior_experience: bool = False
    experience_entries: list[ExperienceEntry] = Field(default_factory=list)

    # Section 11: Optional inline Government ID upload
    government_id: InlineGovIDInput | None = None
    supporting_documents: list[InlineSupportingDocumentInput] = Field(
        default_factory=list
    )

    # Section 12: Safeguarding / Medical safety / Minor guardian
    medical_safety_notes: str | None = Field(default=None, max_length=1500)
    medical_info_consent_given: bool = False
    guardian_name: str | None = Field(default=None, max_length=255)
    guardian_relationship: str | None = Field(default=None, max_length=100)
    guardian_phone: str | None = Field(default=None, max_length=32)
    guardian_email: str | None = Field(default=None, max_length=320)

    # Section 13: Versioned consents
    consents: list[ConsentInput] = Field(default_factory=list)

    # Draft vs Submit
    save_as_draft: bool = False


class VolunteerApplicationUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_id: UUID | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    gender: str | None = Field(default=None, max_length=32)
    whatsapp_same_as_primary: bool | None = None
    whatsapp_phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, min_length=5, max_length=320)
    address_line: str | None = Field(default=None, min_length=3, max_length=500)
    city_locality: str | None = Field(default=None, min_length=2, max_length=128)
    district: str | None = Field(default=None, min_length=2, max_length=128)
    state: str | None = Field(default=None, min_length=2, max_length=128)
    pin_code: str | None = Field(default=None, min_length=4, max_length=32)
    country: str | None = Field(default=None, min_length=2, max_length=100)
    emergency_contact_name: str | None = Field(
        default=None, min_length=2, max_length=255
    )
    emergency_contact_relationship: str | None = Field(
        default=None, min_length=2, max_length=100
    )
    emergency_contact_phone: str | None = Field(
        default=None, min_length=8, max_length=32
    )
    emergency_contact_alternate: str | None = Field(default=None, max_length=255)
    availability_days: list[str] | None = None
    availability_time_slots: list[str] | None = None
    preferred_hours_per_week: int | None = Field(default=None, ge=1, le=168)
    availability_notes: str | None = Field(default=None, max_length=1000)
    areas_of_interest: list[str] | None = None
    skills: list[str] | None = None
    qualifications: list[QualificationEntry] | None = None
    occupation: VolunteerOccupation | None = None
    occupation_details: str | None = Field(default=None, max_length=255)
    has_prior_experience: bool | None = None
    experience_entries: list[ExperienceEntry] | None = None
    medical_safety_notes: str | None = Field(default=None, max_length=1500)
    medical_info_consent_given: bool | None = None
    guardian_name: str | None = Field(default=None, max_length=255)
    guardian_relationship: str | None = Field(default=None, max_length=100)
    guardian_phone: str | None = Field(default=None, max_length=32)
    guardian_email: str | None = Field(default=None, max_length=320)
    government_id: InlineGovIDInput | None = None
    resubmit: bool = False
    resubmission_note: str | None = Field(default=None, max_length=1000)


class VolunteerApplicationTrackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    application_code: str = Field(..., min_length=4, max_length=32)
    primary_phone: str = Field(..., min_length=8, max_length=32)


class VolunteerApplicationDocumentResponse(BaseModel):
    id: UUID
    application_id: UUID
    category: VolunteerDocumentCategory
    title: str | None = None
    file_name: str
    mime_type: str
    file_size_bytes: int
    is_encrypted: bool = True
    verification_status: str
    created_at: datetime


class VolunteerConsentResponse(BaseModel):
    id: UUID
    consent_type: VolunteerConsentType
    agreement_version: str
    accepted: bool
    accepted_at: datetime


class VolunteerApplicationEventResponse(BaseModel):
    id: UUID
    event_type: str
    from_status: str | None = None
    to_status: str | None = None
    reason: str | None = None
    actor_user_id: UUID | None = None
    created_at: datetime


class VolunteerApplicationSummaryResponse(BaseModel):
    id: UUID
    application_code: str
    user_id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    full_name: str
    calculated_age: int
    is_minor: bool
    primary_phone: str
    email: str
    city_locality: str
    district: str
    state: str
    occupation: VolunteerOccupation
    areas_of_interest: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    status: VolunteerApplicationStatus
    background_check_status: BackgroundCheckStatus
    gov_id_status: GovernmentIDVerificationStatus | None = None
    additional_info_request_reason: str | None = None
    rejection_reason: str | None = None
    approved_membership_id: UUID | None = None
    member_code: str | None = None
    membership_status: MembershipStatus | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class VolunteerApplicationDetailResponse(VolunteerApplicationSummaryResponse):
    date_of_birth: date
    gender: str | None = None
    whatsapp_same_as_primary: bool
    whatsapp_phone: str
    address_line: str
    pin_code: str
    country: str
    emergency_contact_name: str
    emergency_contact_relationship: str
    emergency_contact_phone: str
    emergency_contact_alternate: str | None = None
    availability_days: list[str] = Field(default_factory=list)
    availability_time_slots: list[str] = Field(default_factory=list)
    preferred_hours_per_week: int | None = None
    availability_notes: str | None = None
    qualifications: list[dict[str, Any]] = Field(default_factory=list)
    occupation_details: str | None = None
    has_prior_experience: bool = False
    experience_entries: list[dict[str, Any]] = Field(default_factory=list)
    government_id_document_id: UUID | None = None
    government_id_metadata: dict[str, Any] | None = None
    background_check_notes: str | None = None
    background_check_updated_at: datetime | None = None
    medical_safety_notes: str | None = None
    medical_info_consent_given: bool = False
    guardian_name: str | None = None
    guardian_relationship: str | None = None
    guardian_phone: str | None = None
    guardian_email: str | None = None
    internal_review_notes: str | None = None
    documents: list[VolunteerApplicationDocumentResponse] = Field(default_factory=list)
    consents: list[VolunteerConsentResponse] = Field(default_factory=list)
    events: list[VolunteerApplicationEventResponse] = Field(default_factory=list)


class VolunteerApplicationCreateResponse(BaseModel):
    application: VolunteerApplicationSummaryResponse
    tracking_token: str
    existing_account_reused: bool = False


class VolunteerApplicationTrackResponse(BaseModel):
    id: UUID
    application_code: str
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    full_name: str
    status: VolunteerApplicationStatus
    background_check_status: BackgroundCheckStatus
    additional_info_request_reason: str | None = None
    rejection_reason: str | None = None
    member_code: str | None = None
    membership_status: MembershipStatus | None = None
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None
    can_edit_and_resubmit: bool = False
    can_withdraw: bool = False
    tracking_token: str | None = None
    events: list[VolunteerApplicationEventResponse] = Field(default_factory=list)


class VolunteerApplicationListResponse(BaseModel):
    items: list[VolunteerApplicationSummaryResponse]
    total: int
    page: int
    page_size: int


class VolunteerApplicationReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: VolunteerApplicationStatus = Field(
        ...,
        description="Target status: under_review, additional_info_requested, approved, or rejected.",
    )
    branch_id: UUID | None = None
    reason: str | None = Field(default=None, max_length=1500)
    internal_notes: str | None = Field(default=None, max_length=1500)


class BackgroundCheckUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: BackgroundCheckStatus
    notes: str | None = Field(default=None, max_length=1500)


class DirectRegisterVolunteerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=255)
    phone: str = Field(..., min_length=8, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    branch_id: UUID | None = None
    skills: list[str] = Field(default_factory=list)
    areas_of_interest: list[str] = Field(default_factory=list)
    availability: str | None = Field(default=None, max_length=128)
    location_city: str | None = Field(default=None, max_length=128)
    location_state: str | None = Field(default="West Bengal", max_length=128)
    location_postal_code: str | None = Field(default=None, max_length=32)
    emergency_contact_name: str | None = Field(default=None, max_length=255)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=1000)


class DirectRegisterVolunteerResponse(BaseModel):
    membership_id: UUID
    member_code: str
    user_id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    full_name: str
    phone: str
    status: MembershipStatus
    phone_verified: bool
    existing_account_reused: bool
    notification_sent: bool = False
    message: str


class EligibleVolunteerBranchItem(BaseModel):
    id: UUID
    name: str
    city: str | None = None
    state_province: str | None = None
    is_headquarters: bool = False


class EligibleVolunteerNgoItem(BaseModel):
    id: UUID
    name: str
    display_name: str | None = None
    description: str | None = None
    category: str
    city: str | None = None
    state_province: str | None = None
    operating_areas: str | None = None
    branches: list[EligibleVolunteerBranchItem] = Field(default_factory=list)


class VolunteerDashboardSummaryResponse(BaseModel):
    organization_id: UUID
    active_volunteers: int
    pending_applications: int
    under_review_applications: int
    additional_info_requested: int
    pending_invitations: int
    volunteers_requiring_verification: int
    recent_activity: list[dict[str, Any]] = Field(default_factory=list)


class VolunteerInvitationPublicLookupResponse(BaseModel):
    invite_code: str
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    intended_role: str
    status: VolunteerInvitationStatus
    invitee_phone_masked: str
    invitee_name: str | None = None
    is_existing_user: bool
    expires_at: datetime
    is_valid: bool
    message: str | None = None


class VolunteerInvitationAcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_code: str = Field(..., min_length=4, max_length=32)
    challenge_id: UUID
    otp_code: str = Field(..., min_length=6, max_length=6)
    full_name: str | None = Field(default=None, min_length=2, max_length=255)


class VolunteerInvitationAcceptResponse(BaseModel):
    membership_id: UUID
    member_code: str
    user_id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    status: MembershipStatus
    existing_account_reused: bool
    message: str


class ResignMembershipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(..., min_length=3, max_length=1000)
