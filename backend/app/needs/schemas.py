"""Pydantic v2 request and response schemas for Community Needs, Reporter Distribution,
Verification Lifecycle, Exclusive Occupancy, Private Evidence, and Collaborations.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.needs.enums import (
    CollaborationStatus,
    NeedCategory,
    NeedDistributionMode,
    NeedOccupancyStatus,
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
    NeedVerificationStatus,
)


class ResourceRequirementSchema(BaseModel):
    """Single resource item and quantity required or contributed."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str = Field(..., min_length=1, max_length=120)
    quantity: float = Field(..., gt=0)
    unit: str = Field(..., min_length=1, max_length=40)


class NeedCreateRequest(BaseModel):
    """Payload to submit a privacy-safe community need from an authorized source."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    title: str = Field(..., min_length=4, max_length=200)
    description: str = Field(..., min_length=10, max_length=4000)
    category: NeedCategory = NeedCategory.OTHER
    additional_categories: list[NeedCategory] = Field(
        default_factory=list,
        max_length=8,
    )
    urgency: NeedUrgency = NeedUrgency.MEDIUM
    locality: str | None = Field(default=None, max_length=150)
    pin_code: str | None = Field(default=None, max_length=16)
    ward_or_gp: str | None = Field(default=None, max_length=120)
    landmark: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str = Field(..., min_length=2, max_length=100)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    affected_people_count: int | None = Field(default=None, ge=0, le=10_000_000)
    affected_families_count: int | None = Field(default=None, ge=0, le=10_000_000)
    required_resources: list[ResourceRequirementSchema] = Field(
        default_factory=list,
        max_length=25,
    )
    required_skills: list[dict[str, Any]] = Field(
        default_factory=list,
        max_length=30,
    )
    manpower_required: bool = False
    min_manpower_required: int | None = Field(default=None, ge=1, le=100_000)
    disclose_source: bool = False
    target_date: date | None = None
    timeframe_label: str | None = Field(default=None, max_length=100)
    distribution_mode: NeedDistributionMode | None = None
    target_organization_id: UUID | None = None
    geo_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    geo_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    geo_accuracy_meters: float | None = Field(default=None, ge=0.0, le=100_000.0)
    geo_captured_at: datetime | None = None
    observed_at: datetime | None = None
    ai_provenance: dict[str, Any] | None = None

    @field_validator("country_code")
    @classmethod
    def _upper_country_code(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def _validate_geo_and_distribution(self) -> NeedCreateRequest:
        has_lat = self.geo_latitude is not None
        has_lon = self.geo_longitude is not None
        if has_lat != has_lon:
            raise ValueError(
                "Both geo_latitude and geo_longitude must be supplied together."
            )
        if has_lat and has_lon:
            assert self.geo_latitude is not None and self.geo_longitude is not None
            if not math.isfinite(self.geo_latitude) or not math.isfinite(
                self.geo_longitude
            ):
                raise ValueError("GPS coordinates must be finite numeric values.")
            if abs(self.geo_latitude) < 1e-6 and abs(self.geo_longitude) < 1e-6:
                raise ValueError(
                    "Invalid (0, 0) GPS coordinates cannot be persisted as a field location."
                )
        if self.geo_accuracy_meters is not None and not math.isfinite(
            self.geo_accuracy_meters
        ):
            raise ValueError("GPS accuracy must be a finite non-negative number.")
        if (
            self.distribution_mode == NeedDistributionMode.SPECIFIC_NGO
            and self.target_organization_id is None
        ):
            raise ValueError(
                "target_organization_id is required when distribution_mode is 'specific_ngo'."
            )
        return self


class NeedEvidenceUploadRequest(BaseModel):
    """Private evidence upload payload attached to an independent reporter need."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=128)
    content_base64: str = Field(..., min_length=4, max_length=14_000_000)
    attachment_kind: Literal[
        "photograph",
        "geo_tagged_photograph",
        "form_document",
        "supporting_document",
    ] = "supporting_document"
    caption: str | None = Field(default=None, max_length=500)


class NeedEvidenceAttachmentSummary(BaseModel):
    """Privacy-safe attachment metadata exposed to authorized reviewers and submitters."""

    id: str
    file_name: str
    mime_type: str
    file_size_bytes: int
    attachment_kind: str
    caption: str | None = None
    uploaded_at: datetime


class NeedReviewFlagItem(BaseModel):
    """Non-accusatory advisory review signal for human NGO reviewers."""

    code: str
    severity: Literal["info", "warning"] = "warning"
    label: str
    detail: str


