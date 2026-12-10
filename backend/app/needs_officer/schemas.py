"""Pydantic v2 request and response schemas for WP7 Needs Officer Workspace."""

from __future__ import annotations

import math
import re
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
    NeedWorkflowStatus,
    ReporterInvalidCategory,
)
from app.needs.schemas import (
    NeedAuditLogEntryResponse,
    NeedCollaborationResponse,
    NeedEvidenceAttachmentSummary,
    NeedReviewFlagItem,
    ResourceRequirementSchema,
)
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    AssistanceType,
    AttachmentKind,
    AuditEntityType,
    ClinicalReviewStatus,
    CollaborationRequestStatus,
    ContactChannel,
    ContactOutcome,
    ContactTargetRole,
    DuplicateReviewState,
    FieldSubmissionStatus,
    GroupOrigin,
    GroupSubmissionRelation,
    MatchingStatus,
    NeedApprovalDecision,
    NeedSourceLinkType,
    SimilarityConfidenceBand,
    SimilarityDecisionState,
    SubmissionVerificationState,
    WorkflowStage,
)


class BaseOfficerSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


_INDIAN_PIN_CODE_RE = re.compile(r"^[1-9][0-9]{5}$")
_GENERIC_POSTAL_CODE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 -]{1,14}[A-Za-z0-9]$")


def validate_optional_pin_code(
    pin_code: str | None,
    country_code: str | None = "IN",
) -> str | None:
    """Validate optional postal / Indian PIN code without fabricating missing values."""
    if pin_code is None:
        return None
    cleaned = pin_code.strip()
    if not cleaned:
        return None
    cc = (country_code or "IN").strip().upper()
    if cc == "IN":
        if not _INDIAN_PIN_CODE_RE.match(cleaned):
            raise ValueError(
                "Indian PIN code must be a 6-digit number not starting with 0 (e.g., 743370)."
            )
        return cleaned
    if not _GENERIC_POSTAL_CODE_RE.match(cleaned):
        raise ValueError("Postal code must be 3 to 16 alphanumeric characters.")
    return cleaned


# =============================================================================
# Context, Capabilities & Reference Catalog
# =============================================================================


class OfficerBranchOption(BaseModel):
    id: UUID
    name: str
    branch_code: str
    is_headquarters: bool
    city: str
    state_province: str
    contact_email: str | None = None
    contact_phone: str | None = None


class OfficerContextResponse(BaseModel):
    user_id: UUID
    user_full_name: str
    user_email: str | None = None
    user_phone: str | None = None
    primary_actor_role: str
    roles: list[str] = Field(default_factory=list)

    organization_id: UUID | None = None
    organization_name: str | None = None
    organization_contact_email: str | None = None
    organization_contact_phone: str | None = None
    organization_city: str | None = None
    organization_state: str | None = None

    is_org_wide_scope: bool
    accessible_branches: list[OfficerBranchOption] = Field(default_factory=list)

    can_access_workspace: bool
    can_review_submissions: bool
    can_manage_groups: bool
    can_manage_drafts: bool
    can_approve_ordinary_needs: bool
    can_additional_approve: bool
    can_access_approval_queue: bool
    can_manage_collaborations: bool
    can_manage_approval_policy: bool
    can_submit_field_report: bool


class SkillReferenceItem(BaseModel):
    code: str
    label: str
    description: str = ""


class CategorySkillsReferenceItem(BaseModel):
    category: NeedCategory
    label: str
    skills: list[SkillReferenceItem]


class SkillCatalogCategoryItem(BaseModel):
    code: str
    label: str
    description: str = ""
    need_category: NeedCategory | None = None
    is_primary: bool = False
    is_cross_cutting: bool = False
    skills: list[SkillReferenceItem]


class CategorySkillsCatalogResponse(BaseModel):
    categories: list[CategorySkillsReferenceItem]
    skill_catalog: list[SkillCatalogCategoryItem] = Field(default_factory=list)


# =============================================================================
# Audit Log
# =============================================================================


class AuditLogItemResponse(BaseModel):
    id: UUID
    entity_type: AuditEntityType
    entity_id: UUID
    action: str
    from_status: str | None = None
    to_status: str | None = None
    actor_user_id: UUID
    actor_name: str
    actor_role: str | None = None
    reason: str | None = None
    details: dict[str, Any] | None = None
    created_at: datetime


# =============================================================================
# Screen A — Officer Overview
# =============================================================================


class OverviewCountsResponse(BaseModel):
    new_submissions_awaiting_review: int = 0
    drafts_in_progress: int = 0
    needs_awaiting_approval: int = 0
    submissions_requiring_clarification: int = 0
    total_open_queue: int = 0
    food_nutrition_count: int = 0
    healthcare_medical_count: int = 0
    critical_high_count: int = 0
    duplicate_review_pending_count: int = 0
    clinical_review_requested_count: int = 0
    work_order_ready_count: int = 0
    approved_work_orders_count: int = 0
    need_requests_pending_count: int = 0
    need_requests_inquiry_count: int = 0


class OverviewPriorityItem(BaseModel):
    item_type: Literal[
        "need_request", "field_submission", "need_draft", "approval_pending"
    ]
    id: UUID
    title: str
    locality_or_branch: str | None = None
    urgency: NeedUrgency
    status: str
    occurred_at: datetime
    source_submissions_count: int | None = None
    target_route: str


class OfficerOverviewResponse(BaseModel):
    counts: OverviewCountsResponse
    priority_items: list[OverviewPriorityItem] = Field(default_factory=list)
    recent_activity: list[AuditLogItemResponse] = Field(default_factory=list)


# =============================================================================
# Screen B — Field Submissions & Private Attachments
# =============================================================================


