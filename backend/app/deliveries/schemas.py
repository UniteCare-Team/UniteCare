"""Pydantic schemas for Stage F (Assistance Delivery & Verification) and Stage G (Need Impact Records)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.deliveries.enums import (
    DeliveryEvidenceKind,
    DeliveryEvidenceReviewStatus,
    DeliveryReportedOutcome,
    DeliveryStatus,
    DeliveryVerificationDecision,
)


class DeliveryCreateRequest(BaseModel):
    """Create a planned or immediately dispatched delivery linked to a need and NGO collaboration."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    need_id: UUID
    collaboration_id: UUID
    volunteer_assignment_id: UUID | None = None
    branch_id: UUID | None = None
    resource_name: str = Field(..., min_length=1, max_length=200)
    unit: str = Field(..., min_length=1, max_length=64)
    expected_quantity: float = Field(..., gt=0, le=1_000_000_000)
    dispatch_immediately: bool = False
    dispatched_quantity: float | None = Field(default=None, gt=0, le=1_000_000_000)
    delivery_notes: str | None = Field(default=None, max_length=2000)


class DeliveryDispatchRequest(BaseModel):
    """Transition a draft delivery to dispatched with explicit dispatched quantity."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    dispatched_quantity: float = Field(..., gt=0, le=1_000_000_000)
    dispatch_notes: str | None = Field(default=None, max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)


class DeliveryReportRequest(BaseModel):
    """Report a delivery outcome from field execution (remains unverified until officer review)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    outcome: DeliveryReportedOutcome
    reported_delivered_quantity: float = Field(..., ge=0, le=1_000_000_000)
    report_notes: str | None = Field(default=None, max_length=2000)
    expected_version: int | None = Field(default=None, ge=1)


class DeliveryEvidenceUploadRequest(BaseModel):
    """Upload private proof of delivery (document, photograph, or acknowledgement receipt)."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    evidence_kind: DeliveryEvidenceKind = DeliveryEvidenceKind.CONFIRMATION_DOCUMENT
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str = Field(..., min_length=3, max_length=100)
    content_base64: str = Field(..., min_length=4, max_length=15_000_000)
    caption: str | None = Field(default=None, max_length=500)


class DeliveryEvidenceReviewRequest(BaseModel):
    """Review a single uploaded delivery evidence item."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    decision: Literal["accept", "reject"]
    reason: str | None = Field(default=None, max_length=1000)


class DeliveryVerifyRequest(BaseModel):
    """Officer human verification decision for a reported delivery."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    decision: Literal[
        "approve_full",
        "approve_partial",
        "reject",
        "mark_disputed",
        "request_evidence",
    ]
    verified_quantity: float | None = Field(default=None, ge=0, le=1_000_000_000)
    notes: str | None = Field(default=None, max_length=2000)
    reviewed_evidence_ids: list[UUID] = Field(default_factory=list, max_length=20)
    expected_version: int | None = Field(default=None, ge=1)


class DeliveryCancelRequest(BaseModel):
    """Cancel a draft, dispatched, or awaiting-verification delivery with audit reason."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1000)
    expected_version: int | None = Field(default=None, ge=1)


