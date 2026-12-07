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
    VolunteerInvitationStatus,
)


class WorkerProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    skills: list[str] | None = None
    languages: list[str] | None = None
    availability: str | None = Field(default=None, max_length=128)
    experience_summary: str | None = Field(default=None, max_length=2000)
    location_city: str | None = Field(default=None, max_length=128)
    location_state: str | None = Field(default=None, max_length=128)
    location_postal_code: str | None = Field(default=None, max_length=32)
    emergency_contact_name: str | None = Field(default=None, max_length=255)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)


class GovernmentIDUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_type: GovernmentIDType
    document_number: str | None = Field(default=None, max_length=64)
    front_file_name: str = Field(..., min_length=1, max_length=255)
    front_mime_type: str = Field(..., min_length=3, max_length=128)
    front_content_base64: str = Field(..., min_length=4)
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
    account_status: str
    member_code: str | None = None
    account_category: AccountCategory | None = None
    roles: list[str]
    skills: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    availability: str | None = None
    experience_summary: str | None = None
    location_city: str | None = None
    location_state: str | None = None
    location_postal_code: str | None = None
    emergency_contact_name: str | None = None
    emergency_contact_phone: str | None = None
    government_id: GovernmentIDMetadataResponse | None = None
    memberships: list[MemberSummaryResponse] = Field(default_factory=list)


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