class FieldSubmissionCreateRequest(BaseOfficerSchema):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    branch_id: UUID | None = None
    locality: str | None = Field(default=None, max_length=150)
    pin_code: str | None = Field(default=None, max_length=16)
    ward_or_gp: str | None = Field(default=None, max_length=120)
    landmark: str | None = Field(default=None, max_length=255)
    city: str = Field(..., min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str = Field(..., min_length=2, max_length=100)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    address_line: str | None = Field(default=None, max_length=500)
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)
    beneficiary_family_info: str | None = Field(default=None, max_length=2000)
    urgency: NeedUrgency = NeedUrgency.MEDIUM
    source_of_information: str | None = Field(default=None, max_length=255)
    additional_notes: str | None = Field(default=None, max_length=3000)
    additional_feedback: str | None = Field(default=None, max_length=3000)
    submitter_membership_ref: str | None = Field(default=None, max_length=100)
    is_follow_up: bool = False
    linked_need_id: UUID | None = None
    category: NeedCategory | None = None
    additional_categories: list[NeedCategory] = Field(default_factory=list)
    geo_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    geo_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    geo_accuracy_meters: float | None = Field(default=None, ge=0.0, le=100000.0)
    geo_captured_at: datetime | None = None
    observed_at: datetime | None = None
    beneficiary_contact_name: str | None = Field(default=None, max_length=255)
    beneficiary_contact_phone: str | None = Field(default=None, max_length=32)
    beneficiary_contact_email: str | None = Field(default=None, max_length=320)
    intake_provenance: dict[str, Any] | None = None

    @field_validator("title", "description", "city", "state_province")
    @classmethod
    def _strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("country_code")
    @classmethod
    def _upper_country(cls, value: str) -> str:
        return value.strip().upper()

    @model_validator(mode="after")
    def _validate_geo_coordinates(self) -> FieldSubmissionCreateRequest:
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
        return self


class AttachmentUploadRequest(BaseOfficerSchema):
    file_name: str = Field(..., min_length=1, max_length=255)
    mime_type: str | None = Field(default=None, max_length=120)
    file_content_base64: str = Field(..., min_length=4)
    attachment_kind: AttachmentKind = AttachmentKind.SUPPORTING_DOCUMENT
    caption: str | None = Field(default=None, max_length=255)
    geo_latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    geo_longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    geo_captured_at: datetime | None = None
    geo_location_label: str | None = Field(default=None, max_length=255)


class AttachmentMetadataResponse(BaseModel):
    id: UUID
    submission_id: UUID
    attachment_kind: AttachmentKind
    file_name: str
    mime_type: str
    file_size_bytes: int
    checksum_sha256: str
    caption: str | None = None
    geo_latitude: float | None = None
    geo_longitude: float | None = None
    geo_captured_at: datetime | None = None
    geo_location_label: str | None = None
    is_private: bool = True
    download_url: str
    preview_url: str
    created_at: datetime


class FoodVerificationDetails(BaseModel):
    nutrition_type: str | None = Field(default=None, max_length=120)
    beneficiaries_count: int | None = Field(default=None, ge=0, le=1000000)
    family_count: int | None = Field(default=None, ge=0, le=500000)
    household_composition: str | None = Field(default=None, max_length=500)
    urgency_window: str | None = Field(default=None, max_length=120)
    food_items_needed: list[ResourceRequirementSchema] = Field(default_factory=list)
    dietary_restrictions: str | None = Field(default=None, max_length=500)
    distribution_mode: str | None = Field(default=None, max_length=64)
    storage_availability: str | None = Field(default=None, max_length=255)
    distribution_notes: str | None = Field(default=None, max_length=2000)


class MedicalVerificationDetails(BaseModel):
    care_category: str | None = Field(default=None, max_length=64)
    patient_group_summary: str | None = Field(default=None, max_length=255)
    symptoms_or_condition_summary: str | None = Field(default=None, max_length=1000)
    prescriptions_verified: bool = False
    specialist_needed: str | None = Field(default=None, max_length=200)
    clinical_severity_band: str | None = Field(default=None, max_length=64)
    clinic_or_hospital_preference: str | None = Field(default=None, max_length=255)
    transport_needed: bool = False
    estimated_cost_band: str | None = Field(default=None, max_length=120)
    medical_items_needed: list[ResourceRequirementSchema] = Field(default_factory=list)


class VerificationChecklistState(BaseModel):
    admin_verified: bool = False
    admin_verified_by: str | None = None
    admin_verified_at: datetime | None = None
    evidence_verified: bool = False
    evidence_verified_by: str | None = None
    evidence_verified_at: datetime | None = None
    clinical_verified: bool = False
    clinical_verified_by: str | None = None
    clinical_verified_at: datetime | None = None
    contact_verified: bool = False


class AiFieldDecision(BaseModel):
    status: Literal["suggested", "accepted", "edited", "rejected"]
    human_value: Any = None
    decided_by_name: str | None = None
    decided_at: datetime | None = None


class DomainVerificationData(BaseModel):
    food_details: FoodVerificationDetails | None = None
    medical_details: MedicalVerificationDetails | None = None
    verification_gates: VerificationChecklistState = Field(
        default_factory=VerificationChecklistState
    )
    ai_field_decisions: dict[str, AiFieldDecision] = Field(default_factory=dict)


class ContactVerificationLogItem(BaseModel):
    id: UUID
    submission_id: UUID
    contact_target_role: ContactTargetRole
    contact_channel: ContactChannel
    contact_outcome: ContactOutcome
    contacted_person_label: str | None = None
    summary_notes: str
    actor_user_id: UUID
    actor_name: str
    actor_role: str | None = None
    created_at: datetime


class DuplicateCandidateItem(BaseModel):
    id: UUID
    title: str
    status: FieldSubmissionStatus
    category: NeedCategory
    urgency: NeedUrgency
    locality: str | None = None
    city: str
    affected_people_count: int | None = None
    affected_families_count: int | None = None
    submitter_name: str
    submitter_role: str
    submitted_at: datetime
    match_reasons: list[str] = Field(default_factory=list)


class WorkOrderCheckItem(BaseModel):
    code: str
    label: str
    passed: bool
    detail: str


class WorkOrderReadinessResponse(BaseModel):
    is_unlocked: bool
    blocking_reasons: list[str] = Field(default_factory=list)
    checks: list[WorkOrderCheckItem] = Field(default_factory=list)


class WorkOrderSummaryResponse(BaseModel):
    need_id: UUID
    title: str
    category: NeedCategory
    urgency: NeedUrgency
    workflow_status: NeedWorkflowStatus
    operational_status: NeedStatus
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    contributed_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    unmet_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    clinical_reference: str | None = None
    dispatch_readiness_notes: str | None = None
    allocation_plan: str | None = None
    work_order_approved_at: datetime | None = None
    work_order_approved_by_name: str | None = None
    collaborations_count: int = 0