class NeedVerificationRequest(BaseModel):
    """NGO legitimacy review action — strictly separate from operational acceptance."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    decision: Literal["start_review", "verify", "reject"]
    notes: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _validate_reason_on_reject(self) -> NeedVerificationRequest:
        if self.decision == "reject":
            text_reason = (self.reason or self.notes or "").strip()
            if len(text_reason) < 5:
                raise ValueError(
                    "A rejection reason of at least 5 characters is required."
                )
        return self


class NeedAcceptRequest(BaseModel):
    """Atomic exclusive acceptance of a verified need by an authorized NGO."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    branch_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class NeedReleaseRequest(BaseModel):
    """Decline/release operational responsibility and publish a verified need into the Verified Needs Pool."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1000)


class NeedInquiryResponseInput(BaseModel):
    """Reporter response to a Needs Officer inquiry / clarification request."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    response_message: str = Field(..., min_length=3, max_length=2000)
    additional_context: str | None = Field(default=None, max_length=2000)


class NeedAuditLogEntryResponse(BaseModel):
    """Read-only immutable audit trail entry for a community need lifecycle transition."""

    id: UUID
    need_id: UUID
    organization_id: UUID | None = None
    organization_name: str | None = None
    actor_user_id: UUID
    actor_role: str
    action: str
    from_state: str | None = None
    to_state: str | None = None
    reason: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class NeedAuditLogListResponse(BaseModel):
    """Chronological immutable audit history for a community need."""

    items: list[NeedAuditLogEntryResponse]
    total: int


class CollaborationRequestCreate(BaseModel):
    """Payload for an active NGO to submit a collaboration request on a need."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    proposed_contribution: str = Field(..., min_length=5, max_length=2000)
    contributed_resources: list[ResourceRequirementSchema] = Field(
        default_factory=list,
        max_length=25,
    )
    branch_id: UUID | None = None


class CollaborationUpdateRequest(BaseModel):
    """Payload for an NGO to update, modify, or cancel its own collaboration."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    status: CollaborationStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    progress_notes: str | None = Field(default=None, max_length=2000)
    proposed_contribution: str | None = Field(
        default=None, min_length=5, max_length=2000
    )
    contributed_resources: list[ResourceRequirementSchema] | None = Field(
        default=None,
        max_length=25,
    )
    reason: str | None = Field(default=None, max_length=1000)


class CollaborationReviewRequest(BaseModel):
    """Payload for Platform Admin or submitting NGO to approve or decline a request."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    decision: str = Field(..., pattern="^(approve|decline)$")
    decision_reason: str | None = Field(default=None, max_length=1000)


class NeedCollaboratorPublicSummary(BaseModel):
    """Non-sensitive summary of an NGO actively participating on a need."""

    organization_id: UUID
    organization_name: str
    status: CollaborationStatus
    committed_at: datetime | None = None


class NeedCollaborationResponse(BaseModel):
    """Detailed representation of an NGO's collaboration request or commitment."""

    id: UUID
    need_id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    status: CollaborationStatus
    proposed_contribution: str
    contributed_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    progress_percent: int | None = None
    progress_notes: str | None = None
    decision_reason: str | None = None
    reviewed_at: datetime | None = None
    committed_at: datetime | None = None
    completed_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None
    created_at: datetime
    updated_at: datetime


class ResourceCoverageSummaryItem(BaseModel):
    """Consolidated resource coverage across accepted, in-progress, completed, and requested contributions."""

    name: str
    unit: str
    required_quantity: float | None = None
    committed_quantity: float = 0.0
    completed_quantity: float = 0.0
    pending_requested_quantity: float = 0.0
    remaining_quantity: float | None = None


class ContributionSummaryResponse(BaseModel):
    """Consolidated multi-NGO contribution summary against a verified community need."""

    requested_count: int = 0
    accepted_count: int = 0
    in_progress_count: int = 0
    completed_count: int = 0
    cancelled_or_declined_count: int = 0
    resource_coverage: list[ResourceCoverageSummaryItem] = Field(default_factory=list)


class NeedsCapabilitiesResponse(BaseModel):
    """Server-computed capabilities for the caller within the Needs module."""

    can_view_needs: bool
    can_create_need: bool
    can_request_collaboration: bool
    can_update_collaboration: bool
    organization_id: UUID | None = None
    organization_name: str | None = None


