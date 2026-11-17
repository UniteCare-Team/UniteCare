"""Pydantic schemas for lifecycle API requests and responses."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.lifecycle.enums import (
    ActivityType,
    ClosureCheckType,
    ClosureReadinessStatus,
    ReactivationStatus,
    ReminderMilestone,
    StandbyStatus,
)


class ActivityEventRequest(BaseModel):
    """Payload to record an activity event."""

    event_id: str = Field(..., description="Unique idempotency ID for deduplication")
    organization_id: UUID = Field(..., description="Target organization ID")
    branch_id: UUID | None = Field(
        None, description="Target branch ID if branch-scoped"
    )
    activity_type: ActivityType = Field(..., description="Activity type")
    occurred_at: datetime = Field(..., description="UTC timestamp of the activity")
    actor_id: UUID | None = Field(None, description="Actor who performed the activity")
    source: str = Field("api", description="Originating service or source")
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary event metadata"
    )


class StandbyRequest(BaseModel):
    """Payload to place an entity into standby."""

    duration_days: int = Field(
        ..., ge=1, le=90, description="Requested standby duration in days"
    )
    reason: str = Field(
        ..., min_length=3, max_length=500, description="Reason for standby"
    )


class StandbyExtensionRequest(BaseModel):
    """Payload to request a standby duration extension."""

    extension_days: int = Field(
        ..., ge=1, le=90, description="Requested additional days"
    )
    reason: str = Field(
        ..., min_length=3, max_length=500, description="Justification for extension"
    )


class StandbyExtensionReviewRequest(BaseModel):
    """Platform Admin decision on a standby extension."""

    approved: bool = Field(
        ..., description="True to approve extension; False to reject"
    )
    review_notes: str | None = Field(
        None, max_length=500, description="Optional review notes"
    )


class ReactivationSubmissionRequest(BaseModel):
    """Payload to submit a formal reactivation request."""

    model_config = ConfigDict(extra="forbid")

    entity_id: UUID = Field(
        ..., description="Organization or Branch UUID to reactivate"
    )
    is_branch: bool = Field(
        ..., description="True if target is a branch; False if organization"
    )
    updated_information: dict[str, Any] = Field(
        ...,
        min_length=1,
        description="Updated organizational or branch operational details",
    )
    document_reference_ids: list[str] = Field(
        default_factory=list,
        description="IDs of updated uploaded verification documents",
    )


class ReactivationReviewRequest(BaseModel):
    """Platform Admin decision on a reactivation request."""

    model_config = ConfigDict(extra="forbid")

    approved: bool = Field(..., description="True to approve; False to reject")
    reason: str = Field(
        ..., min_length=3, max_length=500, description="Decision explanation"
    )


class BranchClosureRequest(BaseModel):
    """Payload to initiate branch closure."""

    reason: str = Field(
        ..., min_length=3, max_length=500, description="Reason for closure"
    )


# ==============================================================================
# Response Models
# ==============================================================================


class StandbyResponse(BaseModel):
    """Standby details response."""

    standby_id: UUID
    entity_id: UUID
    is_branch: bool
    status: StandbyStatus
    approved_duration_days: int
    started_at: datetime
    expires_at: datetime
    reason: str
    resumed_at: datetime | None = None
    extension_requested_days: int | None = None
    extension_approved: bool | None = None


class InactivitySummaryResponse(BaseModel):
    """Inactivity evaluation and warning summary."""

    effective_elapsed_days: int
    remaining_days: int
    due_milestone: ReminderMilestone | None = None
    is_threshold_reached: bool
    eligible_for_inactive_transition: bool


class ReactivationResponse(BaseModel):
    """Reactivation request status response."""

    request_id: UUID
    entity_id: UUID
    is_branch: bool
    status: ReactivationStatus
    requested_at: datetime
    reverification_completed: bool
    reverification_notes: str | None = None
    reviewed_at: datetime | None = None
    decision_reason: str | None = None


class EntityLifecycleResponse(BaseModel):
    """Complete lifecycle standing response for organization or branch."""

    entity_id: UUID
    is_branch: bool
    organization_id: UUID
    current_state: str
    last_meaningful_activity_at: datetime
    updated_at: datetime
    active_standby: StandbyResponse | None = None
    latest_reactivation: ReactivationResponse | None = None
    inactivity_summary: InactivitySummaryResponse


class ClosureCheckItemResponse(BaseModel):
    """Individual closure check item."""

    check_type: ClosureCheckType
    status: ClosureReadinessStatus
    outstanding_count: int
    details: str
    error_message: str | None = None


class ClosureReadinessResponse(BaseModel):
    """Branch or organization closure readiness assessment."""

    entity_id: UUID
    is_branch: bool
    evaluated_at: datetime
    is_closure_ready: bool
    checks: list[ClosureCheckItemResponse]
    blocking_reasons: list[str]


class LifecycleEventItemResponse(BaseModel):
    """Lifecycle audit log entry."""

    event_name: str
    organization_id: UUID
    branch_id: UUID | None
    actor_id: UUID | None
    previous_state: str | None
    new_state: str
    timestamp: datetime
    reason: str | None
    approval_reference: str | None


class PlatformAdminOverviewResponse(BaseModel):
    """Platform-wide lifecycle overview summary for Platform Admin."""

    total_active_organizations: int
    total_standby_organizations: int
    total_inactive_organizations: int
    total_suspended_organizations: int
    total_branches: int
    total_standby_branches: int
    total_closure_pending_branches: int
    pending_reactivations_count: int
    upcoming_warnings_count: int