class SimilarityMatchItem(BaseModel):
    id: UUID
    source_submission_id: UUID
    target_submission_id: UUID
    other_submission_id: UUID
    other_submission_title: str
    other_submission_locality: str | None = None
    other_submission_pin_code: str | None = None
    other_submission_landmark: str | None = None
    other_submission_category: NeedCategory = NeedCategory.OTHER
    other_submission_urgency: NeedUrgency = NeedUrgency.MEDIUM
    other_submission_status: FieldSubmissionStatus = FieldSubmissionStatus.SUBMITTED
    other_submitted_at: datetime | None = None
    target_group_id: UUID | None = None
    similarity_score: float
    confidence_band: SimilarityConfidenceBand
    layer_scores: dict[str, Any] = Field(default_factory=dict)
    explanations: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    decision_state: SimilarityDecisionState = SimilarityDecisionState.SUGGESTED
    decided_at: datetime | None = None
    decision_notes: str | None = None
    # Phase 3: AI Context Verification, Match Eligibility & Staleness Metadata
    match_eligibility_state: str = "candidate_ranked"
    is_ai_supported_match: bool = False
    presentation_label: str = "Unverified Candidate (Deterministic)"
    human_review_required: bool = True
    ai_verification_status: str | None = None
    ai_verification_stale: bool = False
    ai_verified_at: datetime | None = None
    ai_verification_explanation: str | None = None
    ai_supporting_factors: list[str] = Field(default_factory=list)
    ai_conflicting_signals: list[str] = Field(default_factory=list)
    ai_limitations: list[str] = Field(default_factory=list)
    ai_missing_context: list[str] = Field(default_factory=list)
    ai_evidence_strength: str | None = None
    ai_verification_provenance: dict[str, Any] | None = None


class SimilarityMatchDecisionRequest(BaseOfficerSchema):
    decision: SimilarityDecisionState
    notes: str | None = Field(default=None, max_length=1500)


class MatchingEngineStatusResponse(BaseModel):
    queued_jobs: int = 0
    running_jobs: int = 0
    failed_jobs: int = 0
    completed_jobs: int = 0
    pending_submissions: int = 0
    suggested_clusters_count: int = 0
    finalized_group_alerts_count: int = 0
    last_completed_at: datetime | None = None
    semantic_matching_enabled: bool = False
    ai_matching_verification_enabled: bool = False
    ai_cluster_verification_enabled: bool = False
    ai_provider: str = "local"


class MatchingReconcileResponse(BaseModel):
    enqueued: int = 0
    stale_reset: int = 0
    processed: int = 0
    succeeded: int = 0
    failed: int = 0


class SubmissionIntakeExtractRequest(BaseOfficerSchema):
    raw_text: str | None = Field(default=None, max_length=20000)
    file_name: str | None = Field(default=None, max_length=255)
    mime_type: str | None = Field(default=None, max_length=120)
    file_content_base64: str | None = None


class SubmissionIntakeExtractResponse(BaseModel):
    extracted_text: str = ""
    suggested_fields: dict[str, Any] = Field(default_factory=dict)
    field_confidence: dict[str, str] = Field(default_factory=dict)
    uncertain_fields: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    intake_provenance: dict[str, Any] = Field(default_factory=dict)


class NeedIntakeAiExtractRequest(BaseOfficerSchema):
    requirement_text: str = Field(..., min_length=10, max_length=6000)
    branch_id: UUID | None = None
    language_hint: str = Field(default="auto", max_length=16)


class NeedIntakeAiExtractResponse(BaseModel):
    success: bool = False
    ai_availability_state: str = "ai_disabled"
    external_ai_used: bool = False
    human_review_required: bool = True
    provider_id: str | None = None
    model_id: str | None = None
    gateway_request_id: str | None = None
    error_category: str | None = None
    error_message: str | None = None

    title: str | None = None
    category: NeedCategory | None = None
    subcategory: str | None = None
    description: str | None = None
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)

    address_line: str | None = None
    locality: str | None = None
    city: str | None = None
    district: str | None = None
    state_province: str | None = None
    pin_code: str | None = None
    country_code: str | None = None

    urgency: NeedUrgency | None = None
    requested_deadline_text: str | None = None
    target_date: date | None = None
    beneficiary_description: str | None = None
    supporting_information: str | None = None

    missing_information: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    suggested_fields: list[str] = Field(default_factory=list)
    redacted_fields: list[str] = Field(default_factory=list)
    ai_provenance: dict[str, Any] = Field(default_factory=dict)


class SubmissionCorrectionRequest(BaseOfficerSchema):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    locality: str | None = Field(default=None, max_length=150)
    pin_code: str | None = Field(default=None, max_length=16)
    ward_or_gp: str | None = Field(default=None, max_length=120)
    landmark: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, min_length=2, max_length=100)
    category: NeedCategory | None = None
    urgency: NeedUrgency | None = None
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)
    beneficiary_family_info: str | None = Field(default=None, max_length=2000)
    additional_feedback: str | None = Field(default=None, max_length=3000)
    address_line: str | None = Field(default=None, max_length=500)
    source_of_information: str | None = Field(default=None, max_length=255)
    additional_notes: str | None = Field(default=None, max_length=3000)
    correction_reason: str = Field(..., min_length=3, max_length=1000)


class LinkedAssessmentGroupSummary(BaseModel):
    id: UUID
    title: str
    group_origin: GroupOrigin = GroupOrigin.OFFICER_CREATED
    is_finalized: bool = False


class FieldSubmissionListItem(BaseModel):
    id: UUID
    title: str
    short_description: str
    submitter_user_id: UUID
    submitter_name: str
    submitter_role: str
    submitter_membership_ref: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    locality: str | None = None
    pin_code: str | None = None
    ward_or_gp: str | None = None
    landmark: str | None = None
    city: str
    district: str | None = None
    state_province: str
    affected_people_count: int | None = None
    affected_families_count: int | None = None
    beneficiary_family_info: str | None = None
    urgency: NeedUrgency
    status: FieldSubmissionStatus
    category: NeedCategory = NeedCategory.OTHER
    matching_status: MatchingStatus = MatchingStatus.PENDING
    matching_updated_at: datetime | None = None
    suggested_match_count: int = 0
    verification_state: SubmissionVerificationState = (
        SubmissionVerificationState.UNVERIFIED
    )
    duplicate_review_state: DuplicateReviewState = DuplicateReviewState.PENDING_REVIEW
    clinical_review_status: ClinicalReviewStatus = ClinicalReviewStatus.NOT_REQUIRED
    workflow_stage: WorkflowStage = WorkflowStage.INCOMING_TRIAGE
    triage_priority_score: int = 0
    triage_priority_label: str = "Standard"
    triage_reasons: list[str] = Field(default_factory=list)
    attachment_count: int = 0
    geo_attachment_count: int = 0
    contact_log_count: int = 0
    potential_duplicate_count: int = 0
    beneficiary_alias: str = ""
    is_follow_up: bool = False
    linked_need_id: UUID | None = None
    source_community_need_id: UUID | None = None
    duplicate_of_submission_id: UUID | None = None
    assessment_groups: list[LinkedAssessmentGroupSummary] = Field(default_factory=list)
    submitted_at: datetime
    updated_at: datetime


