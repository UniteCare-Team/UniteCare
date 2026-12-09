"""Phase 4 Need Clustering AI Group Context Verification & Cluster Eligibility Policy.

Core UniteCare Rule:
- Deterministic algorithms may discover and rank candidate need clusters (`AssessmentGroup`).
- A candidate cluster CANNOT be presented as an AI-supported group unless it passes
  task-specific AI group context verification (`TaskIdentifier.NEED_CLUSTERING_VERIFICATION`)
  through `UnifiedAIGateway`, passes strict structured-output validation, satisfies
  group-level (not merely pairwise) consistency checks, satisfies all deterministic hard
  exclusions, passes privacy and authorization boundaries, is non-stale, and preserves
  mandatory human review before any consequential action.
- Provider unavailability, quota exhaustion, cooldown, timeout, malformed output,
  or mock bypass in staging/production must NEVER produce an AI-supported cluster.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ClusterEligibilityState,
    ContextVerificationStatus,
    DataClassification,
    EvidenceStrength,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    ClusteringVerificationInput,
    ClusteringVerificationOutput,
    MatchingCandidateSummary,
)
from app.core.config import Settings, get_settings
from app.needs_officer.enums import (
    GroupSubmissionRelation,
    SimilarityDecisionState,
)
from app.needs_officer.matching_verification import (
    _INACTIVE_SUBMISSION_STATUSES,
    _build_candidate_summary,
    _contains_privacy_restricted_content,
    _ensure_utc,
    _extract_resource_signals,
    _submission_fingerprint_payload,
    _utcnow,
)
from app.needs_officer.models import (
    AssessmentGroup,
    AssessmentGroupSubmission,
    FieldSubmission,
    SubmissionSimilarityMatch,
)

logger = logging.getLogger("unitecare.needs_officer.clustering_verification")

CLUSTERING_VERIFICATION_SCHEMA_VERSION = "phase4.v1"

_EXCLUDED_LINK_RELATIONS: frozenset[str] = frozenset(
    {
        GroupSubmissionRelation.DUPLICATE.value,
        GroupSubmissionRelation.KEPT_SEPARATE.value,
    }
)

_CLUSTER_PARROT_RE = re.compile(
    r"^(?:the\s+)?(?:deterministic|algorithm|similarity|cluster)\s+(?:score|similarity|signals?)\s+"
    r"(?:is|are)\s+(?:high|strong|\d(?:\.\d+)?).*$|"
    r"^(?:same\s+(?:category|locality|city|pin)\s*(?:so|therefore|thus)\s*(?:supported|compatible|valid)\.?)$",
    re.IGNORECASE,
)

_UNIT_FAMILY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "mass",
        re.compile(
            r"\b\d+\s*(?:kg|kilograms?|grams?|g|quintals?|tonnes?)\b", re.IGNORECASE
        ),
    ),
    ("volume", re.compile(r"\b\d+\s*(?:liters?|litres?|ml|bottles?)\b", re.IGNORECASE)),
    (
        "medical_doses",
        re.compile(
            r"\b\d+\s*(?:doses?|vials?|tablets?|capsules?|cylinders?|injections?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "shelter_items",
        re.compile(
            r"\b\d+\s*(?:tents?|tarpaulins?|blankets?|mats?|nets?)\b", re.IGNORECASE
        ),
    ),
    (
        "kits_packs",
        re.compile(
            r"\b\d+\s*(?:kits?|packs?|packets?|bags?|boxes?|rations?)\b", re.IGNORECASE
        ),
    ),
)


def _active_member_links(
    links: list[AssessmentGroupSubmission],
) -> list[AssessmentGroupSubmission]:
    return [
        lnk
        for lnk in links
        if lnk.submission is not None
        and lnk.relation_type not in _EXCLUDED_LINK_RELATIONS
    ]


def _load_group_pair_matches(
    session: Session,
    submission_ids: list[UUID],
) -> list[SubmissionSimilarityMatch]:
    if len(submission_ids) < 2:
        return []
    return list(
        session.scalars(
            select(SubmissionSimilarityMatch).where(
                SubmissionSimilarityMatch.source_submission_id.in_(submission_ids),
                SubmissionSimilarityMatch.target_submission_id.in_(submission_ids),
            )
        ).all()
    )


def compute_cluster_context_fingerprint(
    group: AssessmentGroup,
    links: list[AssessmentGroupSubmission],
) -> str:
    """Compute a deterministic SHA-256 prefix over group metadata, version, and all member payloads."""
    member_entries = []
    for lnk in sorted(links, key=lambda item: str(item.submission_id)):
        if lnk.submission is None:
            continue
        member_entries.append(
            {
                "relation_type": lnk.relation_type,
                "submission": _submission_fingerprint_payload(lnk.submission),
            }
        )
    payload = {
        "v": CLUSTERING_VERIFICATION_SCHEMA_VERSION,
        "group_id": str(group.id),
        "organization_id": str(group.organization_id),
        "branch_id": str(group.branch_id) if group.branch_id else None,
        "cluster_version": int(group.cluster_version or 1),
        "members": member_entries,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def is_cluster_verification_stale(
    group: AssessmentGroup,
    links: list[AssessmentGroupSubmission],
    *,
    now_utc: datetime | None = None,
    ttl_hours: int = 168,
) -> tuple[bool, str | None]:
    """Return (is_stale, reason) if membership/source records changed or verification TTL expired."""
    if not group.ai_verified_at and not group.ai_context_fingerprint:
        return False, None

    current_fp = compute_cluster_context_fingerprint(group, links)
    if group.ai_context_fingerprint and group.ai_context_fingerprint != current_fp:
        return True, "source_context_or_membership_changed"

    verified_at = _ensure_utc(group.ai_verified_at)
    if verified_at is not None:
        now = _ensure_utc(now_utc) or _utcnow()
        if now - verified_at > timedelta(hours=max(1, ttl_hours)):
            return True, "verification_ttl_expired"

    return False, None


def evaluate_cluster_deterministic_exclusions(
    group: AssessmentGroup,
    links: list[AssessmentGroupSubmission],
    *,
    settings: Settings,
    pair_matches: list[SubmissionSimilarityMatch] | None = None,
) -> list[str]:
    """Evaluate hard deterministic cluster exclusions that AI verification can NEVER override."""
    exclusions: list[str] = []

    if group.human_review_decision == "rejected":
        exclusions.append("human_rejected_cluster")

    active_links = _active_member_links(links)
    active_subs: list[FieldSubmission] = [
        lnk.submission for lnk in active_links if lnk.submission is not None
    ]

    if len(active_subs) < 2:
        exclusions.append("insufficient_active_members")
        return exclusions

    if len(active_subs) > settings.ai_cluster_max_members:
        exclusions.append("cluster_exceeds_max_members")

    # Organization, status, duplicate, and privacy-restricted checks on every member
    distinct_branches: set[UUID] = set()
    if group.branch_id is not None:
        distinct_branches.add(group.branch_id)

    distinct_specific_categories: set[str] = set()
    timestamps: list[datetime] = []

    for sub in active_subs:
        if sub.organization_id != group.organization_id:
            exclusions.append("different_organization")
        if sub.status in _INACTIVE_SUBMISSION_STATUSES:
            exclusions.append(f"inactive_member_status:{sub.status}")
        if (
            sub.duplicate_of_submission_id is not None
            or sub.duplicate_review_state == "merged"
        ):
            exclusions.append("duplicate_member_in_active_cluster")
        if _contains_privacy_restricted_content(sub):
            exclusions.append("privacy_restricted_member")
        if sub.branch_id is not None:
            distinct_branches.add(sub.branch_id)
        if sub.category and sub.category != "other":
            distinct_specific_categories.add(sub.category)
        ts = _ensure_utc(sub.submitted_at)
        if ts is not None:
            timestamps.append(ts)

    if len(distinct_branches) > 1:
        exclusions.append("conflicting_branch_scope")

    if len(distinct_specific_categories) > 1:
        exclusions.append("incompatible_resource_categories")

    if len(timestamps) >= 2:
        span_days = (max(timestamps) - min(timestamps)).total_seconds() / 86400.0
        if span_days > float(settings.similarity_time_window_days):
            exclusions.append("time_window_exceeded")

    # Respect prior human pair exclusions — never override a human rejection inside a cluster
    if pair_matches:
        active_id_set = {sub.id for sub in active_subs}
        for match in pair_matches:
            if (
                match.source_submission_id in active_id_set
                and match.target_submission_id in active_id_set
                and match.decision_state
                in (
                    SimilarityDecisionState.REJECTED.value,
                    SimilarityDecisionState.RELATED_BUT_SEPARATE.value,
                )
            ):
                exclusions.append(f"human_excluded_member_pair:{match.decision_state}")
                break

    return list(dict.fromkeys(exclusions))


def _detect_group_deterministic_conflicts(
    active_subs: list[FieldSubmission],
) -> list[str]:
    """Detect group-level contextual signals and potential conflicts for AI inspection."""
    conflicts: list[str] = []

    cities = {
        (sub.city or "").strip().lower()
        for sub in active_subs
        if (sub.city or "").strip()
    }
    if len(cities) > 1:
        conflicts.append(f"Multiple cities in cluster ({len(cities)} distinct cities)")

    pins = {
        (sub.pin_code or "").strip()
        for sub in active_subs
        if (sub.pin_code or "").strip()
    }
    if len(pins) > 1:
        conflicts.append(f"Multiple PIN codes across members ({len(pins)} distinct)")

    urgencies = {sub.urgency for sub in active_subs if sub.urgency}
    if "critical" in urgencies and "low" in urgencies:
        conflicts.append("Urgency spread spans critical and low across cluster members")

    families_vals = {
        sub.affected_families_count
        for sub in active_subs
        if sub.affected_families_count is not None
    }
    if len(families_vals) > 1:
        conflicts.append(
            f"Reported affected families differ across members: {sorted(families_vals)}"
        )

    people_vals = {
        sub.affected_people_count
        for sub in active_subs
        if sub.affected_people_count is not None
    }
    if len(people_vals) > 1:
        conflicts.append(
            f"Reported affected people differ across members: {sorted(people_vals)}"
        )

    missing_counts = sum(
        1
        for sub in active_subs
        if sub.affected_families_count is None and sub.affected_people_count is None
    )
    if missing_counts > 0:
        conflicts.append(
            f"{missing_counts} member(s) missing affected families/people quantities"
        )

    detected_unit_families: set[str] = set()
    for sub in active_subs:
        combined = f"{sub.title or ''} {sub.description or ''}"
        for family_name, pattern in _UNIT_FAMILY_PATTERNS:
            if pattern.search(combined):
                detected_unit_families.add(family_name)
    if len(detected_unit_families) > 1:
        conflicts.append(
            "Multiple resource measurement unit families detected: "
            + ", ".join(sorted(detected_unit_families))
        )

    return conflicts[:10]


def build_privacy_safe_cluster_input(
    group: AssessmentGroup,
    links: list[AssessmentGroupSubmission],
    *,
    settings: Settings,
) -> ClusteringVerificationInput:
    """Build strictly anonymized, privacy-minimized cluster context (zero PII)."""
    active_links = _active_member_links(links)
    active_subs: list[FieldSubmission] = [
        lnk.submission for lnk in active_links if lnk.submission is not None
    ]
    bounded_subs = active_subs[: settings.ai_cluster_max_members]

    sim_summary = group.similarity_summary or {}
    base_score = float(sim_summary.get("max_similarity_score") or 0.0)
    base_score = max(0.0, min(1.0, base_score))
    raw_signals = [
        redact_pii_and_secrets(str(sig))[0][:200]
        for sig in (sim_summary.get("explanations") or [])[:8]
    ]
    raw_summary_conflicts = [
        redact_pii_and_secrets(str(c))[0][:200]
        for c in (sim_summary.get("conflicts") or [])[:6]
    ]

    group_conflicts = list(
        dict.fromkeys(
            [
                *raw_summary_conflicts,
                *_detect_group_deterministic_conflicts(bounded_subs),
            ]
        )
    )[:10]

    member_summaries: list[MatchingCandidateSummary] = []
    for sub in sorted(bounded_subs, key=lambda s: str(s.id)):
        member_summary = _build_candidate_summary(
            sub,
            score=base_score,
            signals=raw_signals[:4],
            conflicts=group_conflicts[:4],
        )
        # Ensure resource signals reflect this member's own text
        own_cues = _extract_resource_signals(
            f"{sub.title or ''} {sub.description or ''}"
        )
        if own_cues:
            member_summary.resource_signals = own_cues
        member_summaries.append(member_summary)

    timestamps = [
        ts
        for ts in (_ensure_utc(sub.submitted_at) for sub in bounded_subs)
        if ts is not None
    ]
    time_span_days: float | None = None
    if len(timestamps) >= 2:
        time_span_days = round(
            (max(timestamps) - min(timestamps)).total_seconds() / 86400.0, 2
        )

    distinct_branches = {
        bid
        for bid in ([group.branch_id] + [sub.branch_id for sub in bounded_subs])
        if bid is not None
    }
    branch_scope_consistent: bool | None = (
        len(distinct_branches) <= 1 if distinct_branches else None
    )

    return ClusteringVerificationInput(
        cluster_reference_id=f"grp-{str(group.id)[:8]}",
        members=member_summaries,
        algorithm_cluster_signals=raw_signals,
        deterministic_group_conflicts=group_conflicts,
        same_organization=all(
            sub.organization_id == group.organization_id for sub in bounded_subs
        ),
        branch_scope_consistent=branch_scope_consistent,
        time_span_days=time_span_days,
        member_count=len(bounded_subs),
        cluster_version=int(group.cluster_version or 1),
        context_fingerprint=compute_cluster_context_fingerprint(group, links),
    )


def _is_blind_cluster_parroting(output: ClusteringVerificationOutput) -> bool:
    """Reject AI responses that merely repeat deterministic similarity scores or category labels."""
    explanation = (output.explanation or "").strip()
    if len(explanation) < 15:
        return True
    if _CLUSTER_PARROT_RE.match(explanation):
        return True
    if not output.supporting_factors:
        return True
    return bool(
        all(_CLUSTER_PARROT_RE.match(f.strip()) for f in output.supporting_factors)
    )


@dataclass(slots=True)
class ClusterEligibilityDecision:
    """Deterministic centralized decision controlling how a cluster may be presented."""

    eligibility_state: ClusterEligibilityState
    is_ai_supported_cluster: bool
    presentation_label: str
    human_review_required: bool = True
    is_stale: bool = False
    stale_reason: str | None = None
    blocking_reasons: list[str] = field(default_factory=list)
    validated_output: ClusteringVerificationOutput | None = None


def evaluate_cluster_eligibility(
    *,
    group: AssessmentGroup,
    links: list[AssessmentGroupSubmission],
    settings: Settings | None = None,
    now_utc: datetime | None = None,
    pair_matches: list[SubmissionSimilarityMatch] | None = None,
) -> ClusterEligibilityDecision:
    """Centralized, deterministic policy deciding whether a cluster can be shown as AI-supported.

    Enforces ALL mandatory Phase 4 rules:
    - Human confirmation/rejection states remain authoritative.
    - Hard deterministic exclusions cannot be overridden by AI.
    - Group-level consistency is required; pairwise compatibility alone is insufficient.
    - Missing, pending, unavailable, malformed, stale, or staging/prod mock results
      NEVER authorize an AI-supported cluster.
    - Only schema-valid `supported` outputs with substantive evidence, non-conflicting
      group cohesion, and `human_review_required=True` may be surfaced as AI-supported.
    """
    cfg = settings or get_settings()

    # 1. Authoritative human review / finalization decisions
    if group.is_finalized or group.human_review_decision == "confirmed":
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.HUMAN_CONFIRMED,
            is_ai_supported_cluster=False,
            presentation_label=(
                "Human-Confirmed & Finalized Cluster"
                if group.is_finalized
                else "Human-Confirmed Cluster"
            ),
            human_review_required=False,
            is_stale=False,
        )

    if group.human_review_decision == "rejected":
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.HUMAN_REJECTED,
            is_ai_supported_cluster=False,
            presentation_label="Human-Rejected Cluster",
            human_review_required=False,
            is_stale=False,
        )

    # 2. Hard deterministic exclusions (AI can NEVER override)
    exclusions = evaluate_cluster_deterministic_exclusions(
        group,
        links,
        settings=cfg,
        pair_matches=pair_matches,
    )
    if exclusions:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_UNSUPPORTED,
            is_ai_supported_cluster=False,
            presentation_label="Ineligible Candidate Cluster (Deterministic Exclusion)",
            human_review_required=True,
            blocking_reasons=exclusions,
        )

    # 3. Check staleness against live membership, source records, and TTL
    stale, stale_reason = is_cluster_verification_stale(
        group,
        links,
        now_utc=now_utc,
        ttl_hours=cfg.ai_cluster_verification_ttl_hours,
    )
    if stale:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.STALE,
            is_ai_supported_cluster=False,
            presentation_label="Stale Verification — Unverified Candidate Cluster",
            human_review_required=True,
            is_stale=True,
            stale_reason=stale_reason,
            blocking_reasons=[stale_reason or "stale_verification"],
        )

    # 4. No AI verification record -> unverified deterministic candidate cluster
    raw_result = group.ai_verification_result
    provenance = group.ai_verification_provenance or {}
    if group.ai_verification_status == "pending":
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_PENDING,
            is_ai_supported_cluster=False,
            presentation_label="Verification Pending — Unverified Candidate Cluster",
            human_review_required=True,
            blocking_reasons=["verification_pending"],
        )

    if group.ai_verification_status == "unavailable" or raw_result is None:
        if group.ai_verification_status == "unavailable":
            return ClusterEligibilityDecision(
                eligibility_state=ClusterEligibilityState.VERIFICATION_UNAVAILABLE,
                is_ai_supported_cluster=False,
                presentation_label="Verification Unavailable — Unverified Candidate Cluster",
                human_review_required=True,
                blocking_reasons=[
                    str(provenance.get("error_category") or "verification_unavailable")
                ],
            )
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.CANDIDATE_CLUSTER,
            is_ai_supported_cluster=False,
            presentation_label="Deterministic Candidate Cluster — Not AI Verified",
            human_review_required=True,
            blocking_reasons=["not_yet_verified"],
        )

    # 5. Forbid mock provider provenance from authorizing clusters in staging/production
    if bool(provenance.get("is_mock")) and (cfg.is_production or cfg.is_staging):
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_UNAVAILABLE,
            is_ai_supported_cluster=False,
            presentation_label="Verification Unavailable — Unverified Candidate Cluster",
            human_review_required=True,
            blocking_reasons=[AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value],
        )

    # 6. Verify task provenance matches dedicated cluster verification task
    prov_task_id = provenance.get("task_id")
    if (
        prov_task_id is not None
        and prov_task_id != TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value
    ):
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_UNAVAILABLE,
            is_ai_supported_cluster=False,
            presentation_label="Verification Unavailable — Unverified Candidate Cluster",
            human_review_required=True,
            blocking_reasons=["invalid_task_provenance"],
        )

    # 7. Validate structured output strictly
    try:
        parsed = ClusteringVerificationOutput.model_validate(raw_result)
    except ValidationError:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_UNAVAILABLE,
            is_ai_supported_cluster=False,
            presentation_label="Verification Unavailable — Unverified Candidate Cluster",
            human_review_required=True,
            blocking_reasons=[AIErrorCategory.OUTPUT_VALIDATION_ERROR.value],
        )

    # 8. Map non-supported AI verdicts explicitly
    if parsed.verification_status == ContextVerificationStatus.UNSUPPORTED:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_UNSUPPORTED,
            is_ai_supported_cluster=False,
            presentation_label="Unsupported Cluster — Human Review Required",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_unsupported"],
        )
    if parsed.verification_status == ContextVerificationStatus.INSUFFICIENT_CONTEXT:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_INSUFFICIENT,
            is_ai_supported_cluster=False,
            presentation_label="Insufficient Context — Unverified Candidate Cluster",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_insufficient_context"],
        )
    if parsed.verification_status == ContextVerificationStatus.CONFLICTING_CONTEXT:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.VERIFICATION_CONFLICTING,
            is_ai_supported_cluster=False,
            presentation_label="Conflicting Context — Human Review Required",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_conflicting_context"],
        )
    if parsed.verification_status == ContextVerificationStatus.NEEDS_HUMAN_REVIEW:
        return ClusterEligibilityDecision(
            eligibility_state=ClusterEligibilityState.HUMAN_REVIEW_REQUIRED,
            is_ai_supported_cluster=False,
            presentation_label="Human Review Required — Unverified Candidate Cluster",
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=["ai_status_needs_human_review"],
        )

    # 9. Strict group-level consistency checks even when AI claimed `supported`
    downgrade_reasons: list[str] = []
    if not parsed.is_presentable_as_ai_supported_cluster():
        downgrade_reasons.append("failed_supported_cluster_contract")
    if _is_blind_cluster_parroting(parsed):
        downgrade_reasons.append("blind_score_parroting_rejected")
    if parsed.conflicting_signals and (
        parsed.evidence_strength
        in (EvidenceStrength.WEAK, EvidenceStrength.INSUFFICIENT)
        or (parsed.resource_compatibility or "").lower() == "incompatible"
        or (parsed.location_time_compatibility or "").lower() == "incompatible"
        or (parsed.group_cohesion_assessment or "").lower()
        in ("too_broad", "contradictory", "mixed", "insufficient")
    ):
        downgrade_reasons.append("unresolved_group_conflicting_signals")

    if downgrade_reasons:
        is_conflict = "unresolved_group_conflicting_signals" in downgrade_reasons or (
            parsed.group_cohesion_assessment or ""
        ).lower() in ("too_broad", "contradictory")
        return ClusterEligibilityDecision(
            eligibility_state=(
                ClusterEligibilityState.VERIFICATION_CONFLICTING
                if is_conflict
                else ClusterEligibilityState.HUMAN_REVIEW_REQUIRED
            ),
            is_ai_supported_cluster=False,
            presentation_label=(
                "Conflicting Context — Human Review Required"
                if is_conflict
                else "Human Review Required — Verification Not Authoritative"
            ),
            human_review_required=True,
            validated_output=parsed,
            blocking_reasons=downgrade_reasons,
        )

    return ClusterEligibilityDecision(
        eligibility_state=ClusterEligibilityState.VERIFICATION_SUPPORTED,
        is_ai_supported_cluster=True,
        presentation_label="AI-Supported Candidate Cluster — Human Review Required",
        human_review_required=True,
        is_stale=False,
        validated_output=parsed,
    )


def verify_candidate_cluster(
    session: Session,
    group: AssessmentGroup,
    *,
    links: list[AssessmentGroupSubmission] | None = None,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    user_ai_assist_enabled: bool | None = None,
    correlation_id: str | None = None,
) -> ClusterEligibilityDecision:
    """Invoke `TaskIdentifier.NEED_CLUSTERING_VERIFICATION` through UnifiedAIGateway safely.

    Updates provenance, structured output, staleness fingerprint, and eligibility state
    on `group`. Never mutates source FieldSubmission records and never produces an
    AI-supported cluster on failure, exclusion, or unavailability.
    """
    cfg = settings or get_settings()
    resolved_links = links if links is not None else list(group.submission_links or [])
    active_ids = [
        lnk.submission.id
        for lnk in _active_member_links(resolved_links)
        if lnk.submission is not None
    ]
    pair_matches = _load_group_pair_matches(session, active_ids)
    fingerprint = compute_cluster_context_fingerprint(group, resolved_links)
    now = _utcnow()
    expires_at = now + timedelta(hours=max(1, cfg.ai_cluster_verification_ttl_hours))

    # 1. Hard deterministic exclusions run BEFORE any AI call (protects privacy & quota)
    exclusions = evaluate_cluster_deterministic_exclusions(
        group,
        resolved_links,
        settings=cfg,
        pair_matches=pair_matches,
    )
    if exclusions:
        group.ai_verification_status = "unavailable"
        group.ai_context_fingerprint = fingerprint
        group.ai_verified_at = now
        group.ai_verification_result = None
        group.ai_verification_provenance = {
            "task_id": TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
            "schema_version": CLUSTERING_VERIFICATION_SCHEMA_VERSION,
            "verified_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "error_category": (
                AIErrorCategory.PRIVACY_POLICY_BLOCKED.value
                if "privacy_restricted_member" in exclusions
                else "deterministic_exclusion"
            ),
            "deterministic_exclusions": exclusions,
            "is_mock": False,
        }
        decision = evaluate_cluster_eligibility(
            group=group,
            links=resolved_links,
            settings=cfg,
            now_utc=now,
            pair_matches=pair_matches,
        )
        group.cluster_eligibility_state = decision.eligibility_state.value
        session.flush()
        return decision

    # 2. Respect explicit Phase 4 feature flags (AI disabled by default)
    if not (cfg.ai_enabled and cfg.ai_cluster_verification_enabled):
        group.ai_verification_status = "unavailable"
        group.ai_context_fingerprint = fingerprint
        group.ai_verified_at = now
        group.ai_verification_result = None
        group.ai_verification_provenance = {
            "task_id": TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
            "schema_version": CLUSTERING_VERIFICATION_SCHEMA_VERSION,
            "verified_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "error_category": AIErrorCategory.AI_DISABLED.value,
            "is_mock": False,
        }
        decision = evaluate_cluster_eligibility(
            group=group,
            links=resolved_links,
            settings=cfg,
            now_utc=now,
            pair_matches=pair_matches,
        )
        group.cluster_eligibility_state = decision.eligibility_state.value
        session.flush()
        return decision

    # 3. Respect user-level AI preference when triggered by an officer
    if user_ai_assist_enabled is False:
        group.ai_verification_status = "unavailable"
        group.ai_context_fingerprint = fingerprint
        group.ai_verified_at = now
        group.ai_verification_result = None
        group.ai_verification_provenance = {
            "task_id": TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
            "schema_version": CLUSTERING_VERIFICATION_SCHEMA_VERSION,
            "verified_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "error_category": AIErrorCategory.USER_PREFERENCE_DISABLED.value,
            "is_mock": False,
        }
        decision = evaluate_cluster_eligibility(
            group=group,
            links=resolved_links,
            settings=cfg,
            now_utc=now,
            pair_matches=pair_matches,
        )
        group.cluster_eligibility_state = decision.eligibility_state.value
        session.flush()
        return decision

    # 4. Prepare strictly privacy-safe context and call UnifiedAIGateway
    verification_input = build_privacy_safe_cluster_input(
        group, resolved_links, settings=cfg
    )
    gw = gateway or resolve_ai_gateway(db=session, settings=cfg)
    ai_request = AIRequest(
        task_id=TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
        payload=verification_input.model_dump(mode="json"),
        data_classification=DataClassification.MINIMIZED_NON_PII,
        correlation_id=correlation_id or f"cluster-verify-{str(group.id)[:8]}",
        user_ai_assist_enabled=user_ai_assist_enabled,
        organization_id=group.organization_id,
    )
    ai_response = gw.execute(ai_request)

    is_mock_provider = bool(
        ai_response.provider_id == AIProviderId.MOCK
        or ai_response.provenance.get("is_mock")
    )
    provenance: dict[str, Any] = {
        "task_id": TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value,
        "schema_version": CLUSTERING_VERIFICATION_SCHEMA_VERSION,
        "gateway_request_id": ai_response.request_id,
        "provider_id": (
            ai_response.provider_id.value if ai_response.provider_id else None
        ),
        "model_id": ai_response.model_id,
        "is_mock": is_mock_provider,
        "fallback_used": bool(ai_response.fallback_used),
        "latency_ms": ai_response.usage.latency_ms,
        "verified_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "error_category": (
            ai_response.error_category.value if ai_response.error_category else None
        ),
    }

    if ai_response.success and isinstance(ai_response.structured_output, dict):
        try:
            validated = ClusteringVerificationOutput.model_validate(
                ai_response.structured_output
            )
            group.ai_verification_status = validated.verification_status.value
            group.ai_verification_result = validated.model_dump(mode="json")
        except ValidationError:
            group.ai_verification_status = "unavailable"
            group.ai_verification_result = None
            provenance["error_category"] = AIErrorCategory.OUTPUT_VALIDATION_ERROR.value
    else:
        group.ai_verification_status = "unavailable"
        group.ai_verification_result = None
        if not provenance["error_category"]:
            provenance["error_category"] = AIErrorCategory.TRANSIENT_ERROR.value

    group.ai_context_fingerprint = fingerprint
    group.ai_verified_at = now
    group.ai_verification_provenance = provenance

    decision = evaluate_cluster_eligibility(
        group=group,
        links=resolved_links,
        settings=cfg,
        now_utc=now,
        pair_matches=pair_matches,
    )
    group.cluster_eligibility_state = decision.eligibility_state.value
    session.flush()
    return decision


def invalidate_cluster_verification(
    group: AssessmentGroup,
    *,
    reason: str = "membership_or_source_changed",
) -> bool:
    """Mark a non-finalized AssessmentGroup's prior AI verification as stale immediately."""
    if group.is_finalized or group.human_review_decision in ("confirmed", "rejected"):
        return False
    if not (
        group.ai_verified_at
        or group.ai_context_fingerprint
        or group.ai_verification_result
    ):
        return False
    group.cluster_eligibility_state = ClusterEligibilityState.STALE.value
    prov = dict(group.ai_verification_provenance or {})
    prov["stale_reason"] = reason
    prov["invalidated_at"] = _utcnow().isoformat()
    group.ai_verification_provenance = prov
    return True


def invalidate_stale_clusters_for_submission(
    session: Session,
    submission_id: UUID,
) -> int:
    """Mark any non-finalized AssessmentGroups containing `submission_id` as stale."""
    group_ids = list(
        session.scalars(
            select(AssessmentGroupSubmission.group_id).where(
                AssessmentGroupSubmission.submission_id == submission_id
            )
        ).all()
    )
    if not group_ids:
        return 0
    groups = list(
        session.scalars(
            select(AssessmentGroup)
            .where(
                AssessmentGroup.id.in_(group_ids),
                AssessmentGroup.is_finalized.is_(False),
                or_(
                    AssessmentGroup.ai_verified_at.is_not(None),
                    AssessmentGroup.ai_context_fingerprint.is_not(None),
                    AssessmentGroup.ai_verification_result.is_not(None),
                ),
            )
            .options(selectinload(AssessmentGroup.submission_links))
        ).all()
    )
    invalidated = 0
    for grp in groups:
        if invalidate_cluster_verification(grp, reason="member_submission_changed"):
            invalidated += 1
    if invalidated:
        session.flush()
    return invalidated
