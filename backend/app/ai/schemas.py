"""Pydantic contracts for the UniteCare Unified AI Gateway, Task Registry, and Multimodal Framework."""

from __future__ import annotations

import re
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ContextVerificationStatus,
    CooldownState,
    DataClassification,
    DocumentUnderstandingState,
    EvidenceStrength,
    InventoryAssistanceState,
    Modality,
    ModelAvailabilityStatus,
    ModelType,
    NeedDraftReadinessState,
    PricingStatus,
)

_PROHIBITED_AUTHORITY_CLAIMS_RE = re.compile(
    r"\b(?:officially\s+verified|already\s+approved|need\s+is\s+approved|"
    r"automatically\s+submitted|auto[-\s]?approved|guaranteed\s+(?:aid|assistance|delivery|funding)|"
    r"(?:aid|assistance|delivery)\s+(?:is\s+)?guaranteed|"
    r"aid\s+confirmed|need\s+(?:is\s+)?fulfilled|verified\s+delivery)\b",
    re.IGNORECASE,
)

_PROHIBITED_STOCK_CLAIMS_RE = re.compile(
    r"\b(?:in\s+stock|stock\s+verified|verified\s+stock|guaranteed\s+available|"
    r"guaranteed\s+availability|available\s+in\s+warehouse|warehouse\s+balance|"
    r"stock\s+confirmed|reserved\s+from\s+warehouse|automatically\s+dispatched|"
    r"auto[-\s]?reserved|expiry\s+date|batch\s+number|lot\s+number|unit\s+price)\b",
    re.IGNORECASE,
)


class CapabilityProfile(BaseModel):
    """Declared multimodal and functional capabilities of a registered model."""

    model_config = ConfigDict(frozen=True)

    input_modalities: tuple[Modality, ...] = (Modality.TEXT,)
    output_modalities: tuple[Modality, ...] = (Modality.TEXT,)
    supports_structured_json: bool = False
    supports_response_format_json: bool = True
    supports_embeddings: bool = False
    supports_tool_calling: bool = False
    supports_reasoning: bool = False
    max_input_tokens: int = Field(default=8192, ge=1)
    max_output_tokens: int = Field(default=1024, ge=1)
    context_limit: int | None = Field(default=None, ge=1)
    supports_streaming: bool = False
    reasoning_field: str | None = None
    supported_extra_params: tuple[str, ...] = ()

    @property
    def supports_vision(self) -> bool:
        return Modality.IMAGE in self.input_modalities

    def supports_all_modalities(
        self,
        required_inputs: tuple[Modality, ...],
        required_outputs: tuple[Modality, ...],
        *,
        requires_structured_json: bool = False,
        requires_embeddings: bool = False,
    ) -> bool:
        """Verify compatibility between a task's requirements and this model."""
        if not set(required_inputs).issubset(set(self.input_modalities)):
            return False
        if not set(required_outputs).issubset(set(self.output_modalities)):
            return False
        if requires_structured_json and not self.supports_structured_json:
            return False
        return not (requires_embeddings and not self.supports_embeddings)


class ModelSpec(BaseModel):
    """Configuration, capabilities, and zero-billing metadata for a specific model."""

    model_config = ConfigDict(frozen=True)

    model_id: str
    provider_id: AIProviderId
    display_name: str = ""
    model_family: str = ""
    model_type: ModelType = ModelType.LLM
    capabilities: CapabilityProfile
    supported_tasks: tuple[str, ...] = ()
    availability_status: ModelAvailabilityStatus = ModelAvailabilityStatus.AVAILABLE
    pricing_status: PricingStatus | None = None
    is_free_tier_approved: bool = False
    is_paid: bool = True
    is_deprecated: bool = False
    last_verified_at: str | None = None
    source_reference: str = ""
    default_parameters: dict[str, Any] = Field(default_factory=dict)
    deployment_scope: str = "hosted"
    allowed_data_classifications: tuple[DataClassification, ...] = (
        DataClassification.PUBLIC,
        DataClassification.INTERNAL_OPERATIONAL,
        DataClassification.MINIMIZED_NON_PII,
    )
    notes: str = ""

    @model_validator(mode="after")
    def _reconcile_pricing_and_availability(self) -> ModelSpec:
        if not self.display_name:
            object.__setattr__(self, "display_name", self.model_id)
        if self.is_deprecated:
            object.__setattr__(
                self, "availability_status", ModelAvailabilityStatus.DEPRECATED
            )
            object.__setattr__(self, "pricing_status", PricingStatus.NOT_AVAILABLE)
            object.__setattr__(self, "is_free_tier_approved", False)
            return self
        if self.pricing_status is None:
            if self.is_paid:
                object.__setattr__(self, "pricing_status", PricingStatus.PAID)
            elif self.is_free_tier_approved:
                object.__setattr__(self, "pricing_status", PricingStatus.VERIFIED_FREE)
            else:
                object.__setattr__(self, "pricing_status", PricingStatus.UNKNOWN)
            return self
        if self.pricing_status == PricingStatus.VERIFIED_FREE:
            object.__setattr__(self, "is_paid", False)
            object.__setattr__(self, "is_free_tier_approved", True)
        elif self.pricing_status == PricingStatus.PAID:
            object.__setattr__(self, "is_paid", True)
            object.__setattr__(self, "is_free_tier_approved", False)
        elif self.pricing_status == PricingStatus.TRIAL_ONLY:
            object.__setattr__(self, "is_paid", False)
            object.__setattr__(self, "is_free_tier_approved", False)
        else:
            object.__setattr__(self, "is_free_tier_approved", False)
        return self