class FieldSubmissionListResponse(BaseModel):
    items: list[FieldSubmissionListItem]
    total: int
    skip: int
    limit: int


class FieldSubmissionDetailResponse(FieldSubmissionListItem):
    description: str
    address_line: str | None = None
    country_code: str
    organization_id: UUID
    organization_name: str
    source_of_information: str | None = None
    additional_notes: str | None = None
    additional_feedback: str | None = None
    review_notes: str | None = None
    clarification_request_notes: str | None = None
    clarification_response_notes: str | None = None
    clarification_responded_at: datetime | None = None
    duplicate_reason: str | None = None
    duplicate_of_title: str | None = None
    linked_need_title: str | None = None
    rejection_reason: str | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    ai_extraction_result: dict[str, Any] | None = None
    ai_understanding_state: str | None = None
    ai_understanding_stale: bool = False
    ai_understanding_stale_reason: str | None = None
    ai_understanding_provenance: dict[str, Any] | None = None
    beneficiary_contact_name: str | None = None
    beneficiary_contact_phone: str | None = None
    beneficiary_contact_email: str | None = None
    clinical_review_requested_at: datetime | None = None
    clinical_review_notes: str | None = None
    clinical_reviewer_name: str | None = None
    domain_verification_data: DomainVerificationData | None = None
    contact_verification_logs: list[ContactVerificationLogItem] = Field(
        default_factory=list
    )
    duplicate_candidates: list[DuplicateCandidateItem] = Field(default_factory=list)
    similarity_matches: list[SimilarityMatchItem] = Field(default_factory=list)
    intake_provenance: dict[str, Any] | None = None
    additional_categories: list[str] = Field(default_factory=list)
    geo_latitude: float | None = None
    geo_longitude: float | None = None
    geo_accuracy_meters: float | None = None
    geo_captured_at: datetime | None = None
    observed_at: datetime | None = None
    original_submission_snapshot: dict[str, Any] | None = None
    merged_duplicates: list[FieldSubmissionListItem] = Field(default_factory=list)
    linked_work_order: WorkOrderSummaryResponse | None = None
    work_order_readiness: WorkOrderReadinessResponse | None = None
    attachments: list[AttachmentMetadataResponse] = Field(default_factory=list)
    assessment_group_ids: list[UUID] = Field(default_factory=list)
    translation_stale: bool = False
    translation_stale_reason: str | None = None
    translation_provenance: dict[str, Any] | None = None
    audit_history: list[AuditLogItemResponse] = Field(default_factory=list)


class SubmissionStartReviewRequest(BaseOfficerSchema):
    review_notes: str | None = Field(default=None, max_length=2000)


class SubmissionUnderstandRequest(BaseOfficerSchema):
    attachment_id: UUID | None = None
    document_kind: Literal["field_report", "ngo_document"] = "field_report"
    language_hint: str = Field(default="en", max_length=16)


class SubmissionClarificationRequest(BaseOfficerSchema):
    reason: str = Field(..., min_length=5, max_length=2000)


class SubmissionClarificationResponseInput(BaseOfficerSchema):
    response_notes: str = Field(..., min_length=5, max_length=3000)
    additional_notes: str | None = Field(default=None, max_length=3000)
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)


class SubmissionDuplicateRequest(BaseOfficerSchema):
    original_submission_id: UUID
    reason: str = Field(..., min_length=5, max_length=1500)


class SubmissionRejectRequest(BaseOfficerSchema):
    reason: str = Field(..., min_length=5, max_length=1500)


class SubmissionLinkNeedRequest(BaseOfficerSchema):
    need_id: UUID
    is_follow_up: bool = True
    notes: str | None = Field(default=None, max_length=1500)


class SubmissionReviewNotesUpdate(BaseOfficerSchema):
    review_notes: str = Field(..., max_length=3000)


class SubmissionVerificationUpdateRequest(BaseOfficerSchema):
    category: NeedCategory | None = None
    urgency: NeedUrgency | None = None
    verification_state: SubmissionVerificationState | None = None
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)
    beneficiary_contact_name: str | None = Field(default=None, max_length=255)
    beneficiary_contact_phone: str | None = Field(default=None, max_length=32)
    beneficiary_contact_email: str | None = Field(default=None, max_length=320)
    admin_verified: bool | None = None
    evidence_verified: bool | None = None
    contact_verified: bool | None = None
    food_details: FoodVerificationDetails | None = None
    medical_details: MedicalVerificationDetails | None = None
    ai_field_decisions: dict[str, AiFieldDecision] | None = None
    verification_notes: str | None = Field(default=None, max_length=2000)


class SubmissionContactLogCreateRequest(BaseOfficerSchema):
    contact_target_role: ContactTargetRole
    contact_channel: ContactChannel
    contact_outcome: ContactOutcome
    contacted_person_label: str | None = Field(default=None, max_length=255)
    summary_notes: str = Field(..., min_length=3, max_length=2000)


class SubmissionClinicalReviewRequest(BaseOfficerSchema):
    action: Literal["request", "start_review", "complete"]
    notes: str | None = Field(default=None, max_length=2000)
    reviewer_name: str | None = Field(default=None, max_length=255)
    clinical_verified: bool | None = None


class SubmissionDuplicateReviewRequest(BaseOfficerSchema):
    action: Literal["confirm_unique", "merge_into_primary", "keep_separate"]
    secondary_submission_ids: list[UUID] = Field(default_factory=list)
    primary_submission_id: UUID | None = None
    reason: str = Field(..., min_length=5, max_length=1500)
    reconcile_affected_people: int | None = Field(default=None, ge=0, le=1000000)
    reconcile_affected_families: int | None = Field(default=None, ge=0, le=500000)


class SubmissionWorkOrderApproveRequest(BaseOfficerSchema):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=10, max_length=5000)
    urgency: NeedUrgency | None = None
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    contributed_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    required_skills: list[SkillRequirementSchema] = Field(default_factory=list)
    manpower_required: bool = False
    min_manpower_required: int | None = Field(default=None, ge=1, le=100000)
    clinical_reference: str | None = Field(default=None, max_length=255)
    allocation_plan: str | None = Field(default=None, max_length=2000)
    dispatch_readiness_notes: str | None = Field(default=None, max_length=2000)
    approval_reason: str | None = Field(default=None, max_length=1500)


# =============================================================================
# Screen C — Assessment Groups
# =============================================================================


