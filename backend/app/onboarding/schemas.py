"""Pydantic schemas for NGO Onboarding and Verification REST API (WP6-B)."""

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ==============================================================================
# Applicant Account Provisioning Schemas
# ==============================================================================


class ApplicantRegistrationRequest(BaseModel):
    """Payload to initiate applicant account registration.

    Note: Does NOT strip whitespace globally so passwords preserve exact user input.
    """

    email: str = Field(..., min_length=5, max_length=320)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=255)
    phone: str | None = Field(default=None, max_length=32)

    @field_validator("email", "full_name", "phone", mode="before")
    @classmethod
    def _strip_non_password_fields(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class ApplicantRegistrationResponse(BaseModel):
    """Response returned upon applicant account registration."""

    success: bool
    email: str
    message: str
    email_verified: bool = False
    debug_raw_token: str | None = None


class ApplicantEmailVerifyRequest(BaseModel):
    """Payload to verify email token and activate account."""

    model_config = ConfigDict(str_strip_whitespace=True)

    token: str = Field(..., min_length=16, max_length=256)


class ApplicantEmailVerifyResponse(BaseModel):
    """Response returned upon successful email verification and account creation."""

    success: bool
    user_id: UUID
    email: str
    message: str


# ==============================================================================
# Document Schemas
# ==============================================================================


class DocumentUploadRequest(BaseModel):
    """Payload to upload a compliance document encoded as base64."""

    model_config = ConfigDict(str_strip_whitespace=True)

    document_type: str = Field(..., min_length=2, max_length=64)
    file_name: str = Field(..., min_length=1, max_length=255)
    file_content_base64: str = Field(..., min_length=1)
    mime_type: str | None = None
    replace_existing: bool = False


class DocumentReplaceRequest(BaseModel):
    """Payload to atomically replace an existing compliance document."""

    model_config = ConfigDict(str_strip_whitespace=True)

    file_name: str = Field(..., min_length=1, max_length=255)
    file_content_base64: str = Field(..., min_length=1)
    mime_type: str | None = None


class DocumentResponseSchema(BaseModel):
    """Public metadata for an uploaded compliance document."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID
    document_type: str
    file_name: str
    file_size_bytes: int
    mime_type: str
    checksum_sha256: str
    uploaded_by_user_id: UUID | None = None
    scan_status: str
    verification_status: str
    reviewer_notes: str | None = None
    storage_provider: str | None = None
    storage_bucket: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


class DocumentSignedUrlResponse(BaseModel):
    """Short-lived download access response for a private compliance document."""

    document_id: UUID
    file_name: str
    download_url: str
    expires_in_seconds: int
    is_direct_signed_url: bool = False


# ==============================================================================
# Application Draft and Mutation Schemas
# ==============================================================================


class ApplicationDraftCreateRequest(BaseModel):
    """Payload to initiate a new draft NGO application."""

    model_config = ConfigDict(str_strip_whitespace=True)

    legal_name: str = Field(..., min_length=2, max_length=255)
    display_name: str = Field(..., min_length=2, max_length=255)
    ngo_category: str = Field(default="society", max_length=64)
    registration_number: str = Field(..., min_length=2, max_length=128)
    registration_date: date | None = None

    official_email: str = Field(..., min_length=5, max_length=320)
    official_phone: str = Field(..., min_length=6, max_length=32)
    website_url: str | None = Field(default=None, max_length=255)

    address_line1: str = Field(..., min_length=2, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str = Field(default="Kolkata", min_length=2, max_length=100)
    district: str = Field(default="Kolkata", min_length=2, max_length=100)
    state: str = Field(default="West Bengal", min_length=2, max_length=100)
    postal_code: str = Field(..., min_length=4, max_length=20)
    country: str = Field(default="India", min_length=2, max_length=50)

    mission_statement: str | None = None
    assistance_categories: list[str] = Field(default_factory=list)
    areas_of_operation: list[str] = Field(default_factory=list)

    primary_representative_name: str = Field(..., min_length=2, max_length=255)
    primary_representative_designation: str = Field(..., min_length=2, max_length=128)
    primary_representative_email: str = Field(..., min_length=5, max_length=320)
    primary_representative_phone: str = Field(..., min_length=6, max_length=32)

    previous_application_id: UUID | None = None


class ApplicationDraftUpdateRequest(BaseModel):
    """Payload to save updates to an in-progress draft or correction."""

    model_config = ConfigDict(str_strip_whitespace=True)

    legal_name: str | None = None
    display_name: str | None = None
    ngo_category: str | None = None
    registration_number: str | None = None
    registration_date: date | None = None

    official_email: str | None = None
    official_phone: str | None = None
    website_url: str | None = None

    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    district: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None

    mission_statement: str | None = None
    assistance_categories: list[str] | None = None
    areas_of_operation: list[str] | None = None

    primary_representative_name: str | None = None
    primary_representative_designation: str | None = None
    primary_representative_email: str | None = None
    primary_representative_phone: str | None = None

    @field_validator("registration_date", mode="before")
    @classmethod
    def _empty_date_as_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class ApplicationSubmitRequest(BaseModel):
    """Payload to submit application for initial review."""

    submission_notes: str | None = None


class ApplicationResubmitRequest(BaseModel):
    """Payload to resubmit application after addressing requested corrections."""

    submission_notes: str | None = None


class ApplicationWithdrawRequest(BaseModel):
    """Payload to withdraw an in-progress application."""

    reason: str | None = None


# ==============================================================================
# Revisions, Reviews and Corrections
# ==============================================================================


class ApplicationRevisionResponse(BaseModel):
    """Snapshot data for an immutable application revision."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    revision_number: int
    snapshot_data: dict[str, Any]
    submitted_by_user_id: UUID
    submission_notes: str | None = None
    created_at: datetime


class CorrectionItem(BaseModel):
    """Itemized correction instructions for a specific field or document."""

    model_config = ConfigDict(str_strip_whitespace=True)

    field_or_doc: str = Field(..., min_length=1, max_length=128)
    instructions: str = Field(..., min_length=1, max_length=2000)


class CorrectionRequestPayload(BaseModel):
    """Admin payload to request corrections."""

    model_config = ConfigDict(str_strip_whitespace=True)

    general_comments: str = Field(..., min_length=5)
    requested_changes: list[CorrectionItem] = Field(..., min_length=1)


class CorrectionRequestResponse(BaseModel):
    """Public metadata for a correction request."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reviewer_user_id: UUID
    requested_changes: list[dict[str, str]]
    general_comments: str
    status: str
    created_at: datetime
    resolved_at: datetime | None = None


class VerificationReviewResponse(BaseModel):
    """Historical verification review record."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reviewer_user_id: UUID
    decision: str
    decision_reason: str
    review_checklist: dict[str, Any] | None = None
    created_at: datetime


class DuplicateCandidateResponse(BaseModel):
    """Suspected duplicate registration candidate."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    matched_application_id: UUID | None = None
    matched_organization_id: UUID | None = None
    match_signals: list[dict[str, Any]]
    confidence_score: float
    is_reviewed: bool
    resolution_notes: str | None = None
    created_at: datetime


# ==============================================================================
# Platform Admin Review Actions
# ==============================================================================


class ReviewApproveRequest(BaseModel):
    """Platform admin payload to approve an NGO application."""

    model_config = ConfigDict(str_strip_whitespace=True)

    decision_reason: str = Field(..., min_length=3)
    review_checklist: dict[str, Any] | None = None


class ReviewRejectRequest(BaseModel):
    """Platform admin payload to formally reject an application."""

    model_config = ConfigDict(str_strip_whitespace=True)

    rejection_reason: str = Field(..., min_length=5)


# ==============================================================================
# Application Summary and Detail Responses
# ==============================================================================


class ApplicationSummaryResponse(BaseModel):
    """Summary representation for listings and search results."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    applicant_user_id: UUID
    organization_id: UUID | None = None
    status: str
    verification_status: str
    current_revision_number: int
    legal_name: str
    display_name: str
    ngo_category: str
    registration_number: str
    official_email: str
    official_phone: str
    city: str
    district: str
    state: str
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None = None
    reviewed_at: datetime | None = None


class ApplicationDetailResponse(ApplicationSummaryResponse):
    """Comprehensive application bundle for review workspace and applicant status tracking."""

    registration_date: date | None = None
    website_url: str | None = None
    address_line1: str
    address_line2: str | None = None
    postal_code: str
    country: str
    mission_statement: str | None = None
    assistance_categories: list[str] = Field(default_factory=list)
    areas_of_operation: list[str] = Field(default_factory=list)

    primary_representative_name: str
    primary_representative_designation: str
    primary_representative_email: str
    primary_representative_phone: str

    rejection_reason: str | None = None
    previous_application_id: UUID | None = None

    documents: list[DocumentResponseSchema] = Field(default_factory=list)
    revisions: list[ApplicationRevisionResponse] = Field(default_factory=list)
    reviews: list[VerificationReviewResponse] = Field(default_factory=list)
    correction_requests: list[CorrectionRequestResponse] = Field(default_factory=list)
    duplicate_candidates: list[DuplicateCandidateResponse] = Field(default_factory=list)


class PaginatedApplicationsResponse(BaseModel):
    """Paginated response for review workspace listings."""

    items: list[ApplicationSummaryResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ==============================================================================
# Organization-First Unified Registration & Membership Schemas
# ==============================================================================


class EligibleOrganizationItem(BaseModel):
    """Minimal public identifying fields for a verified, active NGO eligible for Path A joining."""

    id: UUID
    name: str
    display_name: str | None = None
    category: str
    city: str
    district: str | None = None
    state_province: str


class EligibleOrganizationListResponse(BaseModel):
    """Paginated response for the public searchable NGO dropdown."""

    items: list[EligibleOrganizationItem]
    total: int
    skip: int = 0
    limit: int = 50


class IntegratedMembershipRequestCreate(BaseModel):
    """Payload to apply to join an existing verified, active NGO (Path A).

    Supports both unauthenticated new applicants (creating an individual account +
    membership request atomically) and already-authenticated users.
    Note: Does NOT strip whitespace globally so passwords preserve exact user input.
    """

    organization_id: UUID
    applicant_full_name: str = Field(..., min_length=2, max_length=255)
    applicant_email: str | None = Field(default=None, min_length=5, max_length=320)
    applicant_phone: str | None = Field(default=None, max_length=32)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    requested_role: str = Field(default="volunteer", max_length=64)
    branch_id: UUID | None = None
    message: str | None = Field(default=None, max_length=1000)

    @field_validator(
        "applicant_full_name",
        "applicant_email",
        "applicant_phone",
        "requested_role",
        "message",
        mode="before",
    )
    @classmethod
    def _strip_non_password_fields(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


class FirstTimeNgoRegistrationRequest(BaseModel):
    """Payload to register a new NGO and its initial administrator atomically (Path B).

    Note: Does NOT strip whitespace globally so passwords preserve exact user input.
    """

    legal_name: str = Field(..., min_length=2, max_length=255)
    display_name: str = Field(..., min_length=2, max_length=255)
    ngo_category: str = Field(default="society", max_length=64)
    registration_number: str = Field(..., min_length=2, max_length=128)
    registration_date: date | None = None

    official_email: str = Field(..., min_length=5, max_length=320)
    official_phone: str = Field(..., min_length=6, max_length=32)
    website_url: str | None = Field(default=None, max_length=255)

    address_line1: str = Field(..., min_length=2, max_length=255)
    address_line2: str | None = Field(default=None, max_length=255)
    city: str = Field(default="Kolkata", min_length=2, max_length=100)
    district: str = Field(default="Kolkata", min_length=2, max_length=100)
    state: str = Field(default="West Bengal", min_length=2, max_length=100)
    postal_code: str = Field(..., min_length=4, max_length=20)
    country: str = Field(default="India", min_length=2, max_length=50)

    mission_statement: str | None = None
    assistance_categories: list[str] = Field(default_factory=list)
    areas_of_operation: list[str] = Field(default_factory=list)

    primary_representative_name: str = Field(..., min_length=2, max_length=255)
    primary_representative_designation: str = Field(..., min_length=2, max_length=128)
    primary_representative_email: str = Field(..., min_length=5, max_length=320)
    primary_representative_phone: str = Field(..., min_length=6, max_length=32)

    password: str | None = Field(default=None, min_length=8, max_length=128)
    documents: list[DocumentUploadRequest] = Field(default_factory=list)
    submit_immediately: bool = False
    submission_notes: str | None = None
    previous_application_id: UUID | None = None

    @field_validator(
        "legal_name",
        "display_name",
        "ngo_category",
        "registration_number",
        "official_email",
        "official_phone",
        "website_url",
        "address_line1",
        "address_line2",
        "city",
        "district",
        "state",
        "postal_code",
        "country",
        "mission_statement",
        "primary_representative_name",
        "primary_representative_designation",
        "primary_representative_email",
        "primary_representative_phone",
        "submission_notes",
        mode="before",
    )
    @classmethod
    def _strip_non_password_fields(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value


# ==============================================================================
# Individual NGO Dashboard, Timeline & Factual Achievements Schemas
# ==============================================================================


class DashboardUserSummary(BaseModel):
    """Safe authenticated user profile summary for the NGO dashboard."""

    user_id: UUID
    full_name: str
    email: str | None = None
    phone: str | None = None
    account_status: str
    roles: list[str] = Field(default_factory=list)


class DashboardOrganizationSummary(BaseModel):
    """Organization identity and verification profile for an individual NGO dashboard."""

    id: UUID
    name: str
    display_name: str | None = None
    slug: str
    category: str
    registration_number: str | None = None
    registration_date: date | None = None
    official_reference: str
    status: str
    verification_status: str
    verified_at: datetime | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    website_url: str | None = None
    address_line1: str | None = None
    address_line2: str | None = None
    city: str | None = None
    state_province: str | None = None
    postal_code: str | None = None
    country_code: str | None = None
    mission_statement: str | None = None
    operating_areas: str | None = None
    jurisdiction: str | None = None
    created_at: datetime
    updated_at: datetime


class DashboardSectionProgress(BaseModel):
    """Completion state of a single onboarding/profile section."""

    key: str
    label: str
    status: str  # complete | in_progress | action_required | pending
    detail: str


class DashboardProgressSummary(BaseModel):
    """Real calculated completion metrics for profile fields and required documents."""

    profile_completed_fields: int
    profile_total_fields: int
    profile_completion_percent: int
    required_documents_uploaded: int
    required_documents_total: int
    total_documents_uploaded: int
    sections: list[DashboardSectionProgress] = Field(default_factory=list)


class DashboardTimelineEvent(BaseModel):
    """Chronological timeline entry strictly backed by persisted timestamps/events."""

    id: str
    event_type: str
    title: str
    description: str
    status: str  # completed | current | action_required | rejected
    occurred_at: datetime | None = None
    actor_label: str | None = None


class DashboardBranchSummary(BaseModel):
    """Minimal branch summary scoped to the authenticated NGO user's permissions."""

    id: UUID
    name: str
    branch_code: str
    is_headquarters: bool
    operational_status: str
    city: str | None = None
    state_province: str | None = None


class DashboardModulePermission(BaseModel):
    """Server-computed operational module availability for the NGO dashboard."""

    key: str
    label: str
    description: str
    route: str
    enabled: bool
    locked_reason: str | None = None


class DashboardOperationalSummary(BaseModel):
    """Real persisted operational counts and modules for an NGO."""

    is_operational_active: bool
    active_administrators_count: int = 0
    active_owners_count: int = 0
    active_members_count: int = 0
    pending_invitations_count: int = 0
    pending_membership_requests_count: int = 0
    approved_membership_requests_count: int = 0
    total_branches_count: int = 0
    active_branches_count: int = 0
    standby_branches_count: int = 0
    need_pool_count: int = 0
    active_needs_count: int = 0
    pending_collaboration_requests_count: int = 0
    has_headquarters: bool = False
    headquarters_city: str | None = None
    branches: list[DashboardBranchSummary] = Field(default_factory=list)
    permitted_modules: list[DashboardModulePermission] = Field(default_factory=list)


class DashboardAchievementItem(BaseModel):
    """Factual milestone strictly backed by a real persisted database record."""

    key: str
    title: str
    description: str
    category: str  # verification | compliance | infrastructure | team | activity
    achieved_at: datetime
    source_record_type: str
    source_record_id: str
    metric_value: str | None = None


class DashboardActivityItem(BaseModel):
    """Recent persisted audit/activity entry scoped to this NGO."""

    id: str
    event_type: str
    title: str
    description: str
    occurred_at: datetime


class DashboardNotificationItem(BaseModel):
    """Actionable real status notification derived from persisted NGO records."""

    id: str
    severity: str  # info | warning | success | error
    title: str
    message: str
    created_at: datetime | None = None
    action_label: str | None = None
    action_route: str | None = None


class NgoDashboardResponse(BaseModel):
    """Organization-scoped individual NGO dashboard response (pending or verified)."""

    dashboard_mode: (
        str  # pending_onboarding | verified_operational | suspended | applicant_only
    )
    display_status: str
    status_explanation: str
    user: DashboardUserSummary
    organization: DashboardOrganizationSummary | None = None
    application: ApplicationDetailResponse | None = None
    progress: DashboardProgressSummary | None = None
    timeline: list[DashboardTimelineEvent] = Field(default_factory=list)
    operational_summary: DashboardOperationalSummary
    achievements: list[DashboardAchievementItem] = Field(default_factory=list)
    achievements_empty_message: str | None = None
    recent_activity: list[DashboardActivityItem] = Field(default_factory=list)
    notifications: list[DashboardNotificationItem] = Field(default_factory=list)


class StorageHealthResponse(BaseModel):
    """Sanitized, read-only private document storage diagnostic status (zero secrets)."""

    provider: str
    bucket: str | None = None
    configured: bool
    key_format: str | None = None
    supabase_host: str | None = None
    service_revision: str | None = None
    reachable: bool
    bucket_exists: bool | None = None
    bucket_is_private: bool | None = None
    access_verified: bool | None = None
    encrypted_upload_compatible: bool | None = None
    recommended_action: str | None = None
    file_size_limit: int | None = None
    allowed_mime_types: list[str] | None = None
    status: str
    diagnostic_code: str
    diagnostic_message: str
