"""Phase 3 Need Matching AI Context Verification & Match Eligibility Policy.

Core UniteCare Rule:
- Deterministic algorithms identify and rank candidate relationships.
- A candidate CANNOT be presented as an AI-supported match unless it passes
  task-specific AI context verification (`TaskIdentifier.NEED_MATCHING_VERIFICATION`)
  through `UnifiedAIGateway`, passes strict structured-output validation, satisfies
  all deterministic hard exclusions, passes privacy/authorization boundaries,
  is non-stale, and preserves mandatory human review.
- Provider unavailability, quota exhaustion, cooldown, timeout, malformed output,
  or mock bypass in staging/production must NEVER produce an AI-supported match.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    ContextVerificationStatus,
    DataClassification,
    EvidenceStrength,
    MatchEligibilityState,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    MatchingCandidateSummary,
    MatchingVerificationInput,
    MatchingVerificationOutput,
)
from app.core.config import Settings, get_settings
from app.needs_officer.enums import (
    FieldSubmissionStatus,
    SimilarityDecisionState,
)
from app.needs_officer.matching import SimilarityEvaluation, evaluate_submission_pair
from app.needs_officer.models import FieldSubmission, SubmissionSimilarityMatch

logger = logging.getLogger("unitecare.needs_officer.matching_verification")

MATCHING_VERIFICATION_SCHEMA_VERSION = "phase3.v1"

_INACTIVE_SUBMISSION_STATUSES: frozenset[str] = frozenset(
    {
        FieldSubmissionStatus.REJECTED.value,
        FieldSubmissionStatus.PROCESSED.value,
        FieldSubmissionStatus.DUPLICATE_LINKED.value,
    }
)

_PRIVACY_RESTRICTED_MARKERS_RE = re.compile(
    r"\b(?:aadhaar|aadhar|passport\s+no|pan\s+number|medical\s+record\s+number|hiv\s+positive|confidential\s+patient\s+id|restricted\s+identity)\b",
    re.IGNORECASE,
)

_RESOURCE_CUE_RE = re.compile(
    r"\b(?:\d+\s*(?:kits?|packs?|bags?|liters?|litres?|kg|boxes?|tents?|tarpaulins?|blankets?|bottles?|cylinders?|doses?|vials?|units?)|"
    r"insulin|oxygen|tarpaulin|blanket|drinking\s+water|ration|rice|dal|medicine|ambulance|wheelchair|books?|uniforms?|formula|mosquito\s+nets?)\b",
    re.IGNORECASE,
)

_SCORE_PARROT_RE = re.compile(
    r"^(?:the\s+)?(?:deterministic|algorithm|similarity)\s+score\s+(?:is\s+)?(?:high|strong|\d(?:\.\d+)?).*$",
    re.IGNORECASE,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _canonical_pair(
    sub_a: FieldSubmission, sub_b: FieldSubmission
) -> tuple[FieldSubmission, FieldSubmission]:
    return (sub_a, sub_b) if str(sub_a.id) <= str(sub_b.id) else (sub_b, sub_a)


def _extract_resource_signals(text: str) -> list[str]:
    matches = [
        m.group(0).strip().lower() for m in _RESOURCE_CUE_RE.finditer(text or "")
    ]
    return list(dict.fromkeys(matches))[:10]


def _submission_fingerprint_payload(sub: FieldSubmission) -> dict[str, Any]:
    """Capture all verification-relevant non-PII fields for staleness detection."""
    ts = _ensure_utc(sub.submitted_at)
    return {
        "id": str(sub.id),
        "organization_id": str(sub.organization_id),
        "branch_id": str(sub.branch_id) if sub.branch_id else None,
        "status": sub.status,
        "category": sub.category,
        "urgency": sub.urgency,
        "title": (sub.title or "").strip(),
        "description": (sub.description or "").strip(),
        "locality": (sub.locality or "").strip().lower(),
        "pin_code": (sub.pin_code or "").strip(),
        "ward_or_gp": (sub.ward_or_gp or "").strip().lower(),
        "landmark": (sub.landmark or "").strip().lower(),
        "city": (sub.city or "").strip().lower(),
        "district": (sub.district or "").strip().lower(),
        "affected_families_count": sub.affected_families_count,
        "affected_people_count": sub.affected_people_count,
        "additional_feedback": (sub.additional_feedback or "").strip(),
        "duplicate_review_state": sub.duplicate_review_state,
        "duplicate_of_submission_id": (
            str(sub.duplicate_of_submission_id)
            if sub.duplicate_of_submission_id
            else None
        ),
        "linked_need_id": str(sub.linked_need_id) if sub.linked_need_id else None,
        "submitted_hour_utc": ts.strftime("%Y-%m-%dT%H") if ts else None,
    }


def compute_match_context_fingerprint(
    sub_a: FieldSubmission, sub_b: FieldSubmission
) -> str:
    """Compute a deterministic SHA-256 prefix over verification-relevant fields of a pair."""
    first, second = _canonical_pair(sub_a, sub_b)
    payload = {
        "v": MATCHING_VERIFICATION_SCHEMA_VERSION,
        "a": _submission_fingerprint_payload(first),
        "b": _submission_fingerprint_payload(second),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def is_verification_stale(
    match: SubmissionSimilarityMatch,
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    now_utc: datetime | None = None,
    ttl_hours: int = 168,
) -> tuple[bool, str | None]:
    """Return (is_stale, reason) if source context changed or verification TTL expired."""
    if not match.ai_verified_at and not match.ai_context_fingerprint:
        return False, None

    current_fp = compute_match_context_fingerprint(sub_a, sub_b)
    if match.ai_context_fingerprint and match.ai_context_fingerprint != current_fp:
        return True, "source_context_changed"

    verified_at = _ensure_utc(match.ai_verified_at)
    if verified_at is not None:
        now = _ensure_utc(now_utc) or _utcnow()
        if now - verified_at > timedelta(hours=max(1, ttl_hours)):
            return True, "verification_ttl_expired"

    return False, None


def _contains_privacy_restricted_content(sub: FieldSubmission) -> bool:
    combined = " ".join(
        part
        for part in (
            sub.title or "",
            sub.description or "",
            sub.additional_feedback or "",
        )
        if part
    )
    return bool(_PRIVACY_RESTRICTED_MARKERS_RE.search(combined))


def evaluate_deterministic_exclusions(
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    score: float,
    settings: Settings,
    decision_state: str | None = None,
) -> list[str]:
    """Evaluate hard deterministic exclusions that AI verification can NEVER override."""
    exclusions: list[str] = []

    if sub_a.id == sub_b.id:
        exclusions.append("same_submission")
    if sub_a.organization_id != sub_b.organization_id:
        exclusions.append("different_organization")
    if sub_a.status in _INACTIVE_SUBMISSION_STATUSES:
        exclusions.append(f"source_inactive_status:{sub_a.status}")
    if sub_b.status in _INACTIVE_SUBMISSION_STATUSES:
        exclusions.append(f"target_inactive_status:{sub_b.status}")
    if (
        sub_a.branch_id is not None
        and sub_b.branch_id is not None
        and sub_a.branch_id != sub_b.branch_id
    ):
        exclusions.append("conflicting_branch_scope")

    ts_a = _ensure_utc(sub_a.submitted_at)
    ts_b = _ensure_utc(sub_b.submitted_at)
    if ts_a is not None and ts_b is not None:
        delta_days = abs((ts_a - ts_b).total_seconds()) / 86400.0
        if delta_days > float(settings.similarity_time_window_days):
            exclusions.append("time_window_exceeded")

    if score < settings.similarity_possible_threshold:
        exclusions.append("below_deterministic_threshold")

    if decision_state in (
        SimilarityDecisionState.REJECTED.value,
        SimilarityDecisionState.RELATED_BUT_SEPARATE.value,
    ):
        exclusions.append(f"human_excluded:{decision_state}")

    if _contains_privacy_restricted_content(
        sub_a
    ) or _contains_privacy_restricted_content(sub_b):
        exclusions.append("privacy_restricted_candidate")

    return exclusions


def _build_candidate_summary(
    sub: FieldSubmission,
    *,
    score: float,
    signals: list[str],
    conflicts: list[str],
) -> MatchingCandidateSummary:
    """Build strictly anonymized, privacy-minimized candidate context (zero PII)."""
    raw_summary = " | ".join(
        part.strip()
        for part in (
            sub.title or "",
            sub.description or "",
            sub.additional_feedback or "",
        )
        if part and part.strip()
    )
    scrubbed_summary, _ = redact_pii_and_secrets(raw_summary)
    if len(scrubbed_summary) < 3:
        scrubbed_summary = "Operational field need report (minimized summary)."

    missing: list[str] = []
    if not sub.pin_code:
        missing.append("pin_code")
    if not sub.locality:
        missing.append("locality")
    if sub.affected_families_count is None and sub.affected_people_count is None:
        missing.append("affected_quantity")
    if not sub.category or sub.category == "other":
        missing.append("specific_category")

    submitted_utc = _ensure_utc(sub.submitted_at)
    return MatchingCandidateSummary(
        reference_id=f"SUB-{str(sub.id)[:8]}",
        category=sub.category or "other",
        urgency=sub.urgency or "medium",
        locality=sub.locality,
        pin_code=sub.pin_code,
        ward_or_gp=sub.ward_or_gp,
        landmark=sub.landmark,
        city=sub.city,
        district=sub.district,
        branch_scope_ref=f"BR-{str(sub.branch_id)[:8]}" if sub.branch_id else "HQ",
        submission_status=sub.status,
        affected_families_count=sub.affected_families_count,
        affected_people_count=sub.affected_people_count,
        submitted_date_utc=(
            submitted_utc.strftime("%Y-%m-%d") if submitted_utc else None
        ),
        summary_text=scrubbed_summary[:1800],
        resource_signals=_extract_resource_signals(scrubbed_summary),
        missing_fields=missing,
        duplicate_indicator=(
            sub.duplicate_review_state
            if sub.duplicate_review_state != "pending_review"
            else None
        ),
        deterministic_score=round(max(0.0, min(1.0, float(score))), 4),
        deterministic_signals=list(signals[:8]),
        deterministic_conflicts=list(conflicts[:8]),
    )


def build_privacy_safe_matching_input(
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    evaluation: SimilarityEvaluation,
    settings: Settings,
) -> tuple[MatchingVerificationInput, DataClassification]:
    """Build minimized non-PII verification input and classify privacy boundary."""
    del settings
    first, second = _canonical_pair(sub_a, sub_b)
    restricted = _contains_privacy_restricted_content(
        first
    ) or _contains_privacy_restricted_content(second)
    classification = (
        DataClassification.CONFIDENTIAL_PII
        if restricted
        else DataClassification.MINIMIZED_NON_PII
    )

    ts_a = _ensure_utc(first.submitted_at)
    ts_b = _ensure_utc(second.submitted_at)
    delta_days = (
        round(abs((ts_a - ts_b).total_seconds()) / 86400.0, 2)
        if ts_a and ts_b
        else None
    )

    same_branch: bool | None = None
    if first.branch_id is not None and second.branch_id is not None:
        same_branch = first.branch_id == second.branch_id

    payload = MatchingVerificationInput(
        source_candidate=_build_candidate_summary(
            first,
            score=evaluation.score,
            signals=evaluation.explanations,
            conflicts=evaluation.conflicts,
        ),
        target_candidate=_build_candidate_summary(
            second,
            score=evaluation.score,
            signals=evaluation.explanations,
            conflicts=evaluation.conflicts,
        ),
        algorithm_band=evaluation.confidence_band.value,
        same_organization=first.organization_id == second.organization_id,
        same_branch_scope=same_branch,
        time_delta_days=delta_days,
        context_fingerprint=compute_match_context_fingerprint(first, second),
    )
    return payload, classification


def _is_blind_score_parroting(output: MatchingVerificationOutput) -> bool:
    """Detect low-effort AI output that merely echoes the algorithm score without context."""
    explanation = (output.explanation or "").strip()
    has_contextual_support = any(
        f.strip()
        and not _SCORE_PARROT_RE.match(f.strip())
        and "similarity score" not in f.lower()
        for f in output.supporting_factors
    )
    if _SCORE_PARROT_RE.match(explanation) and not has_contextual_support:
        return True
    return bool(
        not has_contextual_support
        and any(
            phrase in explanation.lower()
            for phrase in ("algorithm score", "similarity score", "score is high")
        )
        and len(explanation.split()) <= 14
    )


@dataclass(frozen=True, slots=True)
class MatchEligibilityDecision:
    """Centralized, deterministic policy decision for match presentation."""

    eligibility_state: MatchEligibilityState
    is_ai_supported_match: bool
    presentation_label: str
    human_review_required: bool = True
    is_stale: bool = False
    stale_reason: str | None = None
    blocking_reasons: list[str] = field(default_factory=list)
    validated_output: MatchingVerificationOutput | None = None


def evaluate_match_eligibility(
    *,
    match: SubmissionSimilarityMatch,
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    settings: Settings | None = None,
    now_utc: datetime | None = None,
) -> MatchEligibilityDecision:
    """Centralized deterministic eligibility policy (Sections 6.1–6.3).

    Enforces that NO candidate may be presented as an AI-supported match unless:
    1. Retrieved and ranked above deterministic threshold with zero hard exclusions.
    2. Task-specific AI context verification actually executed (no mock in prod/staging).
    3. Structured output passes strict Pydantic validation.
    4. Status is explicitly `supported` with contextual justification (no blind score parroting).
    5. Verification is non-stale against live source fields and TTL.
    6. Human review remains required.
    """
    cfg = settings or get_settings()

    # 1. Human decisions are authoritative over AI suggestions
    if match.decision_state in (
        SimilarityDecisionState.CONFIRMED_SAME_NEED.value,
        SimilarityDecisionState.CONFIRMED_DUPLICATE.value,
    ):
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.HUMAN_CONFIRMED,
            is_ai_supported_match=False,
            presentation_label="Human-Confirmed Match",
            human_review_required=False,
            is_stale=False,
        )

    if match.decision_state in (
        SimilarityDecisionState.REJECTED.value,
        SimilarityDecisionState.RELATED_BUT_SEPARATE.value,
    ):
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.HUMAN_REJECTED,
            is_ai_supported_match=False,
            presentation_label="Human-Rejected / Kept Separate",
            human_review_required=False,
            is_stale=False,
        )

    # 2. Hard deterministic exclusions (AI can NEVER override)
    exclusions = evaluate_deterministic_exclusions(
        sub_a,
        sub_b,
        score=match.similarity_score,
        settings=cfg,
        decision_state=match.decision_state,
    )
    if exclusions:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_UNSUPPORTED,
            is_ai_supported_match=False,
            presentation_label="Ineligible Candidate (Deterministic Exclusion)",
            human_review_required=True,
            blocking_reasons=exclusions,
        )

    # 3. Check staleness against live source data and TTL
    stale, stale_reason = is_verification_stale(
        match,
        sub_a,
        sub_b,
        now_utc=now_utc,
        ttl_hours=cfg.ai_matching_verification_ttl_hours,
    )
    if stale:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.STALE,
            is_ai_supported_match=False,
            presentation_label="Stale Verification — Unverified Candidate",
            human_review_required=True,
            is_stale=True,
            stale_reason=stale_reason,
            blocking_reasons=[stale_reason or "stale_verification"],
        )

    # 4. No AI verification record -> unverified deterministic candidate
    raw_result = match.ai_verification_result
    provenance = match.ai_verification_provenance or {}
    if match.ai_verification_status == "pending":
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_PENDING,
            is_ai_supported_match=False,
            presentation_label="Verification Pending — Unverified Candidate",
            human_review_required=True,
            blocking_reasons=["verification_pending"],
        )

    if match.ai_verification_status == "unavailable" or raw_result is None:
        if match.ai_verification_status == "unavailable":
            return MatchEligibilityDecision(
                eligibility_state=MatchEligibilityState.VERIFICATION_UNAVAILABLE,
                is_ai_supported_match=False,
                presentation_label="Verification Unavailable — Unverified Candidate",
                human_review_required=True,
                blocking_reasons=[
                    str(provenance.get("error_category") or "verification_unavailable")
                ],
            )
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.CANDIDATE_RANKED,
            is_ai_supported_match=False,
            presentation_label="Unverified Candidate (Deterministic)",
            human_review_required=True,
            blocking_reasons=["not_yet_verified"],
        )

    # 5. Forbid mock provider provenance from authorizing matches in staging/production
    if bool(provenance.get("is_mock")) and (cfg.is_production or cfg.is_staging):
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_UNAVAILABLE,
            is_ai_supported_match=False,
            presentation_label="Verification Unavailable — Unverified Candidate",
            human_review_required=True,
            blocking_reasons=[AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value],
        )

    # 6. Validate structured output strictly
    try:
        parsed = MatchingVerificationOutput.model_validate(raw_result)
    except ValidationError:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_UNAVAILABLE,
            is_ai_supported_match=False,
            presentation_label="Verification Unavailable — Unverified Candidate",
            human_review_required=True,
            blocking_reasons=[AIErrorCategory.OUTPUT_VALIDATION_ERROR.value],
        )

    # 7. Map non-supported AI verdicts explicitly
    if parsed.verification_status == ContextVerificationStatus.UNSUPPORTED:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_UNSUPPORTED,
            is_ai_supported_match=False,
            presentation_label="AI Verification Unsupported — Review Carefully",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_unsupported"],
        )
    if parsed.verification_status == ContextVerificationStatus.INSUFFICIENT_CONTEXT:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_INSUFFICIENT,
            is_ai_supported_match=False,
            presentation_label="Insufficient Context — Unverified Candidate",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_insufficient_context"],
        )
    if parsed.verification_status == ContextVerificationStatus.CONFLICTING_CONTEXT:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_CONFLICTING,
            is_ai_supported_match=False,
            presentation_label="Conflicting Context Detected — Human Review Required",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_conflicting_context"],
        )
    if parsed.verification_status == ContextVerificationStatus.NEEDS_HUMAN_REVIEW:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.HUMAN_REVIEW_REQUIRED,
            is_ai_supported_match=False,
            presentation_label="Human Review Required — Unverified Candidate",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_needs_human_review"],
        )

    # 8. Strict checks even when AI claimed `supported`
    downgrade_reasons: list[str] = []
    if not parsed.is_presentable_as_ai_supported_match():
        downgrade_reasons.append("failed_supported_output_contract")
    if _is_blind_score_parroting(parsed):
        downgrade_reasons.append("blind_score_parroting_rejected")
    if parsed.conflicting_signals and (
        parsed.evidence_strength
        in (EvidenceStrength.WEAK, EvidenceStrength.INSUFFICIENT)
        or (parsed.resource_compatibility or "").lower() == "incompatible"
        or (parsed.location_time_compatibility or "").lower() == "incompatible"
    ):
        downgrade_reasons.append("unresolved_conflicting_signals")

    if downgrade_reasons:
        return MatchEligibilityDecision(
            eligibility_state=MatchEligibilityState.VERIFICATION_CONFLICTING
            if "unresolved_conflicting_signals" in downgrade_reasons
            else MatchEligibilityState.HUMAN_REVIEW_REQUIRED,
            is_ai_supported_match=False,
            presentation_label="Human Review Required — Verification Not Authoritative",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=downgrade_reasons,
        )

    return MatchEligibilityDecision(
        eligibility_state=MatchEligibilityState.VERIFICATION_SUPPORTED,
        is_ai_supported_match=True,
        presentation_label="AI-Supported Candidate (Human Review Required)",
        human_review_required=True,
        is_stale=False,
        validated_output=parsed,
    )


def verify_candidate_match(
    session: Session,
    match: SubmissionSimilarityMatch,
    sub_a: FieldSubmission,
    sub_b: FieldSubmission,
    *,
    evaluation: SimilarityEvaluation | None = None,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    user_ai_assist_enabled: bool | None = None,
    correlation_id: str | None = None,
) -> MatchEligibilityDecision:
    """Execute task-specific AI context verification via UnifiedAIGateway and persist provenance.

    Never modifies authoritative `FieldSubmission` fields and never auto-confirms a match.
    """
    cfg = settings or get_settings()
    first, second = _canonical_pair(sub_a, sub_b)
    fingerprint = compute_match_context_fingerprint(first, second)
    now = _utcnow()

    # 1. Deterministic hard exclusions short-circuit before any AI call
    exclusions = evaluate_deterministic_exclusions(
        first,
        second,
        score=match.similarity_score,
        settings=cfg,
        decision_state=match.decision_state,
    )
    if exclusions:
        match.ai_verification_status = ContextVerificationStatus.UNSUPPORTED.value
        match.match_eligibility_state = (
            MatchEligibilityState.HUMAN_REJECTED.value
            if any(e.startswith("human_excluded:") for e in exclusions)
            else MatchEligibilityState.VERIFICATION_UNSUPPORTED.value
        )
        match.ai_context_fingerprint = fingerprint
        match.ai_verified_at = now
        match.ai_verification_result = None
        match.ai_verification_provenance = {
            "schema_version": MATCHING_VERIFICATION_SCHEMA_VERSION,
            "task_id": TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            "verified_at": now.isoformat(),
            "context_fingerprint": fingerprint,
            "deterministic_exclusions": exclusions,
            "gateway_called": False,
        }
        session.flush()
        return evaluate_match_eligibility(
            match=match, sub_a=first, sub_b=second, settings=cfg, now_utc=now
        )

    # 2. Feature flags & global kill switch (disabled by default in production)
    if not cfg.ai_enabled or not cfg.ai_matching_verification_enabled:
        match.ai_verification_status = None
        match.match_eligibility_state = MatchEligibilityState.CANDIDATE_RANKED.value
        match.ai_verification_result = None
        match.ai_verification_provenance = {
            "schema_version": MATCHING_VERIFICATION_SCHEMA_VERSION,
            "task_id": TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            "checked_at": now.isoformat(),
            "context_fingerprint": fingerprint,
            "error_category": AIErrorCategory.AI_DISABLED.value,
            "gateway_called": False,
        }
        session.flush()
        return evaluate_match_eligibility(
            match=match, sub_a=first, sub_b=second, settings=cfg, now_utc=now
        )

    # 3. Prepare privacy-safe minimized context
    eval_obj = evaluation or evaluate_submission_pair(first, second, settings=cfg)
    verification_input, classification = build_privacy_safe_matching_input(
        first, second, evaluation=eval_obj, settings=cfg
    )

    # 4. Invoke UnifiedAIGateway (never direct provider calls)
    gw = resolve_ai_gateway(settings=cfg, db=session, gateway=gateway)
    response = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            payload=verification_input.model_dump(mode="json"),
            data_classification=classification,
            user_ai_assist_enabled=user_ai_assist_enabled,
            organization_id=match.organization_id,
            correlation_id=correlation_id or f"match-{str(match.id)[:8]}",
        )
    )

    if not response.success or not response.structured_output:
        match.ai_verification_status = "unavailable"
        match.match_eligibility_state = (
            MatchEligibilityState.VERIFICATION_UNAVAILABLE.value
        )
        match.ai_context_fingerprint = fingerprint
        match.ai_verified_at = now
        match.ai_verification_result = None
        match.ai_verification_provenance = {
            "schema_version": MATCHING_VERIFICATION_SCHEMA_VERSION,
            "gateway": "unitecare_unified_ai_gateway",
            "request_id": response.request_id,
            "task_id": TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            "provider_id": response.provider_id.value if response.provider_id else None,
            "model_id": response.model_id,
            "verified_at": now.isoformat(),
            "context_fingerprint": fingerprint,
            "error_category": (
                response.error_category.value
                if response.error_category
                else AIErrorCategory.TRANSIENT_ERROR.value
            ),
            "fallback_to_manual": True,
            "is_mock": bool((response.provenance or {}).get("is_mock", False)),
            "deterministic_score": match.similarity_score,
            "deterministic_band": match.confidence_band,
            "gateway_called": True,
        }
        session.flush()
        return evaluate_match_eligibility(
            match=match, sub_a=first, sub_b=second, settings=cfg, now_utc=now
        )

    # 5. Validate structured output & persist sanitized provenance
    try:
        validated = MatchingVerificationOutput.model_validate(
            response.structured_output
        )
        serialized_output = validated.model_dump(mode="json")
        raw_status = validated.verification_status.value
    except ValidationError:
        match.ai_verification_status = "unavailable"
        match.match_eligibility_state = (
            MatchEligibilityState.VERIFICATION_UNAVAILABLE.value
        )
        match.ai_context_fingerprint = fingerprint
        match.ai_verified_at = now
        match.ai_verification_result = None
        match.ai_verification_provenance = {
            "schema_version": MATCHING_VERIFICATION_SCHEMA_VERSION,
            "gateway": "unitecare_unified_ai_gateway",
            "request_id": response.request_id,
            "task_id": TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
            "provider_id": response.provider_id.value if response.provider_id else None,
            "model_id": response.model_id,
            "verified_at": now.isoformat(),
            "context_fingerprint": fingerprint,
            "error_category": AIErrorCategory.OUTPUT_VALIDATION_ERROR.value,
            "is_mock": bool((response.provenance or {}).get("is_mock", False)),
            "gateway_called": True,
        }
        session.flush()
        return evaluate_match_eligibility(
            match=match, sub_a=first, sub_b=second, settings=cfg, now_utc=now
        )

    match.ai_verification_status = raw_status
    match.ai_context_fingerprint = fingerprint
    match.ai_verified_at = now
    match.ai_verification_result = serialized_output
    match.ai_verification_provenance = {
        "schema_version": MATCHING_VERIFICATION_SCHEMA_VERSION,
        "gateway": "unitecare_unified_ai_gateway",
        "phase": "phase_3",
        "request_id": response.request_id,
        "task_id": TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
        "provider_id": response.provider_id.value if response.provider_id else None,
        "model_id": response.model_id,
        "is_mock": bool((response.provenance or {}).get("is_mock", False)),
        "fallback_used": response.fallback_used,
        "verified_at": now.isoformat(),
        "context_fingerprint": fingerprint,
        "data_classification": classification.value,
        "redacted_fields_count": len(response.redacted_fields),
        "deterministic_score": match.similarity_score,
        "deterministic_band": match.confidence_band,
        "gateway_called": True,
    }

    decision = evaluate_match_eligibility(
        match=match, sub_a=first, sub_b=second, settings=cfg, now_utc=now
    )
    match.match_eligibility_state = decision.eligibility_state.value
    session.flush()
    return decision


def invalidate_stale_matches_for_submission(
    session: Session, submission_id: UUID
) -> int:
    """Mark existing AI-verified matches involving `submission_id` as STALE upon source mutation."""
    rows = list(
        session.scalars(
            select(SubmissionSimilarityMatch).where(
                or_(
                    SubmissionSimilarityMatch.source_submission_id == submission_id,
                    SubmissionSimilarityMatch.target_submission_id == submission_id,
                )
            )
        ).all()
    )
    invalidated = 0
    for row in rows:
        if row.decision_state in (
            SimilarityDecisionState.CONFIRMED_SAME_NEED.value,
            SimilarityDecisionState.CONFIRMED_DUPLICATE.value,
            SimilarityDecisionState.REJECTED.value,
            SimilarityDecisionState.RELATED_BUT_SEPARATE.value,
        ):
            continue
        if (
            row.ai_verified_at is not None
            or row.ai_verification_result is not None
            or row.match_eligibility_state
            == MatchEligibilityState.VERIFICATION_SUPPORTED.value
        ):
            row.match_eligibility_state = MatchEligibilityState.STALE.value
            invalidated += 1
    if invalidated:
        session.flush()
    return invalidated