class AssessmentGroupCreateRequest(BaseOfficerSchema):
    title: str = Field(..., min_length=3, max_length=200)
    locality: str | None = Field(default=None, max_length=200)
    branch_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)
    submission_ids: list[UUID] = Field(default_factory=list)


class AssessmentGroupUpdateRequest(BaseOfficerSchema):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    locality: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    status: AssessmentGroupStatus | None = None


class AssessmentGroupAddSubmissionRequest(BaseOfficerSchema):
    submission_id: UUID
    relation_type: GroupSubmissionRelation = GroupSubmissionRelation.SUPPORTING
    notes: str | None = Field(default=None, max_length=1000)


class AssessmentGroupUpdateSubmissionRequest(BaseOfficerSchema):
    relation_type: GroupSubmissionRelation
    notes: str | None = Field(default=None, max_length=1000)


class AssessmentGroupFinalizeRequest(BaseOfficerSchema):
    notes: str | None = Field(default=None, max_length=2000)


class AssessmentGroupSplitRequest(BaseOfficerSchema):
    submission_ids: list[UUID] = Field(..., min_length=1)
    new_group_title: str = Field(..., min_length=3, max_length=200)
    new_group_locality: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)


class AssessmentGroupMergeRequest(BaseOfficerSchema):
    target_group_id: UUID
    source_group_ids: list[UUID] = Field(..., min_length=1)
    notes: str | None = Field(default=None, max_length=2000)


class AssessmentGroupMoveSubmissionRequest(BaseOfficerSchema):
    submission_id: UUID
    target_group_id: UUID
    relation_type: GroupSubmissionRelation = GroupSubmissionRelation.SUPPORTING
    notes: str | None = Field(default=None, max_length=1000)


class AssessmentGroupReviewRequest(BaseOfficerSchema):
    decision: Literal["confirmed", "rejected"]
    notes: str | None = Field(default=None, max_length=2000)


class AssessmentGroupDeleteResponse(BaseModel):
    deleted_group_id: UUID
    title: str
    detached_submission_ids: list[UUID] = Field(default_factory=list)
    detached_need_ids: list[UUID] = Field(default_factory=list)
    message: str


SubmissionQueueScope = Literal["active", "progressed", "all"]


class GroupConflictValueItem(BaseModel):
    submission_id: UUID
    submission_title: str
    value: str


class GroupConflictItem(BaseModel):
    field_name: str
    label: str
    values: list[GroupConflictValueItem]


class AssessmentGroupMemberSubmission(BaseModel):
    link_id: UUID
    relation_type: GroupSubmissionRelation
    notes: str | None = None
    added_at: datetime
    submission: FieldSubmissionListItem


class AssessmentGroupListItem(BaseModel):
    id: UUID
    title: str
    locality: str | None = None
    primary_pin_code: str | None = None
    primary_landmark: str | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    status: AssessmentGroupStatus
    group_origin: GroupOrigin = GroupOrigin.OFFICER_CREATED
    is_finalized: bool = False
    finalized_at: datetime | None = None
    cluster_version: int = 1
    submission_count: int = 0
    distinct_volunteer_count: int = 0
    primary_category: NeedCategory = NeedCategory.OTHER
    categories: list[NeedCategory] = Field(default_factory=list)
    highest_urgency: NeedUrgency = NeedUrgency.MEDIUM
    priority_score: int = 0
    confirmed_duplicate_count: int = 0
    pending_duplicate_count: int = 0
    new_submissions_count: int = 0
    earliest_submission_at: datetime | None = None
    latest_submission_at: datetime | None = None
    has_conflicts: bool = False
    similarity_summary: dict[str, Any] | None = None
    finalized_alerts_count: int = 0
    linked_need_id: UUID | None = None
    linked_need_title: str | None = None
    linked_need_workflow_status: NeedWorkflowStatus | None = None
    # Phase 4 AI group context verification & centralized cluster eligibility fields
    cluster_eligibility_state: str = "candidate_cluster"
    is_ai_supported_cluster: bool = False
    cluster_presentation_label: str = (
        "Deterministic Candidate Cluster — Not AI Verified"
    )
    human_review_required: bool = True
    ai_verification_status: str | None = None
    ai_verification_stale: bool = False
    ai_verified_at: datetime | None = None
    ai_verification_explanation: str | None = None
    ai_supporting_factors: list[str] = Field(default_factory=list)
    ai_conflicting_signals: list[str] = Field(default_factory=list)
    ai_limitations: list[str] = Field(default_factory=list)
    ai_missing_context: list[str] = Field(default_factory=list)
    ai_group_cohesion_assessment: str | None = None
    ai_recommended_action: str | None = None
    ai_evidence_strength: str | None = None
    ai_verification_provenance: dict[str, Any] | None = None
    human_review_decision: str | None = None
    human_reviewed_at: datetime | None = None
    human_review_notes: str | None = None
    created_by_name: str
    created_at: datetime
    updated_at: datetime


class AssessmentGroupListResponse(BaseModel):
    items: list[AssessmentGroupListItem]
    total: int
    skip: int
    limit: int


class AssessmentGroupDetailResponse(AssessmentGroupListItem):
    notes: str | None = None
    submissions: list[AssessmentGroupMemberSubmission] = Field(default_factory=list)
    conflicts: list[GroupConflictItem] = Field(default_factory=list)
    finalized_group_alerts: list[SimilarityMatchItem] = Field(default_factory=list)
    audit_history: list[AuditLogItemResponse] = Field(default_factory=list)


# =============================================================================
# Screen D — Need Drafts & Formal Need Editor
# =============================================================================


class SkillRequirementSchema(BaseModel):
    skill_code: str = Field(..., min_length=1, max_length=80)
    skill_label: str | None = Field(default=None, max_length=150)
    category_code: str | None = Field(default=None, max_length=80)
    category_label: str | None = Field(default=None, max_length=150)
    min_people: int = Field(..., ge=0, le=100000)


