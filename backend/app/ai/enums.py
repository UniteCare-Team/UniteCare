"""Enumerations for the UniteCare Unified AI Gateway (Phase 1)."""

from __future__ import annotations

from enum import StrEnum


class Modality(StrEnum):
    """Supported input/output modalities across task-specific AI clusters."""

    TEXT = "text"
    STRUCTURED_JSON = "structured_json"
    IMAGE = "image"
    DOCUMENT_PDF = "document_pdf"
    AUDIO = "audio"
    EMBEDDING = "embedding"


class DataClassification(StrEnum):
    """Privacy classification controlling whether data may leave the backend."""

    PUBLIC = "public"
    INTERNAL_OPERATIONAL = "internal_operational"
    MINIMIZED_NON_PII = "minimized_non_pii"
    CONFIDENTIAL_PII = "confidential_pii"
    RESTRICTED_IDENTITY = "restricted_identity"


class ContextVerificationStatus(StrEnum):
    """Structured AI assessment outcomes for Algorithm + AI Context Verification.

    AI must independently evaluate supplied context and never blindly agree with
    the deterministic candidate-generation algorithm.
    """

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    INSUFFICIENT_CONTEXT = "insufficient_context"
    CONFLICTING_CONTEXT = "conflicting_context"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class EvidenceStrength(StrEnum):
    """Qualitative evidence-strength classification (avoids false numeric calibration)."""

    STRONG = "strong"
    MODERATE = "moderate"
    WEAK = "weak"
    INSUFFICIENT = "insufficient"


class MatchEligibilityState(StrEnum):
    """Explicit lifecycle state for candidate matching and AI context verification."""

    CANDIDATE_RETRIEVED = "candidate_retrieved"
    CANDIDATE_RANKED = "candidate_ranked"
    VERIFICATION_PENDING = "verification_pending"
    VERIFICATION_SUPPORTED = "verification_supported"
    VERIFICATION_UNSUPPORTED = "verification_unsupported"
    VERIFICATION_INSUFFICIENT = "verification_insufficient"
    VERIFICATION_CONFLICTING = "verification_conflicting"
    VERIFICATION_UNAVAILABLE = "verification_unavailable"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    HUMAN_CONFIRMED = "human_confirmed"
    HUMAN_REJECTED = "human_rejected"
    STALE = "stale"


class ClusterEligibilityState(StrEnum):
    """Explicit lifecycle state for candidate need clusters and AI group verification."""

    CANDIDATE_CLUSTER = "candidate_cluster"
    VERIFICATION_PENDING = "verification_pending"
    VERIFICATION_SUPPORTED = "verification_supported"
    VERIFICATION_UNSUPPORTED = "verification_unsupported"
    VERIFICATION_INSUFFICIENT = "verification_insufficient"
    VERIFICATION_CONFLICTING = "verification_conflicting"
    VERIFICATION_UNAVAILABLE = "verification_unavailable"
    HUMAN_REVIEW_REQUIRED = "human_review_required"
    HUMAN_CONFIRMED = "human_confirmed"
    HUMAN_REJECTED = "human_rejected"
    STALE = "stale"


class NeedDraftReadinessState(StrEnum):
    """Explicit submission-readiness lifecycle state for AI-assisted Need Drafts.

    Note: `ready_for_human_review` NEVER means approved, verified, or submitted.
    """

    READY_FOR_HUMAN_REVIEW = "ready_for_human_review"
    NEEDS_CLARIFICATION = "needs_clarification"
    CONFLICTING_SOURCE_INFORMATION = "conflicting_source_information"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    AI_UNAVAILABLE = "ai_unavailable"
    STALE_DRAFT = "stale_draft"
    HUMAN_EDITED = "human_edited"
    HUMAN_SUBMITTED = "human_submitted"


class DocumentUnderstandingState(StrEnum):
    """Explicit lifecycle state for NGO document and field-report AI understanding.

    Note: `understood_for_human_review` NEVER means verified, approved, or merged.
    """

    UNDERSTOOD_FOR_HUMAN_REVIEW = "understood_for_human_review"
    NEEDS_CLARIFICATION = "needs_clarification"
    CONFLICTING_INFORMATION = "conflicting_information"
    INSUFFICIENT_OR_UNREADABLE = "insufficient_or_unreadable"
    OCR_UNAVAILABLE = "ocr_unavailable"
    PRIVACY_BLOCKED = "privacy_blocked"
    AI_UNAVAILABLE = "ai_unavailable"
    STALE_EXTRACTION = "stale_extraction"
    HUMAN_REVIEWED = "human_reviewed"


class InventoryAssistanceState(StrEnum):
    """Explicit lifecycle state for catalog-grounded inventory assistance.

    Catalog recommendations NEVER confirm live warehouse stock or guarantee fulfillment.
    """

    RECOMMENDED_FOR_HUMAN_REVIEW = "recommended_for_human_review"
    PARTIAL_RECOMMENDATION = "partial_recommendation"
    INSUFFICIENT_CONTEXT = "insufficient_context"
    NO_SUITABLE_CATALOG_ITEMS = "no_suitable_catalog_items"
    INCOMPATIBILITY_WARNING = "incompatibility_warning"
    PRIVACY_BLOCKED = "privacy_blocked"
    AI_UNAVAILABLE = "ai_unavailable"
    STALE_CONTEXT = "stale_context"
    HUMAN_REVIEWED = "human_reviewed"


