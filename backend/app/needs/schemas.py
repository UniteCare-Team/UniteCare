"""Pydantic v2 request and response schemas for Community Needs and Collaborations."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.needs.enums import (
    CollaborationStatus,
    NeedCategory,
    NeedSourceType,
    NeedStatus,
    NeedUrgency,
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
    urgency: NeedUrgency = NeedUrgency.MEDIUM
    locality: str | None = Field(default=None, max_length=150)
    city: str = Field(..., min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str = Field(..., min_length=2, max_length=100)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    required_resources: list[ResourceRequirementSchema] = Field(
        default_factory=list,
        max_length=25,
    )
    disclose_source: bool = False
    target_date: date | None = None
    timeframe_label: str | None = Field(default=None, max_length=100)

    @field_validator("country_code")
    @classmethod
    def _upper_country_code(cls, value: str) -> str:
        return value.strip().upper()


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
    """Payload for an NGO to update its own collaboration progress or status."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    status: CollaborationStatus | None = None
    progress_percent: int | None = Field(default=None, ge=0, le=100)
    progress_notes: str | None = Field(default=None, max_length=2000)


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
    created_at: datetime
    updated_at: datetime


class NeedsCapabilitiesResponse(BaseModel):
    """Server-computed capabilities for the caller within the Needs module."""

    can_view_needs: bool
    can_create_need: bool
    can_request_collaboration: bool
    can_update_collaboration: bool
    organization_id: UUID | None = None
    organization_name: str | None = None


class NeedPoolItemResponse(BaseModel):
    """Privacy-safe community need representation for the Need Pool and listings."""

    id: UUID
    title: str
    description: str
    category: NeedCategory
    urgency: NeedUrgency
    locality: str | None = None
    city: str
    district: str | None = None
    state_province: str
    country_code: str
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    status: NeedStatus
    source_disclosed: bool
    source_type: NeedSourceType | None = None
    source_label: str | None = None
    submitting_organization_name: str | None = None
    target_date: date | None = None
    timeframe_label: str | None = None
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


class NeedPoolListResponse(BaseModel):
    """Paginated response for the Need Pool listing."""

    items: list[NeedPoolItemResponse]
    total: int
    skip: int
    limit: int
    capabilities: NeedsCapabilitiesResponse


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