class NeedDraftCreateRequest(BaseOfficerSchema):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(default="", max_length=5000)
    branch_id: UUID | None = None
    assessment_group_id: UUID | None = None
    source_submission_ids: list[UUID] = Field(default_factory=list)

    # 3. Address / Location
    address_line: str | None = Field(default=None, max_length=500)
    locality: str | None = Field(default=None, max_length=150)
    city: str = Field(default="", max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str = Field(default="", max_length=100)
    pin_code: str | None = Field(default=None, max_length=16)
    country_code: str = Field(default="IN", min_length=2, max_length=2)

    # 4 & 5. Urgency & Category
    urgency: NeedUrgency = NeedUrgency.MEDIUM
    category: NeedCategory = NeedCategory.OTHER

    # 6. Skills required (category-dependent)
    required_skills: list[SkillRequirementSchema] = Field(default_factory=list)

    # 7. Manpower toggle
    manpower_required: bool = False
    min_manpower_required: int | None = Field(default=None, ge=0, le=100000)

    # Optional resources & timeframe
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    target_date: date | None = None
    timeframe_label: str | None = Field(default=None, max_length=100)

    # 8. Contact details
    contact_name: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: str | None = Field(default=None, max_length=320)

    # Policy flag for sensitive / high-impact escalation
    is_sensitive_or_high_impact: bool = False
    ai_provenance: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _sanitize_manpower(self) -> NeedDraftCreateRequest:
        if not self.manpower_required:
            self.min_manpower_required = None
        self.pin_code = validate_optional_pin_code(self.pin_code, self.country_code)
        return self


class NeedDraftUpdateRequest(BaseOfficerSchema):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    branch_id: UUID | None = None
    assessment_group_id: UUID | None = None
    source_submission_ids: list[UUID] | None = None

    address_line: str | None = Field(default=None, max_length=500)
    locality: str | None = Field(default=None, max_length=150)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    pin_code: str | None = Field(default=None, max_length=16)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)

    urgency: NeedUrgency | None = None
    category: NeedCategory | None = None
    required_skills: list[SkillRequirementSchema] | None = None

    manpower_required: bool | None = None
    min_manpower_required: int | None = Field(default=None, ge=0, le=100000)

    required_resources: list[ResourceRequirementSchema] | None = None
    target_date: date | None = None
    timeframe_label: str | None = Field(default=None, max_length=100)

    contact_name: str | None = Field(default=None, max_length=255)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: str | None = Field(default=None, max_length=320)
    is_sensitive_or_high_impact: bool | None = None
    ai_provenance: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _validate_pin_code(self) -> NeedDraftUpdateRequest:
        if self.pin_code is not None:
            self.pin_code = validate_optional_pin_code(
                self.pin_code, self.country_code or "IN"
            )
        return self


class NeedDraftAiAssistRequest(BaseOfficerSchema):
    assessment_group_id: UUID | None = None
    source_submission_ids: list[UUID] = Field(default_factory=list)
    draft_id: UUID | None = None


class AiSourceReportReference(BaseModel):
    submission_id: UUID
    title: str
    status: FieldSubmissionStatus
    verification_state: SubmissionVerificationState
    duplicate_review_state: DuplicateReviewState
    urgency: NeedUrgency
    category: NeedCategory
    submitted_at: datetime


class NeedDraftAiAssistResponse(BaseModel):
    suggested_title: str
    problem_summary: str
    category: NeedCategory
    urgency: NeedUrgency
    locality: str | None = None
    city: str = ""
    district: str | None = None
    state_province: str = ""
    pin_code: str | None = None
    country_code: str = "IN"
    recommended_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    evidence_summary: str
    source_report_references: list[AiSourceReportReference] = Field(
        default_factory=list
    )
    uncertain_fields: list[str] = Field(default_factory=list)
    verification_warnings: list[str] = Field(default_factory=list)
    ai_provenance: dict[str, Any] = Field(default_factory=dict)
    # Phase 5 structured readiness, grounding, and degradation metadata
    readiness_state: str = "ai_unavailable"
    readiness_label: str = "AI Assistance Unavailable — Deterministic Baseline Only"
    ai_availability_state: str = "ai_disabled"
    external_ai_used: bool = False
    human_review_required: bool = True
    missing_information: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    conflicting_evidence: list[str] = Field(default_factory=list)
    relevant_time_window: str | None = None
    evidence_strength: str | None = None
    source_context_fingerprint: str | None = None
    deterministic_baseline: dict[str, Any] = Field(default_factory=dict)


class SourceSubmissionSummary(BaseModel):
    id: UUID
    title: str
    submitter_name: str
    submitter_role: str
    locality: str | None = None
    city: str
    urgency: NeedUrgency
    status: FieldSubmissionStatus
    link_type: NeedSourceLinkType
    affected_people_count: int | None = None
    affected_families_count: int | None = None
    attachment_count: int = 0
    submitted_at: datetime


class NeedApprovalRecordResponse(BaseModel):
    id: UUID
    step_number: int
    approver_user_id: UUID
    approver_name: str
    approver_role: str
    decision: NeedApprovalDecision
    policy_applied: str
    reason: str | None = None
    decided_at: datetime


class NeedDraftListItem(BaseModel):
    id: UUID
    title: str
    category: NeedCategory
    urgency: NeedUrgency
    workflow_status: NeedWorkflowStatus
    branch_id: UUID | None = None
    branch_name: str | None = None
    locality: str | None = None
    city: str
    state_province: str
    assessment_group_id: UUID | None = None
    assessment_group_title: str | None = None
    source_submissions_count: int = 0
    created_by_name: str
    missing_required_fields: list[str] = Field(default_factory=list)
    rejection_or_return_reason: str | None = None
    updated_at: datetime
    created_at: datetime


class NeedDraftListResponse(BaseModel):
    items: list[NeedDraftListItem]
    total: int
    skip: int
    limit: int


class NeedDraftDetailResponse(NeedDraftListItem):
    description: str
    address_line: str | None = None
    district: str | None = None
    pin_code: str | None = None
    country_code: str
    required_skills: list[SkillRequirementSchema] = Field(default_factory=list)
    manpower_required: bool = False
    min_manpower_required: int | None = None
    required_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    target_date: date | None = None
    timeframe_label: str | None = None
    contact_name: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    is_sensitive_or_high_impact: bool = False
    required_approvals_count: int = 1
    policy_label: str
    fields_requiring_confirmation: list[str] = Field(default_factory=list)
    ai_provenance: dict[str, Any] | None = None
    draft_readiness_state: str | None = None
    ai_context_stale: bool = False
    ai_context_stale_reason: str | None = None
    inventory_assistance_stale: bool = False
    inventory_assistance_stale_reason: str | None = None
    inventory_assistance_provenance: dict[str, Any] | None = None
    translation_stale: bool = False
    translation_stale_reason: str | None = None
    translation_provenance: dict[str, Any] | None = None
    submitted_for_approval_at: datetime | None = None
    approved_at: datetime | None = None
    approved_by_name: str | None = None
    source_submissions: list[SourceSubmissionSummary] = Field(default_factory=list)
    approval_history: list[NeedApprovalRecordResponse] = Field(default_factory=list)
    audit_history: list[AuditLogItemResponse] = Field(default_factory=list)