class RetryPolicy(BaseModel):
    """Bounded retry policy for suitable transient provider failures."""

    model_config = ConfigDict(frozen=True)

    max_retries: int = Field(default=1, ge=0, le=3)
    initial_backoff_seconds: float = Field(default=0.25, ge=0.0, le=5.0)
    max_backoff_seconds: float = Field(default=2.0, ge=0.0, le=10.0)
    retryable_categories: tuple[AIErrorCategory, ...] = (
        AIErrorCategory.TIMEOUT,
        AIErrorCategory.TRANSIENT_ERROR,
    )


class TaskConfig(BaseModel):
    """Explicit task-specific AI cluster configuration."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    task_id: str
    purpose: str
    required_input_modalities: tuple[Modality, ...] = (Modality.TEXT,)
    required_output_modalities: tuple[Modality, ...] = (Modality.TEXT,)
    requires_structured_json: bool = False
    requires_embeddings: bool = False
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    primary_model: str
    fallback_models: tuple[str, ...] = ()
    allowed_providers: tuple[AIProviderId, ...] = ()
    prompt_template: str = ""
    max_input_bytes: int = Field(default=32768, ge=256, le=10_485_760)
    max_output_tokens: int = Field(default=1024, ge=16, le=8192)
    timeout_seconds: float = Field(default=8.0, ge=0.1, le=60.0)
    retry_policy: RetryPolicy = Field(default_factory=RetryPolicy)
    cooldown_seconds: int = Field(default=120, ge=1, le=3600)
    max_daily_requests: int = Field(default=100, ge=1, le=100000)
    data_classification: DataClassification = DataClassification.MINIMIZED_NON_PII
    allow_external_provider: bool = True
    requires_human_review: bool = True
    requires_context_verification: bool = False
    allows_mock_in_production: bool = False
    allow_fallback: bool = True
    enabled: bool = True


class MultimodalAttachment(BaseModel):
    """Metadata and optional payload for multimodal inputs (image, PDF, audio)."""

    modality: Modality
    mime_type: str = Field(..., min_length=3, max_length=120)
    size_bytes: int = Field(..., ge=1, le=10_485_760)
    content_base64: str | None = None
    content_ref: str | None = Field(default=None, max_length=512)
    sha256_prefix: str | None = Field(default=None, max_length=32)


# =============================================================================
# Task-Specific Input & Output Schemas
# =============================================================================


class MatchingCandidateSummary(BaseModel):
    """Anonymized, privacy-minimized candidate summary (no PII/contacts)."""

    reference_id: str = Field(..., min_length=1, max_length=64)
    category: str = Field(..., min_length=1, max_length=64)
    urgency: str = Field(..., min_length=1, max_length=32)
    locality: str | None = Field(default=None, max_length=150)
    pin_code: str | None = Field(default=None, max_length=16)
    ward_or_gp: str | None = Field(default=None, max_length=120)
    landmark: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    branch_scope_ref: str | None = Field(default=None, max_length=64)
    submission_status: str | None = Field(default=None, max_length=32)
    affected_families_count: int | None = Field(default=None, ge=0)
    affected_people_count: int | None = Field(default=None, ge=0)
    submitted_date_utc: str | None = Field(default=None, max_length=32)
    summary_text: str = Field(..., min_length=3, max_length=2000)
    resource_signals: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    duplicate_indicator: str | None = Field(default=None, max_length=64)
    deterministic_score: float = Field(..., ge=0.0, le=1.0)
    deterministic_signals: list[str] = Field(default_factory=list)
    deterministic_conflicts: list[str] = Field(default_factory=list)


class MatchingVerificationInput(BaseModel):
    """Input for `need_matching_verification` after deterministic candidate retrieval."""

    source_candidate: MatchingCandidateSummary
    target_candidate: MatchingCandidateSummary
    algorithm_band: str = Field(..., min_length=1, max_length=64)
    same_organization: bool = True
    same_branch_scope: bool | None = None
    time_delta_days: float | None = Field(default=None, ge=0.0)
    context_fingerprint: str | None = Field(default=None, max_length=64)


class MatchingVerificationOutput(BaseModel):
    """Structured AI context verification output for candidate matching.

    AI must independently assess context and return a concrete verification_status.
    """

    verification_status: ContextVerificationStatus
    candidate_reference: str | None = Field(default=None, max_length=128)
    explanation: str = Field(..., min_length=5, max_length=2000)
    supporting_factors: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    conflicting_signals: list[str] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    resource_compatibility: str | None = Field(default=None, max_length=32)
    location_time_compatibility: str | None = Field(default=None, max_length=32)
    duplicate_or_overlap_concerns: list[str] = Field(default_factory=list)
    evidence_strength: EvidenceStrength | None = None
    human_review_required: bool = True

    def is_presentable_as_ai_supported_match(self) -> bool:
        """Only explicitly supported results with contextual evidence and human_review_required may be surfaced as supported."""
        if (
            self.verification_status != ContextVerificationStatus.SUPPORTED
            or self.human_review_required is not True
            or not self.explanation.strip()
        ):
            return False
        if (self.resource_compatibility or "").strip().lower() == "incompatible":
            return False
        if (self.location_time_compatibility or "").strip().lower() == "incompatible":
            return False
        return self.evidence_strength != EvidenceStrength.INSUFFICIENT


class ClusteringVerificationInput(BaseModel):
    """Input for `need_clustering_verification` across a candidate cluster."""

    cluster_reference_id: str = Field(..., min_length=1, max_length=64)
    members: list[MatchingCandidateSummary] = Field(..., min_length=2, max_length=25)
    algorithm_cluster_signals: list[str] = Field(default_factory=list)
    deterministic_group_conflicts: list[str] = Field(default_factory=list)
    same_organization: bool = True
    branch_scope_consistent: bool | None = None
    time_span_days: float | None = Field(default=None, ge=0.0)
    member_count: int | None = Field(default=None, ge=2, le=50)
    cluster_version: int = Field(default=1, ge=1)
    context_fingerprint: str | None = Field(default=None, max_length=64)


class ClusteringVerificationOutput(BaseModel):
    """Structured AI context verification output for cluster/group cohesion.

    Evaluates full-group compatibility (not merely pairwise similarity) and
    never authorizes automatic merging, need claiming, or aid commitment.
    """

    verification_status: ContextVerificationStatus
    cluster_reference: str | None = Field(default=None, max_length=128)
    explanation: str = Field(..., min_length=5, max_length=2000)
    supporting_factors: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    conflicting_signals: list[str] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    group_cohesion_assessment: str | None = Field(default=None, max_length=32)
    resource_compatibility: str | None = Field(default=None, max_length=32)
    location_time_compatibility: str | None = Field(default=None, max_length=32)
    duplicate_or_overlap_concerns: list[str] = Field(default_factory=list)
    recommended_action: str | None = Field(default=None, max_length=32)
    evidence_strength: EvidenceStrength | None = None
    human_review_required: bool = True

    def is_presentable_as_ai_supported_cluster(self) -> bool:
        """Only explicitly supported, group-cohesive results with evidence and human review may be surfaced."""
        if (
            self.verification_status != ContextVerificationStatus.SUPPORTED
            or self.human_review_required is not True
            or not self.explanation.strip()
        ):
            return False
        if not self.supporting_factors:
            return False
        if (self.group_cohesion_assessment or "").strip().lower() in (
            "too_broad",
            "contradictory",
            "mixed",
            "insufficient",
        ):
            return False
        if (self.recommended_action or "").strip().lower() in (
            "split_group",
            "reject_group",
            "needs_human_review",
        ):
            return False
        if (self.resource_compatibility or "").strip().lower() == "incompatible":
            return False
        if (self.location_time_compatibility or "").strip().lower() == "incompatible":
            return False
        return self.evidence_strength != EvidenceStrength.INSUFFICIENT


class NeedDraftSourceSummary(BaseModel):
    """Strictly non-PII source summary supplied to `need_draft_assistance`."""

    source_reference_id: str = Field(..., min_length=1, max_length=64)
    category: str = Field(..., min_length=2, max_length=64)
    urgency: str = Field(..., min_length=2, max_length=32)
    verification_state: str = Field(default="unverified", max_length=32)
    duplicate_review_state: str = Field(default="pending_review", max_length=32)
    locality: str | None = Field(default=None, max_length=160)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    pin_code: str | None = Field(default=None, max_length=16)
    title: str = Field(..., min_length=2, max_length=200)
    operational_summary: str = Field(..., min_length=3, max_length=2000)
    affected_families_count: int | None = Field(default=None, ge=0)
    affected_people_count: int | None = Field(default=None, ge=0)
    structured_resources: list[dict[str, Any]] = Field(default_factory=list)
    submitted_date_utc: str | None = Field(default=None, max_length=32)


class NeedIntakeResourceItem(BaseModel):
    """Structured resource/item entry extracted from unstructured NGO intake notes."""

    name: str = Field(..., min_length=1, max_length=200)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=64)


class NeedIntakeLocationOutput(BaseModel):
    """Structured location fields extracted ONLY when present in unstructured input."""

    address_line: str | None = Field(default=None, max_length=500)
    locality: str | None = Field(default=None, max_length=150)
    city: str | None = Field(default=None, max_length=100)
    district: str | None = Field(default=None, max_length=100)
    state_province: str | None = Field(default=None, max_length=100)
    pin_code: str | None = Field(default=None, max_length=16)
    country_code: str | None = Field(default=None, max_length=8)


class NeedIntakeExtractionInput(BaseModel):
    """Privacy-minimized input for `need_intake_extraction`."""

    requirement_text: str = Field(..., min_length=10, max_length=6000)
    branch_name: str | None = Field(default=None, max_length=160)
    language_hint: str = Field(default="auto", max_length=16)
    allowed_categories: list[str] = Field(default_factory=list)
    allowed_urgencies: list[str] = Field(default_factory=list)


class NeedIntakeExtractionOutput(BaseModel):
    """Strict validated structured output for AI-assisted NGO Need Intake."""

    title: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=64)
    subcategory: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    required_resources: list[NeedIntakeResourceItem] = Field(default_factory=list)
    location: NeedIntakeLocationOutput = Field(default_factory=NeedIntakeLocationOutput)
    urgency: str | None = Field(default=None, max_length=32)
    requested_deadline_text: str | None = Field(default=None, max_length=120)
    target_date: str | None = Field(default=None, max_length=32)
    beneficiary_description: str | None = Field(default=None, max_length=500)
    supporting_information: str | None = Field(default=None, max_length=1000)
    missing_information: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    validation_warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True

    def has_prohibited_authority_claims(self) -> bool:
        """Detect prohibited verification/approval claims in AI intake output."""
        combined = " ".join(
            [
                self.title or "",
                self.description or "",
                self.supporting_information or "",
                *self.validation_warnings,
            ]
        )
        return bool(_PROHIBITED_AUTHORITY_CLAIMS_RE.search(combined))


class NeedDraftSuggestedResource(BaseModel):
    """Evidence-grounded resource requirement item inside an AI-assisted Need Draft."""

    name: str = Field(..., min_length=2, max_length=200)
    quantity: float | None = Field(default=None, gt=0)
    unit: str | None = Field(default=None, max_length=64)
    evidence_backed: bool = False


class NeedDraftAssistanceInput(BaseModel):
    """Input for `need_draft_assistance` (strictly non-PII, evidence-bounded)."""

    draft_reference_id: str = Field(..., min_length=1, max_length=64)
    sources: list[NeedDraftSourceSummary] = Field(..., min_length=1, max_length=25)
    deterministic_draft: dict[str, Any] = Field(default_factory=dict)
    deterministic_conflicts: list[str] = Field(default_factory=list)
    deterministic_missing_fields: list[str] = Field(default_factory=list)
    source_context_fingerprint: str = Field(..., min_length=8, max_length=64)
    assessment_group_reference: str | None = Field(default=None, max_length=64)


class NeedDraftAssistanceOutput(BaseModel):
    """Structured, non-authoritative AI output for final Need Draft assistance.

    Readiness states returned by AI NEVER indicate approval, verification, or
    submission; human officer review and explicit confirmation remain mandatory.
    """

    readiness_state: NeedDraftReadinessState
    draft_title: str = Field(..., min_length=3, max_length=200)
    need_description: str = Field(..., min_length=5, max_length=5000)
    resource_category: str | None = Field(default=None, max_length=64)
    requested_resources: list[NeedDraftSuggestedResource] = Field(default_factory=list)
    relevant_time_window: str | None = Field(default=None, max_length=160)
    general_locality: str | None = Field(default=None, max_length=200)
    source_references: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    conflicting_evidence: list[str] = Field(default_factory=list)
    evidence_strength: EvidenceStrength | None = None
    review_warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True

    def has_prohibited_authority_claims(self) -> bool:
        """Detect misleading claims that the need is verified, approved, or guaranteed aid."""
        combined = " ".join(
            [
                self.draft_title,
                self.need_description,
                *self.review_warnings,
            ]
        )
        return bool(_PROHIBITED_AUTHORITY_CLAIMS_RE.search(combined))


class DocumentUnderstandingInput(BaseModel):
    """Input for `ngo_document_understanding` (non-authoritative document assistance)."""

    document_kind: str = Field(..., min_length=2, max_length=80)
    extracted_text: str | None = Field(default=None, max_length=20000)
    language_hint: str = Field(default="en", max_length=16)
    source_reference_id: str | None = Field(default=None, max_length=64)
    source_context_fingerprint: str | None = Field(default=None, max_length=64)
    attachment_references: list[str] = Field(default_factory=list)
    ocr_status: str | None = Field(default=None, max_length=64)


class DocumentUnderstandingOutput(BaseModel):
    """Structured extraction summary; never verifies legal identity or approves an NGO."""

    summary: str = Field(..., min_length=3, max_length=2000)
    detected_fields: dict[str, str] = Field(default_factory=dict)
    uncertain_fields: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    conflicting_statements: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    evidence_strength: EvidenceStrength | None = None
    understanding_state: DocumentUnderstandingState | None = None
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True

    def has_prohibited_authority_claims(self) -> bool:
        combined = " ".join([self.summary, *self.warnings])
        return bool(_PROHIBITED_AUTHORITY_CLAIMS_RE.search(combined))


class FieldReportUnderstandingInput(BaseModel):
    """Input for `field_report_understanding` (volunteer/reporter notes or scans)."""

    report_reference_id: str | None = Field(default=None, max_length=64)
    notes_text: str | None = Field(default=None, max_length=20000)
    language_hint: str = Field(default="en", max_length=16)
    document_type: str = Field(default="field_report", max_length=64)
    source_context_fingerprint: str | None = Field(default=None, max_length=64)
    attachment_references: list[str] = Field(default_factory=list)
    deterministic_fields: dict[str, Any] = Field(default_factory=dict)
    ocr_status: str | None = Field(default=None, max_length=64)


class FieldReportUnderstandingOutput(BaseModel):
    """Structured editable suggestions without hallucinating missing quantities."""

    document_type: str | None = Field(default=None, max_length=64)
    source_reference: str | None = Field(default=None, max_length=64)
    suggested_title: str | None = None
    summary: str = Field(..., min_length=3, max_length=3000)
    incident_description: str | None = Field(default=None, max_length=3000)
    suggested_category: str | None = None
    suggested_urgency: str | None = None
    extracted_resources: list[NeedDraftSuggestedResource] = Field(default_factory=list)
    relevant_time_window: str | None = Field(default=None, max_length=160)
    general_locality: str | None = Field(default=None, max_length=200)
    observed_conditions: list[str] = Field(default_factory=list)
    evidence_references: list[str] = Field(default_factory=list)
    uncertain_fields: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    conflicting_statements: list[str] = Field(default_factory=list)
    evidence_strength: EvidenceStrength | None = None
    understanding_state: DocumentUnderstandingState | None = None
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True

    def has_prohibited_authority_claims(self) -> bool:
        combined = " ".join(
            [
                self.suggested_title or "",
                self.summary,
                self.incident_description or "",
                *self.warnings,
            ]
        )
        return bool(_PROHIBITED_AUTHORITY_CLAIMS_RE.search(combined))


class CatalogCandidateItemSummary(BaseModel):
    """Minimized verified catalog item or kit entry supplied as grounding context."""

    code: str = Field(..., min_length=1, max_length=100)
    kind: Literal["item", "kit"] = "item"
    label: str = Field(..., min_length=1, max_length=200)
    category: str = Field(..., min_length=2, max_length=64)
    default_unit: str = Field(..., min_length=1, max_length=40)
    allowed_units: list[str] = Field(default_factory=list)
    description: str = Field(default="", max_length=400)
    requires_cold_chain: bool = False
    requires_clinical_oversight: bool = False
    incompatible_with: list[str] = Field(default_factory=list)
    compatibility_notes: str = Field(default="", max_length=400)
    component_items: list[dict[str, Any]] = Field(default_factory=list)


class InventoryCommitmentSnapshotItem(BaseModel):
    """Non-live Need-level commitment snapshot (never authoritative warehouse stock)."""

    name: str = Field(..., min_length=1, max_length=200)
    required_quantity: float = Field(..., ge=0.0)
    committed_quantity: float = Field(default=0.0, ge=0.0)
    unmet_quantity: float = Field(default=0.0, ge=0.0)
    unit: str = Field(default="units", max_length=40)
    snapshot_note: str = Field(
        default="need_commitment_snapshot_not_live_stock", max_length=120
    )


class InventoryRecommendedEntry(BaseModel):
    """Single catalog-grounded recommendation requiring human confirmation."""

    catalog_code: str = Field(..., min_length=1, max_length=100)
    kind: Literal["item", "kit"] = "item"
    label: str = Field(..., min_length=1, max_length=200)
    recommended_quantity: float | None = Field(default=None, gt=0.0, le=100000.0)
    unit: str = Field(..., min_length=1, max_length=40)
    reason: str = Field(..., min_length=3, max_length=600)
    confidence_level: Literal["high", "medium", "low"] = "medium"
    kit_components: list[dict[str, Any]] = Field(default_factory=list)
    requires_cold_chain: bool = False
    requires_clinical_oversight: bool = False
    requires_human_confirmation: bool = True
    catalog_verified: bool = True
    stock_verified: bool = False


class InventoryIncompatibleEntry(BaseModel):
    """Explicit incompatibility or operational constraint for a catalog entry."""

    catalog_code: str = Field(..., min_length=1, max_length=100)
    label: str = Field(default="", max_length=200)
    reason: str = Field(..., min_length=3, max_length=400)


class InventoryAssistanceInput(BaseModel):
    """Input for `inventory_assistance` (catalog-grounded resource planning support)."""

    need_reference_id: str = Field(..., min_length=1, max_length=64)
    category: str = Field(..., min_length=2, max_length=64)
    urgency: str = Field(..., min_length=2, max_length=32)
    operational_summary: str = Field(..., min_length=5, max_length=8000)
    affected_people_count: int | None = Field(default=None, ge=0, le=1000000)
    affected_families_count: int | None = Field(default=None, ge=0, le=500000)
    current_items: list[dict[str, Any]] = Field(default_factory=list)
    commitment_snapshot: list[InventoryCommitmentSnapshotItem] = Field(
        default_factory=list
    )
    verified_catalog_candidates: list[CatalogCandidateItemSummary] = Field(
        default_factory=list
    )
    catalog_version: str | None = Field(default=None, max_length=64)
    catalog_fingerprint: str | None = Field(default=None, max_length=64)
    source_context_fingerprint: str | None = Field(default=None, max_length=64)
    stock_ledger_available: bool = False


class InventoryAssistanceOutput(BaseModel):
    """Non-authoritative catalog-grounded inventory and kit suggestions."""

    assistance_state: InventoryAssistanceState = (
        InventoryAssistanceState.RECOMMENDED_FOR_HUMAN_REVIEW
    )
    recommended_items: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[InventoryRecommendedEntry] = Field(default_factory=list)
    incompatible_items: list[InventoryIncompatibleEntry] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    insufficient_catalog_evidence: bool = False
    catalog_verified: bool = True
    stock_verified: bool = False
    stock_verification_note: str = Field(
        default=(
            "Warehouse stock availability has not been checked; catalog recommendations "
            "do not confirm stock or guarantee fulfillment."
        ),
        max_length=500,
    )
    rationale: str = Field(..., min_length=5, max_length=2000)
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True

    def has_prohibited_authority_or_stock_claims(self) -> bool:
        """Detect prohibited authority, stock, expiry, batch, or guarantee claims."""
        fragments = [
            self.rationale,
            self.stock_verification_note,
            *self.warnings,
            *(item.reason for item in self.recommendations),
            *(inc.reason for inc in self.incompatible_items),
        ]
        combined = " ".join(fragments)
        return bool(
            _PROHIBITED_AUTHORITY_CLAIMS_RE.search(combined)
            or _PROHIBITED_STOCK_CLAIMS_RE.search(combined)
        )


class TranslationInput(BaseModel):
    """Input for `multilingual_translation` (minimized non-PII text)."""

    source_text: str = Field(..., min_length=1, max_length=10000)
    source_language: str = Field(default="auto", max_length=16)
    target_language: str = Field(..., min_length=2, max_length=16)
    content_kind: str = Field(default="operational_description", max_length=64)
    preserved_numeric_tokens: list[str] = Field(default_factory=list, max_length=40)
    preserved_date_tokens: list[str] = Field(default_factory=list, max_length=20)
    supported_languages: list[str] = Field(
        default_factory=lambda: ["en", "hi", "bn"], max_length=20
    )


class TranslationOutput(BaseModel):
    """Structured translation output preserving uncertainty warnings & factual fidelity."""

    translated_text: str = Field(..., min_length=1, max_length=12000)
    detected_source_language: str = Field(default="unknown", max_length=16)
    target_language: str = Field(default="en", max_length=16)
    translation_state: str = Field(default="translated_for_human_review", max_length=64)
    confidence_level: str = Field(default="medium", max_length=32)
    preserved_tokens: list[str] = Field(default_factory=list)
    missing_context: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True

    @model_validator(mode="after")
    def validate_non_authoritative_translation(self) -> TranslationOutput:
        if not self.human_review_required:
            raise ValueError(
                "TranslationOutput must enforce human_review_required=True."
            )
        if _PROHIBITED_AUTHORITY_CLAIMS_RE.search(self.translated_text):
            raise ValueError(
                "TranslationOutput cannot assert autonomous administrative approval or verification."
            )
        return self


class SummarizationInput(BaseModel):
    """Input for `text_summarization`."""

    source_text: str = Field(..., min_length=10, max_length=20000)
    max_bullets: int = Field(default=5, ge=1, le=12)


class SummarizationOutput(BaseModel):
    """Structured non-authoritative summary output."""

    summary: str = Field(..., min_length=3, max_length=3000)
    key_points: list[str] = Field(default_factory=list)
    human_review_required: bool = True


class ImpactSummarizationInput(BaseModel):
    """Privacy-minimized verified impact aggregate payload for disabled-by-default AI summary."""

    verified_deliveries_count: int = Field(..., ge=0)
    partial_verified_deliveries_count: int = Field(default=0, ge=0)
    total_verified_quantity: float = Field(default=0.0, ge=0.0)
    excluded_unverified_count: int = Field(default=0, ge=0)
    category_aggregates: list[dict[str, Any]] = Field(
        default_factory=list, max_length=50
    )
    need_aggregates: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    period_aggregates: list[dict[str, Any]] = Field(default_factory=list, max_length=50)
    source_impact_record_ids: list[str] = Field(default_factory=list, max_length=100)


class ImpactSummarizationOutput(BaseModel):
    """Structured AI-generated impact narrative requiring human review before publication."""

    summary: str = Field(..., min_length=5, max_length=3000)
    key_points: list[str] = Field(default_factory=list)
    source_impact_record_ids: list[str] = Field(default_factory=list)
    ai_generated_label: str = "AI-generated draft summary (requires human review)"
    human_review_required: bool = True
    publishable_without_review: bool = False


class ImageDocumentOcrInput(BaseModel):
    """Input for `image_document_ocr`."""

    instruction: str = Field(
        default="Transcribe readable text without inventing missing details.",
        max_length=500,
    )
    language_hint: str = Field(default="en", max_length=16)


class ImageDocumentOcrOutput(BaseModel):
    """Plaintext transcription output from an image or scanned document."""

    transcribed_text: str
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True


class AudioSpeechInput(BaseModel):
    """Input for `audio_speech_processing`."""

    language_hint: str = Field(default="auto", max_length=16)
    task_mode: str = Field(default="transcribe", max_length=32)


class AudioSpeechOutput(BaseModel):
    """Structured audio transcription output."""

    transcript: str
    detected_language: str = Field(default="unknown", max_length=16)
    warnings: list[str] = Field(default_factory=list)
    human_review_required: bool = True


class SemanticEmbeddingInput(BaseModel):
    """Input for `semantic_embedding`."""

    text: str = Field(..., min_length=2, max_length=4000)
    output_dimensionality: int = Field(default=768, ge=128, le=3072)


class SemanticEmbeddingOutput(BaseModel):
    """Numeric embedding vector output."""

    dimensions: int = Field(..., ge=1)
    vector: list[float] = Field(..., min_length=1)


# =============================================================================
# Gateway Request / Response / Status Contracts
# =============================================================================


class AIRequest(BaseModel):
    """Normalized request entering the Unified AI Gateway."""

    task_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    attachments: list[MultimodalAttachment] = Field(default_factory=list)
    data_classification: DataClassification | None = None
    user_id: UUID | None = None
    user_ai_assist_enabled: bool | None = None
    organization_id: UUID | None = None
    correlation_id: str | None = Field(default=None, max_length=64)
    preferred_provider: AIProviderId | None = None
    preferred_model: str | None = Field(default=None, max_length=128)
    allow_fallback: bool = True


class AIUsageSummary(BaseModel):
    """Token and latency usage metadata (never contains prompt/output text)."""

    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    attempts: int = 0


class AIResponse(BaseModel):
    """Controlled response from the Unified AI Gateway."""

    request_id: str
    task_id: str
    success: bool
    provider_id: AIProviderId | None = None
    model_id: str | None = None
    structured_output: dict[str, Any] | None = None
    output_text: str | None = None
    verification_status: ContextVerificationStatus | None = None
    fallback_used: bool = False
    fallback_to_manual: bool = False
    human_review_required: bool = True
    error_category: AIErrorCategory | None = None
    error_message: str | None = None
    usage: AIUsageSummary = Field(default_factory=AIUsageSummary)
    redacted_fields: list[str] = Field(default_factory=list)
    provenance: dict[str, Any] = Field(default_factory=dict)


class ProviderHealthStatus(BaseModel):
    """Sanitized runtime health & cooldown summary for one provider."""

    provider_id: AIProviderId
    enabled: bool
    configured: bool
    is_mock: bool
    operational_available: bool = False
    cooldown_state: CooldownState = CooldownState.CLOSED
    cooldown_remaining_seconds: float = 0.0
    last_cooldown_reason: str | None = None
    requests_today: int = 0
    daily_limit: int = 0
    quota_exhausted: bool = False
    default_model: str | None = None
    available_models: list[str] = Field(default_factory=list)
    last_health_check: str | None = None
    last_error_category: AIErrorCategory | None = None
    base_url: str | None = None


class ModelRegistryStatusItem(BaseModel):
    """Non-secret status view of a single registered AI model."""

    provider_id: AIProviderId
    model_id: str
    display_name: str
    model_type: ModelType = ModelType.LLM
    input_modalities: list[Modality] = Field(default_factory=list)
    output_modalities: list[Modality] = Field(default_factory=list)
    availability_status: ModelAvailabilityStatus = ModelAvailabilityStatus.AVAILABLE
    pricing_status: PricingStatus = PricingStatus.UNKNOWN
    is_default_for_provider: bool = False
    requests_today: int = 0
    in_cooldown: bool = False
    context_limit: int | None = None
    last_verified_at: str | None = None


class TaskAvailabilityItem(BaseModel):
    """Public/authenticated capability view of a task cluster (no secrets)."""

    task_id: str
    purpose: str
    enabled: bool
    available: bool = False
    unavailable_reason: str | None = None
    required_input_modalities: list[Modality]
    required_output_modalities: list[Modality]
    primary_model: str
    allowed_providers: list[AIProviderId] = Field(default_factory=list)
    requires_context_verification: bool
    requires_human_review: bool
    data_classification: DataClassification
    requests_today: int = 0
    daily_limit: int = 0
    quota_exhausted: bool = False
    in_cooldown: bool = False


class AIGatewayStatusResponse(BaseModel):
    """Non-secret operational status returned by the gateway and API."""

    ai_enabled: bool
    user_ai_assist_enabled: bool = True
    effective_ai_available: bool
    external_ai_available: bool = False
    zero_billing_enforced: bool = True
    allow_paid_models: bool = False
    allow_billing_upgrade: bool = False
    allow_automatic_credit_purchase: bool = False
    environment: str
    multi_instance_accounting_scope: str = "per_process_in_memory"
    configured_provider_categories: list[str] = Field(default_factory=list)
    providers: list[ProviderHealthStatus] = Field(default_factory=list)
    model_registry_count: int = 0
    verified_free_model_count: int = 0
    models: list[ModelRegistryStatusItem] = Field(default_factory=list)
    tasks: list[TaskAvailabilityItem] = Field(default_factory=list)
