"""Pydantic v2 request and response schemas for WP7 Needs Officer Workspace."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.needs.enums import (
    CollaborationStatus,
    NeedCategory,
    NeedStatus,
    NeedUrgency,
    NeedWorkflowStatus,
)
from app.needs.schemas import NeedCollaborationResponse, ResourceRequirementSchema
from app.needs_officer.enums import (
    AssessmentGroupStatus,
    AssistanceType,
    AttachmentKind,
    AuditEntityType,
    CollaborationRequestStatus,
    FieldSubmissionStatus,
    GroupSubmissionRelation,
    NeedApprovalDecision,
    NeedSourceLinkType,
)


class BaseOfficerSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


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


class CategorySkillsReferenceItem(BaseModel):
    category: NeedCategory
    label: str
    skills: list[SkillReferenceItem]


class CategorySkillsCatalogResponse(BaseModel):
    categories: list[CategorySkillsReferenceItem]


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


class OverviewPriorityItem(BaseModel):
    item_type: Literal["field_submission", "need_draft", "approval_pending"]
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
    city: str = Field(..., min_length=2, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str = Field(..., min_length=2, max_length=100)
    country_code: str = Field(default="IN", min_length=2, max_length=2)
    address_line: str | None = Field(default=None, max_length=500)
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)
    urgency: NeedUrgency = NeedUrgency.MEDIUM
    source_of_information: str | None = Field(default=None, max_length=255)
    additional_notes: str | None = Field(default=None, max_length=3000)
    submitter_membership_ref: str | None = Field(default=None, max_length=100)
    is_follow_up: bool = False
    linked_need_id: UUID | None = None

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
    city: str
    district: str | None = None
    state_province: str
    affected_people_count: int | None = None
    affected_families_count: int | None = None
    urgency: NeedUrgency
    status: FieldSubmissionStatus
    attachment_count: int = 0
    is_follow_up: bool = False
    linked_need_id: UUID | None = None
    duplicate_of_submission_id: UUID | None = None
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
    attachments: list[AttachmentMetadataResponse] = Field(default_factory=list)
    assessment_group_ids: list[UUID] = Field(default_factory=list)
    audit_history: list[AuditLogItemResponse] = Field(default_factory=list)


class SubmissionStartReviewRequest(BaseOfficerSchema):
    review_notes: str | None = Field(default=None, max_length=2000)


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
    branch_id: UUID | None = None
    branch_name: str | None = None
    status: AssessmentGroupStatus
    submission_count: int = 0
    earliest_submission_at: datetime | None = None
    latest_submission_at: datetime | None = None
    has_conflicts: bool = False
    linked_need_id: UUID | None = None
    linked_need_title: str | None = None
    linked_need_workflow_status: NeedWorkflowStatus | None = None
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
    audit_history: list[AuditLogItemResponse] = Field(default_factory=list)


# =============================================================================
# Screen D — Need Drafts & Formal Need Editor
# =============================================================================


class SkillRequirementSchema(BaseModel):
    skill_code: str = Field(..., min_length=1, max_length=80)
    skill_label: str | None = Field(default=None, max_length=150)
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

    @model_validator(mode="after")
    def _sanitize_manpower(self) -> NeedDraftCreateRequest:
        if not self.manpower_required:
            self.min_manpower_required = None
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