# =============================================================================
# Screen E — Approval Queue & NGO Approval Policy
# =============================================================================


class ApprovalQueueItem(NeedDraftListItem):
    required_approvals_count: int = 1
    completed_approvals_count: int = 0
    policy_label: str
    is_sensitive_or_high_impact: bool = False
    submitted_for_approval_at: datetime | None = None
    can_caller_approve_now: bool = False
    cannot_approve_reason: str | None = None


class ApprovalQueueListResponse(BaseModel):
    items: list[ApprovalQueueItem]
    total: int
    skip: int
    limit: int


class ApprovalDetailResponse(NeedDraftDetailResponse):
    completed_approvals_count: int = 0
    can_caller_approve_now: bool = False
    cannot_approve_reason: str | None = None


class NeedApprovalDecisionRequest(BaseOfficerSchema):
    decision: NeedApprovalDecision
    reason: str | None = Field(default=None, max_length=2000)


class NeedApprovalSensitivityUpdateRequest(BaseOfficerSchema):
    is_sensitive_or_high_impact: bool
    reason: str | None = Field(default=None, max_length=500)


class NgoNeedApprovalPolicyResponse(BaseModel):
    organization_id: UUID
    ordinary_required_approvers: int
    sensitive_required_approvers: int
    require_additional_approval_for_critical: bool
    high_manpower_threshold: int | None = None
    allow_ngo_admin_additional_approval: bool
    allow_self_approval_ordinary: bool
    updated_at: datetime | None = None


class NgoNeedApprovalPolicyUpdateRequest(BaseOfficerSchema):
    ordinary_required_approvers: int = Field(default=1, ge=1, le=2)
    sensitive_required_approvers: int = Field(default=2, ge=1, le=2)
    require_additional_approval_for_critical: bool = True
    high_manpower_threshold: int | None = Field(default=25, ge=1, le=100000)
    allow_ngo_admin_additional_approval: bool = True
    allow_self_approval_ordinary: bool = True


# =============================================================================
# Screen F — Approved Needs
# =============================================================================


class ApprovedNeedLinkedCollaborationSummary(BaseModel):
    id: UUID
    title: str
    status: CollaborationRequestStatus
    pool_need_id: UUID | None = None


class ApprovedNeedListItem(BaseModel):
    id: UUID
    title: str
    category: NeedCategory
    urgency: NeedUrgency
    branch_id: UUID | None = None
    branch_name: str | None = None
    locality: str | None = None
    city: str
    state_province: str
    approved_at: datetime | None = None
    approved_by_name: str | None = None
    operational_need_status: NeedStatus
    my_active_contribution_status: CollaborationStatus | None = None
    my_active_progress_percent: int | None = None
    linked_collaboration_request: ApprovedNeedLinkedCollaborationSummary | None = None
    follow_up_submissions_count: int = 0
    need_detail_route: str


class ApprovedNeedsListResponse(BaseModel):
    items: list[ApprovedNeedListItem]
    total: int
    skip: int
    limit: int


class ApprovedNeedFollowUpUpdateRequest(BaseOfficerSchema):
    follow_up_submission_id: UUID
    update_summary: str = Field(..., min_length=5, max_length=2000)
    updated_urgency: NeedUrgency | None = None
    updated_min_manpower: int | None = Field(default=None, ge=1, le=100000)


# =============================================================================
# Screen G — Collaboration Requests
# =============================================================================


class CollaborationRequestCreateInput(BaseOfficerSchema):
    source_need_id: UUID
    title: str = Field(..., min_length=3, max_length=200)
    assistance_sought: str = Field(..., min_length=10, max_length=3000)
    assistance_type: AssistanceType = AssistanceType.MIXED
    requested_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    requested_skills: list[SkillRequirementSchema] = Field(default_factory=list)
    manpower_needed: int | None = Field(default=None, ge=0, le=100000)
    urgency: NeedUrgency = NeedUrgency.MEDIUM
    publish_immediately: bool = False


class CollaborationRequestListItem(BaseModel):
    id: UUID
    source_need_id: UUID
    source_need_title: str
    pool_need_id: UUID | None = None
    branch_id: UUID | None = None
    branch_name: str | None = None
    title: str
    assistance_sought: str
    assistance_type: AssistanceType
    requested_resources: list[ResourceRequirementSchema] = Field(default_factory=list)
    requested_skills: list[SkillRequirementSchema] = Field(default_factory=list)
    manpower_needed: int | None = None
    urgency: NeedUrgency
    status: CollaborationRequestStatus
    published_at: datetime | None = None
    response_count: int = 0
    pending_response_count: int = 0
    accepted_ngo_names: list[str] = Field(default_factory=list)
    completed_at: datetime | None = None
    issue_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class CollaborationRequestListResponse(BaseModel):
    items: list[CollaborationRequestListItem]
    total: int
    skip: int
    limit: int


class CollaborationRequestDetailResponse(CollaborationRequestListItem):
    source_need_category: NeedCategory
    source_need_city: str
    source_need_state: str
    responses: list[NeedCollaborationResponse] = Field(default_factory=list)
    audit_history: list[AuditLogItemResponse] = Field(default_factory=list)


class CollaborationRequestIssueInput(BaseOfficerSchema):
    reason: str = Field(..., min_length=5, max_length=2000)


class CollaborationRequestCompleteInput(BaseOfficerSchema):
    completion_notes: str | None = Field(default=None, max_length=1500)


# =============================================================================
# Need Requests — Independent Reporter Submissions Intake Queue
# =============================================================================

NeedRequestStatusFilter = Literal[
    "all",
    "pending_review",
    "inquiry_requested",
    "accepted",
    "invalid",
]


class OfficerNeedRequestListItem(BaseModel):
    id: UUID
    title: str
    short_description: str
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
    source_type: NeedSourceType
    source_label: str
    reporter_reference: str
    distribution_mode: NeedDistributionMode
    target_organization_id: UUID | None = None
    target_organization_name: str | None = None
    verification_status: NeedVerificationStatus
    occupancy_status: NeedOccupancyStatus
    occupancy_label: str
    claimed_by_my_organization: bool = False
    is_occupied_by_other_ngo: bool = False
    claimed_by_organization_name: str | None = None
    claimed_at: datetime | None = None
    accepted_field_submission_id: UUID | None = None
    inquiry_message: str | None = None
    inquiry_requested_at: datetime | None = None
    inquiry_requested_by_organization_name: str | None = None
    inquiry_response: str | None = None
    inquiry_responded_at: datetime | None = None
    invalid_category: str | None = None
    rejection_reason: str | None = None
    evidence_count: int = 0
    has_gps: bool = False
    geo_latitude: float | None = None
    geo_longitude: float | None = None
    geo_accuracy_meters: float | None = None
    geo_captured_at: datetime | None = None
    observed_at: datetime | None = None
    ai_assisted: bool = False
    review_flags: list[NeedReviewFlagItem] = Field(default_factory=list)
    can_accept: bool = False
    can_inquire: bool = False
    can_mark_invalid: bool = False
    created_at: datetime
    updated_at: datetime