class DeliveryReversalRequest(BaseModel):
    """Reverse or supersede an earlier verified delivery decision non-destructively."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    reason: str = Field(..., min_length=5, max_length=1000)
    resulting_status: Literal[
        "disputed",
        "failed",
        "delivered_awaiting_verification",
        "verified",
        "partially_delivered",
    ] = "disputed"
    corrected_verified_quantity: float | None = Field(
        default=None, ge=0, le=1_000_000_000
    )
    expected_version: int | None = Field(default=None, ge=1)


class DeliveryEvidenceSummaryResponse(BaseModel):
    """Sanitized delivery evidence metadata (storage keys omitted)."""

    id: UUID
    delivery_id: UUID
    uploaded_by_user_id: UUID
    uploaded_by_name: str | None = None
    evidence_kind: DeliveryEvidenceKind
    file_name: str
    mime_type: str
    file_size_bytes: int
    checksum_sha256: str
    caption: str | None = None
    review_status: DeliveryEvidenceReviewStatus
    reviewed_by_user_id: UUID | None = None
    reviewed_at: datetime | None = None
    rejection_reason: str | None = None
    created_at: datetime


class DeliveryVerificationResponse(BaseModel):
    """Immutable human verification or reversal record."""

    id: UUID
    delivery_id: UUID
    verifier_user_id: UUID
    verifier_name: str | None = None
    verifier_role: str
    decision: DeliveryVerificationDecision
    previous_status: DeliveryStatus
    resulting_status: DeliveryStatus
    verified_quantity: float
    notes: str | None = None
    reviewed_evidence_ids: list[str] = Field(default_factory=list)
    created_at: datetime


class DeliveryAuditLogResponse(BaseModel):
    """Immutable delivery audit log entry."""

    id: UUID
    delivery_id: UUID
    need_id: UUID
    collaboration_id: UUID
    organization_id: UUID
    branch_id: UUID | None = None
    actor_user_id: UUID
    actor_name: str | None = None
    actor_role: str
    action: str
    from_state: str | None = None
    to_state: str | None = None
    reason: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class NeedImpactRecordResponse(BaseModel):
    """Verified impact ledger row tied to a specific verified delivery decision."""

    id: UUID
    need_id: UUID
    need_title: str | None = None
    collaboration_id: UUID
    delivery_id: UUID
    delivery_code: str | None = None
    verification_id: UUID
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    category: str
    resource_name: str
    unit: str
    verified_quantity: float
    is_partial: bool
    delivered_at: datetime
    verified_at: datetime
    verified_by_user_id: UUID
    verified_by_name: str | None = None
    is_reversed: bool
    reversed_at: datetime | None = None
    reversed_by_user_id: UUID | None = None
    reversal_reason: str | None = None
    supersedes_record_id: UUID | None = None
    created_at: datetime


class AssistanceDeliveryResponse(BaseModel):
    """Operational assistance delivery representation with role-computed capabilities."""

    id: UUID
    delivery_code: str
    need_id: UUID
    need_title: str | None = None
    collaboration_id: UUID
    volunteer_assignment_id: UUID | None = None
    volunteer_assignment_title: str | None = None
    assigned_volunteer_name: str | None = None
    organization_id: UUID
    organization_name: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    category: str
    resource_name: str
    unit: str
    expected_quantity: float
    dispatched_quantity: float
    reported_delivered_quantity: float | None = None
    verified_delivered_quantity: float
    reported_outcome: DeliveryReportedOutcome | None = None
    status: DeliveryStatus
    additional_evidence_requested: bool = False
    evidence_request_note: str | None = None
    delivery_notes: str | None = None
    dispatch_notes: str | None = None
    report_notes: str | None = None
    cancellation_reason: str | None = None
    dispute_reason: str | None = None
    created_by_user_id: UUID
    dispatched_by_user_id: UUID | None = None
    reported_by_user_id: UUID | None = None
    verified_by_user_id: UUID | None = None
    cancelled_by_user_id: UUID | None = None
    dispatch_timestamp: datetime | None = None
    delivery_report_timestamp: datetime | None = None
    verification_timestamp: datetime | None = None
    cancelled_at: datetime | None = None
    version: int
    created_at: datetime
    updated_at: datetime
    evidence_count: int = 0
    evidence_items: list[DeliveryEvidenceSummaryResponse] = Field(default_factory=list)
    can_dispatch: bool = False
    can_report: bool = False
    can_verify: bool = False
    can_reverse: bool = False
    can_cancel: bool = False
    can_upload_evidence: bool = False


class AssistanceDeliveryDetailResponse(AssistanceDeliveryResponse):
    """Full detail response including verification decisions, audit trail, and impact records."""

    verifications: list[DeliveryVerificationResponse] = Field(default_factory=list)
    audit_logs: list[DeliveryAuditLogResponse] = Field(default_factory=list)
    impact_records: list[NeedImpactRecordResponse] = Field(default_factory=list)


class DeliveryListResponse(BaseModel):
    """Authorized delivery list with counts grouped by status."""

    items: list[AssistanceDeliveryResponse] = Field(default_factory=list)
    total: int = 0
    counts_by_status: dict[str, int] = Field(default_factory=dict)


class ImpactAggregateByNeed(BaseModel):
    need_id: UUID
    need_title: str
    category: str
    verified_deliveries_count: int
    total_verified_quantity: float
    reported_affected_people_estimate: int | None = None
    reported_affected_families_estimate: int | None = None


class ImpactAggregateByOrg(BaseModel):
    organization_id: UUID
    organization_name: str
    verified_deliveries_count: int
    total_verified_quantity: float


class ImpactAggregateByBranch(BaseModel):
    branch_id: UUID | None = None
    branch_name: str
    organization_id: UUID
    verified_deliveries_count: int
    total_verified_quantity: float


class ImpactAggregateByContribution(BaseModel):
    collaboration_id: UUID
    need_id: UUID
    organization_id: UUID
    organization_name: str
    committed_quantities: dict[str, float] = Field(default_factory=dict)
    verified_quantities: dict[str, float] = Field(default_factory=dict)
    verified_deliveries_count: int


class ImpactAggregateByCategory(BaseModel):
    category: str
    resource_name: str
    unit: str
    verified_deliveries_count: int
    total_verified_quantity: float


class ImpactAggregateByPeriod(BaseModel):
    period: str
    verified_deliveries_count: int
    total_verified_quantity: float


class NeedImpactSummaryResponse(BaseModel):
    """Strictly verified impact aggregation with explicit unverified exclusions."""

    total_verified_deliveries_count: int = 0
    partial_verified_deliveries_count: int = 0
    total_verified_quantity: float = 0.0
    excluded_counts: dict[str, int] = Field(default_factory=dict)
    need_affected_counts_note: str
    by_need: list[ImpactAggregateByNeed] = Field(default_factory=list)
    by_organization: list[ImpactAggregateByOrg] = Field(default_factory=list)
    by_branch: list[ImpactAggregateByBranch] = Field(default_factory=list)
    by_contribution: list[ImpactAggregateByContribution] = Field(default_factory=list)
    by_category: list[ImpactAggregateByCategory] = Field(default_factory=list)
    by_period: list[ImpactAggregateByPeriod] = Field(default_factory=list)
    records: list[NeedImpactRecordResponse] = Field(default_factory=list)


class ImpactAISummaryRequest(BaseModel):
    """Request to generate a disabled-by-default AI summary strictly from verified impact data."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    need_id: UUID | None = None
    organization_id: UUID | None = None
    branch_id: UUID | None = None
    collaboration_id: UUID | None = None
    category: str | None = Field(default=None, max_length=64)
    date_from: date | None = None
    date_to: date | None = None
    max_highlights: int = Field(default=5, ge=1, le=10)

    @field_validator("category")
    @classmethod
    def _clean_category(cls, v: str | None) -> str | None:
        if v is None:
            return None
        stripped = v.strip()
        return stripped or None


class ImpactAISummaryResponse(BaseModel):
    """Non-authoritative AI or deterministic summary requiring human review."""

    ai_generated: bool
    fallback_used: bool
    ai_enabled: bool
    provider_id: str
    model_id: str | None = None
    state: str
    human_review_required: bool = True
    publishable_without_review: bool = False
    summary: str
    key_points: list[str] = Field(default_factory=list)
    source_impact_record_ids: list[UUID] = Field(default_factory=list)
    verified_deliveries_count: int = 0
    excluded_unverified_count: int = 0
    privacy_redactions_applied: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