class NeedPoolItemResponse(BaseModel):
    """Privacy-safe community need representation for the Need Pool, Reporter Queue, and listings."""

    id: UUID
    title: str
    description: str
    category: NeedCategory
    additional_categories: list[NeedCategory] = Field(default_factory=list)
    urgency: NeedUrgency
    locality: str | None = None
    pin_code: str | None = None
    ward_or_gp: str | None = None
    landmark: str | None = None
    city: str
    district: str | None = None
    state_province: str
    country_code: str
    affected_people_count: int | None = None
    affected_families_count: int | None = None
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    required_skills: list[dict[str, Any]] = Field(default_factory=list)
    manpower_required: bool = False
    min_manpower_required: int | None = None
    status: NeedStatus
    source_disclosed: bool
    source_type: NeedSourceType | None = None
    source_label: str | None = None
    submitting_organization_name: str | None = None
    target_date: date | None = None
    timeframe_label: str | None = None

    # Distribution, verification & exclusive occupancy
    distribution_mode: NeedDistributionMode = NeedDistributionMode.NGO_DIRECT
    target_organization_id: UUID | None = None
    target_organization_name: str | None = None
    verification_status: NeedVerificationStatus = NeedVerificationStatus.VERIFIED
    verified_at: datetime | None = None
    verified_by_organization_name: str | None = None
    verification_notes: str | None = None
    rejection_reason: str | None = None
    inquiry_message: str | None = None
    inquiry_requested_at: datetime | None = None
    inquiry_requested_by_organization_name: str | None = None
    inquiry_response: str | None = None
    inquiry_responded_at: datetime | None = None
    invalid_category: str | None = None
    accepted_field_submission_id: UUID | None = None
    occupancy_status: NeedOccupancyStatus = NeedOccupancyStatus.UNCLAIMED
    occupancy_label: str = "Available"
    claimed_by_my_organization: bool = False
    is_occupied_by_other_ngo: bool = False
    claimed_at: datetime | None = None
    released_to_pool_at: datetime | None = None
    release_reason: str | None = None

    # GPS, AI provenance, private evidence & advisory review flags
    geo_latitude: float | None = None
    geo_longitude: float | None = None
    geo_accuracy_meters: float | None = None
    geo_captured_at: datetime | None = None
    observed_at: datetime | None = None
    ai_assisted: bool = False
    evidence_count: int = 0
    evidence_attachments: list[NeedEvidenceAttachmentSummary] = Field(
        default_factory=list
    )
    review_flags: list[NeedReviewFlagItem] = Field(default_factory=list)

    # Server-computed action capabilities for caller
    can_verify: bool = False
    can_accept_responsibility: bool = False
    can_release_to_pool: bool = False

    active_collaborators_count: int = 0
    active_collaborators: list[NeedCollaboratorPublicSummary] = Field(
        default_factory=list
    )
    my_collaboration: NeedCollaborationResponse | None = None
    can_request_collaboration: bool = False
    created_at: datetime
    updated_at: datetime


class NeedDetailResponse(NeedPoolItemResponse):
    """Full privacy-safe detail view of a community need."""

    can_review_collaborations: bool = False
    incoming_collaboration_requests: list[NeedCollaborationResponse] = Field(
        default_factory=list
    )
    contribution_summary: ContributionSummaryResponse | None = None


class NeedPoolListResponse(BaseModel):
    """Paginated response for the Verified Need Pool listing."""

    items: list[NeedPoolItemResponse]
    total: int
    skip: int
    limit: int
    capabilities: NeedsCapabilitiesResponse


class ReporterSubmissionQueueResponse(BaseModel):
    """Paginated NGO review queue for Independent Field Reporter submissions."""

    items: list[NeedPoolItemResponse]
    total: int
    pending_verification_count: int = 0
    verified_unclaimed_count: int = 0
    skip: int
    limit: int
    capabilities: NeedsCapabilitiesResponse


class MyReporterNeedsListResponse(BaseModel):
    """List of needs submitted by the authenticated Independent Field Reporter / Social Worker."""

    items: list[NeedPoolItemResponse]
    total: int


class ActiveNeedItemResponse(BaseModel):
    """Combined view separating overall community need status from NGO contribution status."""

    need: NeedPoolItemResponse
    collaboration: NeedCollaborationResponse
    is_shared_need: bool
    can_update_collaboration: bool
    allowed_next_statuses: list[CollaborationStatus] = Field(default_factory=list)


class ActiveNeedsListResponse(BaseModel):
    """Paginated response for the current NGO's accepted/active/completed needs."""

    items: list[ActiveNeedItemResponse]
    total: int
    skip: int
    limit: int
    counts_by_status: dict[str, int] = Field(default_factory=dict)
    capabilities: NeedsCapabilitiesResponse