class OfficerNeedRequestDetailResponse(OfficerNeedRequestListItem):
    evidence_attachments: list[NeedEvidenceAttachmentSummary] = Field(
        default_factory=list
    )
    ai_provenance: dict[str, Any] | None = None
    audit_history: list[NeedAuditLogEntryResponse] = Field(default_factory=list)


class OfficerNeedRequestListResponse(BaseModel):
    items: list[OfficerNeedRequestListItem]
    total: int
    skip: int
    limit: int
    pending_review_count: int = 0
    inquiry_requested_count: int = 0
    accepted_count: int = 0
    invalid_count: int = 0


class NeedRequestAcceptInput(BaseOfficerSchema):
    branch_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=2000)


class NeedRequestInquiryInput(BaseOfficerSchema):
    message: str = Field(..., min_length=5, max_length=2000)


class NeedRequestInvalidInput(BaseOfficerSchema):
    invalid_category: ReporterInvalidCategory
    reason: str = Field(..., min_length=5, max_length=2000)


class NeedRequestAcceptResponse(BaseModel):
    request: OfficerNeedRequestDetailResponse
    field_submission_id: UUID
    field_submission: FieldSubmissionDetailResponse


# =============================================================================
# Phase 7 — Verified Inventory Catalog & AI Inventory Assistance
# =============================================================================


class InventoryCatalogItemResponse(BaseModel):
    code: str
    label: str
    category: NeedCategory
    default_unit: str
    allowed_units: list[str] = Field(default_factory=list)
    description: str = ""
    requires_cold_chain: bool = False
    requires_clinical_oversight: bool = False
    incompatible_with: list[str] = Field(default_factory=list)
    compatibility_notes: str = ""


class InventoryCatalogKitComponentResponse(BaseModel):
    item_code: str
    label: str
    quantity_per_kit: float
    unit: str


class InventoryCatalogKitResponse(BaseModel):
    code: str
    label: str
    category: NeedCategory
    default_unit: str
    description: str = ""
    components: list[InventoryCatalogKitComponentResponse] = Field(default_factory=list)
    compatibility_notes: str = ""


class InventoryCatalogResponse(BaseModel):
    catalog_version: str
    catalog_fingerprint: str
    items: list[InventoryCatalogItemResponse] = Field(default_factory=list)
    kits: list[InventoryCatalogKitResponse] = Field(default_factory=list)


class InventoryRecommendRequest(BaseOfficerSchema):
    need_id: UUID | None = None
    submission_id: UUID | None = None
    branch_id: UUID | None = None
    category: NeedCategory | None = None
    urgency: NeedUrgency | None = None
    operational_summary: str | None = Field(default=None, max_length=8000)
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)


class InventoryRecommendedEntryResponse(BaseModel):
    catalog_code: str
    kind: str
    label: str
    recommended_quantity: float | None = None
    unit: str
    reason: str
    confidence_level: str = "medium"
    kit_components: list[dict[str, Any]] = Field(default_factory=list)
    requires_cold_chain: bool = False
    requires_clinical_oversight: bool = False
    requires_human_confirmation: bool = True
    catalog_verified: bool = True
    stock_verified: bool = False


class InventoryIncompatibleEntryResponse(BaseModel):
    catalog_code: str
    label: str = ""
    reason: str


class InventoryCommitmentSnapshotItemResponse(BaseModel):
    name: str
    required_quantity: float
    committed_quantity: float = 0.0
    unmet_quantity: float = 0.0
    unit: str = "units"
    snapshot_note: str = "need_commitment_snapshot_not_live_stock"


class InventoryAssistanceResponse(BaseModel):
    assistance_state: str
    state_label: str
    ai_availability_state: str
    external_ai_used: bool
    catalog_verified: bool = True
    stock_verified: bool = False
    stock_verification_note: str
    human_review_required: bool = True
    catalog_version: str
    catalog_fingerprint: str
    source_context_fingerprint: str = ""
    recommendations: list[InventoryRecommendedEntryResponse] = Field(
        default_factory=list
    )
    incompatible_items: list[InventoryIncompatibleEntryResponse] = Field(
        default_factory=list
    )
    commitment_snapshot: list[InventoryCommitmentSnapshotItemResponse] = Field(
        default_factory=list
    )
    missing_context: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    rationale: str = ""
    stale: bool = False
    stale_reason: str | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)


class TranslationLanguageInfoResponse(BaseModel):
    code: str
    label: str
    native_label: str


class TranslationCapabilitiesResponse(BaseModel):
    schema_version: str
    translation_task_id: str
    translation_feature_enabled: bool
    supported_languages: list[TranslationLanguageInfoResponse] = Field(
        default_factory=list
    )
    max_source_chars: int
    audio_task_id: str
    audio_speech_enabled: bool = False
    audio_speech_status: str
    audio_speech_blocker: str


class MultilingualTranslateRequest(BaseOfficerSchema):
    need_id: UUID | None = None
    submission_id: UUID | None = None
    branch_id: UUID | None = None
    source_text: str | None = Field(default=None, max_length=10000)
    source_language: str = Field(default="auto", max_length=16)
    target_language: str = Field(..., min_length=2, max_length=16)
    content_kind: Literal[
        "operational_description",
        "field_report_excerpt",
        "need_draft_description",
        "additional_notes",
    ] = "operational_description"


class MultilingualTranslateResponse(BaseModel):
    translation_state: str
    state_label: str
    ai_availability_state: str
    external_ai_used: bool
    human_review_required: bool = True
    auto_applied: bool = False
    original_text: str = ""
    minimized_source_text: str = ""
    translated_text: str | None = None
    requested_source_language: str = "auto"
    detected_source_language: str = "unknown"
    target_language: str = "en"
    confidence_level: str = "low"
    preserved_tokens: list[str] = Field(default_factory=list)
    redacted_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    source_context_fingerprint: str = ""
    stale: bool = False
    stale_reason: str | None = None
    provenance: dict[str, Any] = Field(default_factory=dict)