class MultilingualTranslationState(StrEnum):
    """Explicit outcome states for Phase 8 AI-assisted operational translation."""

    TRANSLATED_FOR_HUMAN_REVIEW = "translated_for_human_review"
    UNSUPPORTED_LANGUAGE = "unsupported_language"
    AMBIGUOUS_INPUT = "ambiguous_input"
    INSUFFICIENT_CONTEXT = "insufficient_context"
    PRIVACY_BLOCKED = "privacy_blocked"
    AI_UNAVAILABLE = "ai_unavailable"
    STALE_TRANSLATION = "stale_translation"
    HUMAN_REVIEWED = "human_reviewed"


class AIProviderId(StrEnum):
    """Logical provider identifiers supported by the gateway abstraction."""

    MOCK = "mock"
    LOCAL_DETERMINISTIC = "local"
    GEMINI = "gemini"
    NVIDIA_NIM = "nvidia_nim"
    GROQ = "groq"
    CLOUDFLARE_WORKERS_AI = "cloudflare_workers_ai"
    OPENROUTER = "openrouter"


_PROVIDER_ALIASES: dict[str, AIProviderId] = {
    "mock": AIProviderId.MOCK,
    "local": AIProviderId.LOCAL_DETERMINISTIC,
    "gemini": AIProviderId.GEMINI,
    "google": AIProviderId.GEMINI,
    "google_gemini": AIProviderId.GEMINI,
    "nvidia": AIProviderId.NVIDIA_NIM,
    "nvidia_nim": AIProviderId.NVIDIA_NIM,
    "nvidia_catalog": AIProviderId.NVIDIA_NIM,
    "groq": AIProviderId.GROQ,
    "cloudflare": AIProviderId.CLOUDFLARE_WORKERS_AI,
    "cloudflare_workers_ai": AIProviderId.CLOUDFLARE_WORKERS_AI,
    "openrouter": AIProviderId.OPENROUTER,
}


def normalize_provider_id(raw: str | AIProviderId | None) -> AIProviderId | None:
    """Normalize provider identifier aliases (e.g. 'nvidia' -> AIProviderId.NVIDIA_NIM)."""
    if raw is None:
        return None
    if isinstance(raw, AIProviderId):
        return raw
    cleaned = str(raw).strip().lower()
    if not cleaned:
        return None
    return _PROVIDER_ALIASES.get(cleaned)


class PricingStatus(StrEnum):
    """Zero-billing verification state for registered models."""

    VERIFIED_FREE = "verified_free"
    TRIAL_ONLY = "trial_only"
    PAID = "paid"
    UNKNOWN = "unknown"
    NOT_AVAILABLE = "not_available"


class ModelAvailabilityStatus(StrEnum):
    """Curated operational availability state for a registered model."""

    AVAILABLE = "available"
    REQUIRES_VERIFICATION = "requires_verification"
    UNAVAILABLE = "unavailable"
    DEPRECATED = "deprecated"


class ModelType(StrEnum):
    """High-level model category for capability and routing validation."""

    LLM = "llm"
    VLM = "vlm"
    EMBEDDING = "embedding"
    AUDIO = "audio"
    OTHER = "other"


class AIErrorCategory(StrEnum):
    """Structured failure categories for predictable degradation to manual workflows."""

    AI_DISABLED = "ai_disabled"
    USER_PREFERENCE_DISABLED = "user_preference_disabled"
    TASK_NOT_FOUND = "task_not_found"
    TASK_DISABLED = "task_disabled"
    INPUT_VALIDATION_ERROR = "input_validation_error"
    OUTPUT_VALIDATION_ERROR = "output_validation_error"
    CAPABILITY_MISMATCH = "capability_mismatch"
    PRIVACY_POLICY_BLOCKED = "privacy_policy_blocked"
    BILLING_POLICY_BLOCKED = "billing_policy_blocked"
    MOCK_FORBIDDEN_IN_PRODUCTION = "mock_forbidden_in_production"
    PROVIDER_NOT_CONFIGURED = "provider_not_configured"
    PROVIDER_IN_COOLDOWN = "provider_in_cooldown"
    QUOTA_EXHAUSTED = "quota_exhausted"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    TRANSIENT_ERROR = "transient_error"
    PERMANENT_ERROR = "permanent_error"
    NO_ELIGIBLE_MODEL = "no_eligible_model"


class CooldownState(StrEnum):
    """Circuit-breaker / cooldown states for provider-model endpoints."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class TaskIdentifier(StrEnum):
    """Canonical task identifiers for UniteCare task-specific AI clusters."""

    NEED_MATCHING_VERIFICATION = "need_matching_verification"
    NEED_CLUSTERING_VERIFICATION = "need_clustering_verification"
    NEED_DRAFT_ASSISTANCE = "need_draft_assistance"
    NEED_INTAKE_EXTRACTION = "need_intake_extraction"
    NGO_DOCUMENT_UNDERSTANDING = "ngo_document_understanding"
    FIELD_REPORT_UNDERSTANDING = "field_report_understanding"
    INVENTORY_ASSISTANCE = "inventory_assistance"
    MULTILINGUAL_TRANSLATION = "multilingual_translation"
    TEXT_SUMMARIZATION = "text_summarization"
    IMPACT_SUMMARIZATION = "impact_summarization"
    IMAGE_DOCUMENT_OCR = "image_document_ocr"
    AUDIO_SPEECH_PROCESSING = "audio_speech_processing"
    SEMANTIC_EMBEDDING = "semantic_embedding"
