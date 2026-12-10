"""Pydantic v2 schemas for UniteCare Members, Volunteer Invitations, Government IDs, Independent Workers & Submissions."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.members.enums import (
    AccountCategory,
    GovernmentIDType,
    GovernmentIDVerificationStatus,
    MembershipStatus,
    SubmissionStatus,
    SubmissionUrgency,
    VolunteerAssignmentStatus,
    VolunteerInvitationStatus,
)


class WorkerProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    contact_email: str | None = Field(default=None, max_length=320)
    profile_photo_url: str | None = Field(default=None, max_length=500000)
    address_line: str | None = Field(default=None, max_length=500)
    location_locality: str | None = Field(default=None, max_length=150)
    location_city: str | None = Field(default=None, max_length=128)
    location_district: str | None = Field(default=None, max_length=128)
    location_state: str | None = Field(default=None, max_length=128)
    location_postal_code: str | None = Field(default=None, max_length=32)
    skills: list[str] | None = None
    qualifications: list[str] | None = None
    languages: list[str] | None = None
    availability: str | None = Field(default=None, max_length=128)
    experience_summary: str | None = Field(default=None, max_length=2000)
    role_specific_notes: str | None = Field(default=None, max_length=2000)
    emergency_contact_name: str | None = Field(default=None, max_length=255)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)
    ai_assist_enabled: bool | None = None


class GovernmentIDUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: GovernmentIDType
    document_number: str | None = Field(default=None, max_length=64)
    front_file_name: str = Field(..., min_length=1, max_length=255)
    front_mime_type: str | None = Field(default=None, max_length=128)
    front_content_base64: str = Field(...)
    back_file_name: str | None = Field(default=None, max_length=255)
    back_mime_type: str | None = Field(default=None, max_length=128)
    back_content_base64: str | None = None


class GovernmentIDMetadataResponse(BaseModel):
    id: UUID
    user_id: UUID
    document_type: GovernmentIDType
    document_number_masked: str | None = None
    front_mime_type: str
    front_file_size: int
    has_back_side: bool = False
    back_mime_type: str | None = None
    back_file_size: int | None = None
    is_encrypted: bool = True
    verification_status: GovernmentIDVerificationStatus
    reviewed_by_user_id: UUID | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    retention_expires_at: datetime | None = None
    created_at: datetime


class GovernmentIDReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: GovernmentIDVerificationStatus
    notes: str | None = Field(default=None, max_length=1000)


class MemberSummaryResponse(BaseModel):
    id: UUID
    member_code: str
    user_id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    full_name: str | None = None
    phone: str | None = None
    role_code: str
    status: MembershipStatus
    is_primary_ngo: bool = True
    gov_id_status: GovernmentIDVerificationStatus | None = None
    joined_at: datetime | None = None
    last_activity_at: datetime | None = None
    status_reason: str | None = None
    created_at: datetime


class MemberListResponse(BaseModel):
    items: list[MemberSummaryResponse]
    total: int
    page: int
    page_size: int


class MemberUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    branch_id: UUID | None = None
    clear_branch: bool = False
    role_code: str | None = None
    status: MembershipStatus | None = None
    reason: str | None = Field(default=None, max_length=1000)


class MemberAuditLogResponse(BaseModel):
    id: UUID
    membership_id: UUID | None = None
    organization_id: UUID
    branch_id: UUID | None = None
    target_user_id: UUID
    actor_user_id: UUID | None = None
    action: str
    details: dict[str, Any] | None = None
    created_at: datetime


class VolunteerInvitationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    phone: str = Field(..., description="E.164 mobile number with '+' prefix.")
    email: str | None = Field(default=None, max_length=320)
    invitee_name: str | None = Field(default=None, max_length=255)
    branch_id: UUID | None = None
    intended_role: str = Field(default="volunteer")
    message: str | None = Field(default=None, max_length=1000)
    expires_in_days: int = Field(default=7, ge=1, le=30)
    locale: str = Field(default="en", max_length=10)


class VolunteerInvitationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    invitee_phone: str
    invitee_email: str | None = None
    invitee_name: str | None = None
    existing_user_id: UUID | None = None
    is_existing_user: bool = False
    intended_role: str
    invite_code: str
    message: str | None = None
    delivery_channel: str
    delivery_status: str
    resend_count: int = 0
    last_resent_at: datetime | None = None
    status: VolunteerInvitationStatus
    invited_by_user_id: UUID
    expires_at: datetime
    redeemed_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime


class VolunteerInvitationRedeemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    invite_code: str = Field(..., min_length=4, max_length=32)


class MobileMembershipRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    organization_id: UUID
    branch_id: UUID | None = None
    requested_role: str = Field(default="volunteer")
    message: str | None = Field(default=None, max_length=1000)


class RequestCorrectionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    correction_notes: str = Field(..., min_length=3, max_length=1000)


class UserProfileResponse(BaseModel):
    user_id: UUID
    full_name: str | None = None
    phone: str | None = None
    email: str | None = None
    contact_email: str | None = None
    profile_photo_url: str | None = None
    address_line: str | None = None
    location_locality: str | None = None
    location_district: str | None = None
    account_status: str
    member_code: str | None = None
    account_category: AccountCategory | None = None
    roles: list[str]
    skills: list[str] = Field(default_factory=list)
    qualifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    availability: str | None = None
    is_available: bool = True
    availability_locked: bool = False
    availability_lock_reason: str | None = None
    manual_unavailable_reason: str | None = None
    ai_assist_enabled: bool = True
    active_assignments_count: int = 0
    experience_summary: str | None = None
    role_specific_notes: str | None = None
    location_city: str | None = None
    location_state: str | None = None
    location_postal_code: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    government_id: GovernmentIDMetadataResponse | None = None
    memberships: list[MemberSummaryResponse] = Field(default_factory=list)


class AvailabilityStatusResponse(BaseModel):
    is_available: bool
    is_locked: bool
    lock_reason: str | None = None
    manual_unavailable_reason: str | None = None
    active_assignments_count: int = 0
    availability_preference: str | None = None


class AvailabilityUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_available: bool
    unavailable_reason: str | None = Field(default=None, max_length=255)
    availability_preference: str | None = Field(default=None, max_length=128)


class AssignmentCompletionEvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=128)
    file_size_bytes: int = Field(default=0, ge=0, le=10485760)
    caption: str | None = Field(default=None, max_length=255)
    uploaded_at: datetime | None = None


class VolunteerTaskAssignmentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigned_user_id: UUID
    branch_id: UUID | None = None
    need_id: UUID | None = None
    collaboration_id: UUID | None = None
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    instructions: str | None = Field(default=None, max_length=3000)
    location_text: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    required_skills: list[str] = Field(default_factory=list)
    urgency: SubmissionUrgency = Field(default=SubmissionUrgency.MEDIUM)
    scheduled_date: datetime | None = None
    due_at: datetime | None = None
    coordinator_name: str | None = Field(default=None, max_length=255)
    coordinator_phone: str | None = Field(default=None, max_length=32)
    coordinator_email: str | None = Field(default=None, max_length=320)


class AssignmentDeclineRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str | None = Field(default=None, max_length=1000)


class AssignmentProgressUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: VolunteerAssignmentStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    progress_notes: str | None = Field(default=None, max_length=2000)


class AssignmentCompleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    completion_notes: str | None = Field(default=None, max_length=3000)
    completion_evidence: list[AssignmentCompletionEvidenceItem] = Field(
        default_factory=list
    )


class AssignmentCancelRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1000)


class AssignmentReassignRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    new_assigned_user_id: UUID
    branch_id: UUID | None = None
    reason: str = Field(..., min_length=5, max_length=1000)
    instructions: str | None = Field(default=None, max_length=3000)


class VolunteerTaskAssignmentResponse(BaseModel):
    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    need_id: UUID | None = None
    need_title: str | None = None
    collaboration_id: UUID | None = None
    assigned_user_id: UUID
    assigned_user_name: str | None = None
    assigned_member_code: str | None = None
    assigned_by_user_id: UUID | None = None
    title: str
    description: str
    instructions: str | None = None
    location_text: str | None = None
    city: str | None = None
    state_province: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    urgency: SubmissionUrgency
    status: VolunteerAssignmentStatus
    scheduled_date: datetime | None = None
    due_at: datetime | None = None
    coordinator_name: str | None = None
    coordinator_phone: str | None = None
    coordinator_email: str | None = None
    progress_percent: int = 0
    progress_notes: str | None = None
    completion_notes: str | None = None
    completion_evidence: list[dict[str, Any]] = Field(default_factory=list)
    accepted_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    declined_at: datetime | None = None
    decline_reason: str | None = None
    cancelled_at: datetime | None = None
    cancelled_by_user_id: UUID | None = None
    cancellation_reason: str | None = None
    reassigned_from_assignment_id: UUID | None = None
    reassignment_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class OrganizationAssignmentListResponse(BaseModel):
    items: list[VolunteerTaskAssignmentResponse] = Field(default_factory=list)
    total: int = 0
    counts_by_status: dict[str, int] = Field(default_factory=dict)
    can_manage_assignments: bool = False


class OrganizationAssignmentDetailResponse(BaseModel):
    assignment: VolunteerTaskAssignmentResponse
    audit_history: list[MemberAuditLogResponse] = Field(default_factory=list)


class VolunteerTaskAssignmentActionResponse(BaseModel):
    assignment: VolunteerTaskAssignmentResponse
    availability: AvailabilityStatusResponse


class VolunteerTaskAssignmentListResponse(BaseModel):
    items: list[VolunteerTaskAssignmentResponse] = Field(default_factory=list)
    total: int = 0
    availability: AvailabilityStatusResponse


class FieldSubmissionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3, max_length=255)
    category: str = Field(default="other", max_length=64)
    description: str = Field(..., min_length=10, max_length=5000)
    location_text: str | None = Field(default=None, max_length=255)
    urgency: SubmissionUrgency = Field(default=SubmissionUrgency.MEDIUM)
    selected_organization_ids: list[UUID] = Field(default_factory=list)


class FieldSubmissionReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: SubmissionStatus
    review_notes: str | None = Field(default=None, max_length=2000)


class FieldSubmissionResponse(BaseModel):
    id: UUID
    reporter_user_id: UUID
    reporter_display_name: str | None = None
    title: str
    category: str
    description: str
    location_text: str | None = None
    urgency: SubmissionUrgency
    selected_organization_ids: list[UUID]
    status: SubmissionStatus
    reviewed_by_user_id: UUID | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class VolunteerAssignmentResponse(BaseModel):
    membership_id: UUID
    member_code: str
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    role_code: str
    status: MembershipStatus
    joined_at: datetime | None = None


class RecoveryAuthorizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    organization_id: UUID | None = None
    new_phone_hint: str | None = Field(default=None, max_length=32)
    reason: str = Field(..., min_length=5, max_length=500)
    expires_in_minutes: int = Field(default=30, ge=5, le=120)


class RecoveryAuthorizeResponse(BaseModel):
    authorization_id: UUID
    user_id: UUID
    recovery_token: str
    expires_at: datetime
