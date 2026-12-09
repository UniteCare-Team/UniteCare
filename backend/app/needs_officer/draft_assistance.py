"""Phase 5 AI-Assisted Final Need Drafting & Submission Readiness Service.

Core UniteCare Rules:
- Source information -> deterministic synthesis baseline -> optional task-specific
  AI assistance (`TaskIdentifier.NEED_DRAFT_ASSISTANCE`) through `UnifiedAIGateway`
  -> evidence-grounding validation -> mandatory human officer review & editing ->
  explicit human submission.
- AI may improve clarity, structure, and missing/conflict detection ONLY from
  supplied non-PII source evidence. It MUST NOT fabricate quantities, units,
  dates, locations, or claim that a need is verified, approved, or submitted.
- When AI is disabled, unavailable, rate-limited, quota-exhausted, privacy-blocked,
  or returns malformed/ungrounded output, the deterministic baseline remains intact
  so manual officer workflows never break.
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
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    EvidenceStrength,
    NeedDraftReadinessState,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    NeedDraftAssistanceInput,
    NeedDraftAssistanceOutput,
    NeedDraftSourceSummary,
)
from app.core.config import Settings, get_settings
from app.needs.enums import NeedCategory, NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs.schemas import ResourceRequirementSchema
from app.needs_officer.matching_verification import (
    _contains_privacy_restricted_content,
    _ensure_utc,
    _submission_fingerprint_payload,
    _utcnow,
)
from app.needs_officer.models import (
    AssessmentGroup,
    FieldSubmission,
    NeedSourceSubmission,
)

logger = logging.getLogger("unitecare.needs_officer.draft_assistance")

NEED_DRAFT_ASSISTANCE_SCHEMA_VERSION = "phase5.v1"

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")

_READINESS_LABELS: dict[NeedDraftReadinessState, str] = {
    NeedDraftReadinessState.READY_FOR_HUMAN_REVIEW: (
        "Ready for Human Review (Not Verified or Approved)"
    ),
    NeedDraftReadinessState.NEEDS_CLARIFICATION: (
        "Needs Clarification — Missing or Unverified Details"
    ),
    NeedDraftReadinessState.CONFLICTING_SOURCE_INFORMATION: (
        "Conflicting Source Information — Officer Resolution Required"
    ),
    NeedDraftReadinessState.INSUFFICIENT_EVIDENCE: (
        "Insufficient Evidence — Additional Source Details Needed"
    ),
    NeedDraftReadinessState.AI_UNAVAILABLE: (
        "AI Assistance Unavailable — Deterministic Baseline Only"
    ),
    NeedDraftReadinessState.STALE_DRAFT: (
        "Stale Draft — Source Information Changed Since Generation"
    ),
    NeedDraftReadinessState.HUMAN_EDITED: (
        "Human Edited — Pending Explicit Submission Confirmation"
    ),
    NeedDraftReadinessState.HUMAN_SUBMITTED: "Submitted by Human Officer",
}


def get_readiness_label(state: NeedDraftReadinessState | str | None) -> str:
    if state is None:
        return "Manual Draft — Officer Review Required"
    try:
        enum_val = (
            state
            if isinstance(state, NeedDraftReadinessState)
            else NeedDraftReadinessState(str(state))
        )
        return _READINESS_LABELS[enum_val]
    except ValueError:
        return "Draft — Officer Review Required"


def _draft_source_fingerprint_payload(sub: FieldSubmission) -> dict[str, Any]:
    """Capture source fields for draft staleness detection without circular `linked_need_id`."""
    payload = _submission_fingerprint_payload(sub)
    payload.pop("linked_need_id", None)
    return payload


def compute_draft_sources_fingerprint(
    subs: list[FieldSubmission],
    group: AssessmentGroup | None = None,
) -> str:
    """Compute a canonical SHA-256 prefix over all non-PII source records feeding a Need Draft."""
    payload = {
        "v": NEED_DRAFT_ASSISTANCE_SCHEMA_VERSION,
        "group_id": str(group.id) if group else None,
        "group_cluster_version": int(group.cluster_version or 1) if group else None,
        "sources": [
            _draft_source_fingerprint_payload(sub)
            for sub in sorted(subs, key=lambda item: str(item.id))
        ],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def is_draft_ai_context_stale(
    ai_provenance: dict[str, Any] | None,
    subs: list[FieldSubmission],
    group: AssessmentGroup | None = None,
    *,
    now_utc: datetime | None = None,
    ttl_hours: int = 168,
) -> tuple[bool, str | None]:
    """Return (is_stale, reason) if source records changed, were flagged stale, or TTL expired."""
    if not isinstance(ai_provenance, dict) or not ai_provenance:
        return False, None

    if ai_provenance.get("stale") is True:
        return True, str(ai_provenance.get("stale_reason") or "source_context_changed")

    stored_fp = ai_provenance.get("source_context_fingerprint")
    if stored_fp and subs:
        current_fp = compute_draft_sources_fingerprint(subs, group=group)
        if str(stored_fp) != current_fp:
            return True, "source_submissions_changed"

    generated_raw = ai_provenance.get("generated_at")
    if isinstance(generated_raw, str) and generated_raw.strip():
        try:
            gen_dt = _ensure_utc(datetime.fromisoformat(generated_raw))
        except ValueError:
            gen_dt = None
        if gen_dt is not None:
            now = _ensure_utc(now_utc) or _utcnow()
            if now - gen_dt > timedelta(hours=max(1, ttl_hours)):
                return True, "draft_context_ttl_expired"

    return False, None


def build_privacy_safe_draft_input(
    subs: list[FieldSubmission],
    deterministic_baseline: dict[str, Any],
    *,
    deterministic_conflicts: list[str],
    deterministic_missing_fields: list[str],
    group: AssessmentGroup | None = None,
    settings: Settings | None = None,
) -> tuple[NeedDraftAssistanceInput | None, list[str]]:
    """Build strictly privacy-minimized input for `need_draft_assistance` (zero PII).

    Returns `(input_obj, blocking_reasons)`. If any source contains restricted
    identity or confidential medical markers, returns `(None, ["privacy_restricted_source"])`
    before any external AI call is attempted.
    """
    cfg = settings or get_settings()

    for sub in subs:
        if _contains_privacy_restricted_content(sub):
            return None, ["privacy_restricted_source"]

    bounded_subs = sorted(subs, key=lambda item: str(item.id))[:25]
    max_total_chars = max(1000, cfg.ai_need_draft_max_source_chars)
    per_source_budget = max(
        250, min(1800, max_total_chars // max(1, len(bounded_subs)))
    )

    source_summaries: list[NeedDraftSourceSummary] = []
    used_chars = 0
    for sub in bounded_subs:
        raw_title = (sub.title or "Community Need Report").strip()
        clean_title, _ = redact_pii_and_secrets(raw_title)

        raw_parts = [sub.description or ""]
        if sub.additional_feedback:
            raw_parts.append(sub.additional_feedback)
        raw_text = " | ".join(
            part.strip() for part in raw_parts if part and part.strip()
        )
        clean_text, _ = redact_pii_and_secrets(raw_text)
        remaining = max(120, max_total_chars - used_chars)
        bounded_text = (clean_text or clean_title)[: min(per_source_budget, remaining)]
        used_chars += len(bounded_text)

        # Structured non-PII resources only (excludes contact/beneficiary details)
        structured_items: list[dict[str, Any]] = []
        raw_domain = sub.domain_verification_data
        if isinstance(raw_domain, dict):
            for section_key, items_key in (
                ("food_details", "food_items_needed"),
                ("medical_details", "medical_items_needed"),
            ):
                sec = raw_domain.get(section_key)
                if isinstance(sec, dict) and isinstance(sec.get(items_key), list):
                    for item in sec[items_key][:10]:
                        if isinstance(item, dict) and item.get("name"):
                            clean_name, _ = redact_pii_and_secrets(str(item["name"]))
                            structured_items.append(
                                {
                                    "name": clean_name[:120],
                                    "quantity": item.get("quantity"),
                                    "unit": str(item.get("unit") or "")[:40],
                                }
                            )

        ts = _ensure_utc(sub.submitted_at)
        source_summaries.append(
            NeedDraftSourceSummary(
                source_reference_id=f"sub-{str(sub.id)[:8]}",
                category=sub.category or NeedCategory.OTHER.value,
                urgency=sub.urgency or "medium",
                verification_state=sub.verification_state or "unverified",
                duplicate_review_state=sub.duplicate_review_state or "pending_review",
                locality=(sub.locality or "").strip()[:150] or None,
                city=(sub.city or "").strip()[:100] or None,
                district=(sub.district or "").strip()[:100] or None,
                state_province=(sub.state_province or "").strip()[:100] or None,
                pin_code=(sub.pin_code or "").strip()[:16] or None,
                title=clean_title[:200] or "Field Report",
                operational_summary=bounded_text or clean_title[:200] or "Field report",
                affected_families_count=sub.affected_families_count,
                affected_people_count=sub.affected_people_count,
                structured_resources=structured_items,
                submitted_date_utc=ts.strftime("%Y-%m-%d") if ts else None,
            )
        )

    clean_baseline_title, _ = redact_pii_and_secrets(
        str(deterministic_baseline.get("suggested_title") or "")
    )
    clean_baseline_summary, _ = redact_pii_and_secrets(
        str(deterministic_baseline.get("problem_summary") or "")
    )
    sanitized_baseline = {
        "suggested_title": clean_baseline_title[:200],
        "problem_summary": clean_baseline_summary[:2000],
        "category": deterministic_baseline.get("category"),
        "urgency": deterministic_baseline.get("urgency"),
        "locality": deterministic_baseline.get("locality"),
        "city": deterministic_baseline.get("city"),
        "recommended_resources": deterministic_baseline.get("recommended_resources")
        or [],
    }

    fingerprint = compute_draft_sources_fingerprint(subs, group=group)
    draft_ref = (
        f"grp-{str(group.id)[:8]}"
        if group is not None
        else f"sub-{str(bounded_subs[0].id)[:8]}"
    )

    return (
        NeedDraftAssistanceInput(
            draft_reference_id=draft_ref,
            sources=source_summaries,
            deterministic_draft=sanitized_baseline,
            deterministic_conflicts=[
                redact_pii_and_secrets(c)[0][:240] for c in deterministic_conflicts[:10]
            ],
            deterministic_missing_fields=[
                str(m)[:120] for m in deterministic_missing_fields[:12]
            ],
            source_context_fingerprint=fingerprint,
            assessment_group_reference=(
                f"grp-{str(group.id)[:8]}" if group is not None else None
            ),
        ),
        [],
    )


def _collect_supported_numbers(
    subs: list[FieldSubmission],
    baseline_resources: list[ResourceRequirementSchema],
) -> set[float]:
    supported: set[float] = set()
    for sub in subs:
        if sub.affected_families_count is not None:
            supported.add(float(sub.affected_families_count))
        if sub.affected_people_count is not None:
            supported.add(float(sub.affected_people_count))
        for raw_text in (
            sub.title or "",
            sub.description or "",
            sub.additional_feedback or "",
        ):
            for m in _NUMBER_RE.findall(raw_text):
                try:
                    supported.add(float(m))
                except ValueError:
                    pass
    for item in baseline_resources:
        supported.add(float(item.quantity))
    return supported


def _collect_supported_location_tokens(
    subs: list[FieldSubmission],
    group: AssessmentGroup | None,
) -> set[str]:
    tokens: set[str] = set()
    candidates: list[str] = []
    if group is not None:
        candidates.extend(
            [
                group.locality or "",
                group.primary_pin_code or "",
                group.primary_landmark or "",
            ]
        )
    for sub in subs:
        candidates.extend(
            [
                sub.locality or "",
                sub.city or "",
                sub.district or "",
                sub.state_province or "",
                sub.pin_code or "",
                sub.ward_or_gp or "",
                sub.landmark or "",
            ]
        )
    for raw in candidates:
        for tok in re.findall(r"[a-z0-9]+", raw.lower()):
            if len(tok) >= 3:
                tokens.add(tok)
    return tokens


def _collect_supported_dates(subs: list[FieldSubmission]) -> set[str]:
    dates: set[str] = set()
    for sub in subs:
        ts = _ensure_utc(sub.submitted_at)
        if ts is not None:
            dates.add(ts.strftime("%Y-%m-%d"))
        for raw in (
            sub.title or "",
            sub.description or "",
            sub.additional_feedback or "",
        ):
            dates.update(_ISO_DATE_RE.findall(raw))
    return dates


def _map_error_to_availability_state(error_category: AIErrorCategory | None) -> str:
    if error_category == AIErrorCategory.AI_DISABLED:
        return "ai_disabled"
    if error_category == AIErrorCategory.USER_PREFERENCE_DISABLED:
        return "user_preference_disabled"
    if error_category == AIErrorCategory.QUOTA_EXHAUSTED:
        return "quota_exhausted"
    if error_category in (
        AIErrorCategory.PROVIDER_IN_COOLDOWN,
        AIErrorCategory.RATE_LIMITED,
    ):
        return "cooldown_active"
    if error_category == AIErrorCategory.PRIVACY_POLICY_BLOCKED:
        return "privacy_blocked"
    return "ai_unavailable"


@dataclass(slots=True)
class NeedDraftAssistanceResult:
    """Normalized outcome combining deterministic synthesis with optional gateway AI assistance."""

    suggested_title: str
    problem_summary: str
    category: NeedCategory
    locality: str | None
    recommended_resources: list[ResourceRequirementSchema]
    readiness_state: NeedDraftReadinessState
    readiness_label: str
    ai_availability_state: str
    external_ai_used: bool
    human_review_required: bool = True
    missing_information: list[str] = field(default_factory=list)
    ambiguities: list[str] = field(default_factory=list)
    conflicting_evidence: list[str] = field(default_factory=list)
    relevant_time_window: str | None = None
    evidence_strength: str | None = None
    review_warnings: list[str] = field(default_factory=list)
    source_context_fingerprint: str = ""
    provenance_fields: dict[str, Any] = field(default_factory=dict)


def assist_draft_with_gateway(
    session: Session,
    *,
    subs: list[FieldSubmission],
    group: AssessmentGroup | None,
    organization_id: UUID,
    baseline_title: str,
    baseline_summary: str,
    baseline_category: NeedCategory,
    baseline_urgency: str,
    baseline_locality: str | None,
    baseline_city: str,
    baseline_resources: list[ResourceRequirementSchema],
    deterministic_conflicts: list[str],
    deterministic_missing_fields: list[str],
    deterministic_warnings: list[str],
    unverified_source_count: int,
    pending_duplicate_count: int,
    user_ai_assist_enabled: bool,
    previous_generated_at: datetime | None = None,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    correlation_id: str | None = None,
) -> NeedDraftAssistanceResult:
    """Optionally enrich a deterministic Need Draft baseline via UnifiedAIGateway safely.

    Guarantees:
    - Never calls external providers directly; uses `TaskIdentifier.NEED_DRAFT_ASSISTANCE`.
    - Enforces feature flags, user preference, privacy minimization, regeneration cooldown,
      zero-billing policy, staging/production mock rejection, and evidence grounding.
    - Always returns a safe deterministic baseline if AI is disabled, blocked, or unavailable.
    """
    cfg = settings or get_settings()
    now = _utcnow()
    expires_at = now + timedelta(hours=max(1, cfg.ai_need_draft_ttl_hours))
    fingerprint = compute_draft_sources_fingerprint(subs, group=group)

    def _baseline_result(
        *,
        availability_state: str,
        error_category: str | None = None,
        extra_warnings: list[str] | None = None,
        fallback_readiness: NeedDraftReadinessState | None = None,
    ) -> NeedDraftAssistanceResult:
        combined_warnings = list(
            dict.fromkeys([*deterministic_warnings, *(extra_warnings or [])])
        )
        if fallback_readiness is not None:
            readiness = fallback_readiness
        elif availability_state in (
            "ai_unavailable",
            "quota_exhausted",
            "cooldown_active",
            "privacy_blocked",
        ):
            readiness = NeedDraftReadinessState.AI_UNAVAILABLE
        elif deterministic_conflicts:
            readiness = NeedDraftReadinessState.CONFLICTING_SOURCE_INFORMATION
        elif (
            deterministic_missing_fields
            or unverified_source_count > 0
            or pending_duplicate_count > 0
        ):
            readiness = NeedDraftReadinessState.NEEDS_CLARIFICATION
        else:
            readiness = NeedDraftReadinessState.AI_UNAVAILABLE

        return NeedDraftAssistanceResult(
            suggested_title=baseline_title,
            problem_summary=baseline_summary,
            category=baseline_category,
            locality=baseline_locality,
            recommended_resources=list(baseline_resources),
            readiness_state=readiness,
            readiness_label=get_readiness_label(readiness),
            ai_availability_state=availability_state,
            external_ai_used=False,
            human_review_required=True,
            missing_information=list(deterministic_missing_fields),
            ambiguities=[],
            conflicting_evidence=list(deterministic_conflicts),
            relevant_time_window=None,
            evidence_strength=None,
            review_warnings=combined_warnings,
            source_context_fingerprint=fingerprint,
            provenance_fields={
                "task_id": TaskIdentifier.NEED_DRAFT_ASSISTANCE.value,
                "schema_version": NEED_DRAFT_ASSISTANCE_SCHEMA_VERSION,
                "mode": "assistive_local_synthesis",
                "external_ai_used": False,
                "ai_availability_state": availability_state,
                "readiness_state": readiness.value,
                "source_context_fingerprint": fingerprint,
                "generated_at": now.isoformat(),
                "expires_at": expires_at.isoformat(),
                "error_category": error_category,
                "is_mock": False,
                "stale": False,
            },
        )

    # 1. Respect Phase 5 feature flags (AI strictly disabled by default)
    if not (cfg.ai_enabled and cfg.ai_need_draft_assistance_enabled):
        return _baseline_result(
            availability_state="ai_disabled",
            error_category=AIErrorCategory.AI_DISABLED.value,
        )

    # 2. Respect canonical backend user preference (`worker_profiles.ai_assist_enabled`)
    if not user_ai_assist_enabled:
        return _baseline_result(
            availability_state="user_preference_disabled",
            error_category=AIErrorCategory.USER_PREFERENCE_DISABLED.value,
            extra_warnings=[
                "Your account AI assistance preference is OFF; returned deterministic synthesis only."
            ],
        )

    # 3. Enforce regeneration cooldown on rapid repeated calls
    if (
        previous_generated_at is not None
        and cfg.ai_need_draft_regeneration_cooldown_seconds > 0
    ):
        prev_utc = _ensure_utc(previous_generated_at)
        if prev_utc is not None:
            elapsed = (now - prev_utc).total_seconds()
            if 0 <= elapsed < cfg.ai_need_draft_regeneration_cooldown_seconds:
                wait_s = (
                    int(cfg.ai_need_draft_regeneration_cooldown_seconds - elapsed) + 1
                )
                return _baseline_result(
                    availability_state="cooldown_active",
                    error_category=AIErrorCategory.RATE_LIMITED.value,
                    extra_warnings=[
                        f"Draft regeneration cooldown active ({wait_s}s remaining); deterministic baseline preserved."
                    ],
                )

    # 4. Build strictly privacy-safe, length-bounded input
    baseline_dict = {
        "suggested_title": baseline_title,
        "problem_summary": baseline_summary,
        "category": baseline_category.value,
        "urgency": baseline_urgency,
        "locality": baseline_locality,
        "city": baseline_city,
        "recommended_resources": [r.model_dump() for r in baseline_resources],
    }
    draft_input, _privacy_blocks = build_privacy_safe_draft_input(
        subs,
        baseline_dict,
        deterministic_conflicts=deterministic_conflicts,
        deterministic_missing_fields=deterministic_missing_fields,
        group=group,
        settings=cfg,
    )
    if draft_input is None:
        return _baseline_result(
            availability_state="privacy_blocked",
            error_category=AIErrorCategory.PRIVACY_POLICY_BLOCKED.value,
            extra_warnings=[
                "Source submission contains privacy-restricted identity or confidential medical markers; external AI was blocked and deterministic synthesis was used."
            ],
        )

    # 5. Invoke Unified AI Gateway (`TaskIdentifier.NEED_DRAFT_ASSISTANCE`)
    gw = gateway or resolve_ai_gateway(db=session, settings=cfg)
    ai_request = AIRequest(
        task_id=TaskIdentifier.NEED_DRAFT_ASSISTANCE.value,
        payload=draft_input.model_dump(mode="json"),
        data_classification=DataClassification.MINIMIZED_NON_PII,
        correlation_id=correlation_id
        or f"draft-assist-{draft_input.draft_reference_id}",
        user_ai_assist_enabled=user_ai_assist_enabled,
        organization_id=organization_id,
    )
    ai_response = gw.execute(ai_request)

    is_mock_provider = bool(
        ai_response.provider_id == AIProviderId.MOCK
        or ai_response.provenance.get("is_mock")
    )
    if is_mock_provider and (cfg.is_production or cfg.is_staging):
        return _baseline_result(
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value,
            extra_warnings=[
                "Mock provider output is prohibited in staging/production; deterministic baseline used."
            ],
        )

    if not ai_response.success or not isinstance(ai_response.structured_output, dict):
        avail = _map_error_to_availability_state(ai_response.error_category)
        err_cat = (
            ai_response.error_category.value
            if ai_response.error_category
            else AIErrorCategory.TRANSIENT_ERROR.value
        )
        return _baseline_result(
            availability_state=avail,
            error_category=err_cat,
            extra_warnings=[
                f"External AI draft assistance unavailable ({err_cat}); returned deterministic synthesis."
            ],
        )

    # 6. Strict Pydantic structured output validation
    try:
        parsed = NeedDraftAssistanceOutput.model_validate(ai_response.structured_output)
    except ValidationError:
        return _baseline_result(
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR.value,
            extra_warnings=[
                "AI output failed strict schema validation; returned deterministic synthesis."
            ],
        )

    # 7. Reject prohibited authority claims or human-review bypass attempts
    if (
        parsed.human_review_required is not True
        or parsed.has_prohibited_authority_claims()
    ):
        return _baseline_result(
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR.value,
            extra_warnings=[
                "AI output contained prohibited verification/approval claims or attempted to bypass human review; rejected and reverted to deterministic baseline."
            ],
        )

    # 8. Evidence-grounding guards (no fabricated quantities, localities, or dates)
    guard_warnings: list[str] = []
    missing_info = list(
        dict.fromkeys([*deterministic_missing_fields, *parsed.missing_information])
    )
    ambiguities = list(dict.fromkeys(parsed.ambiguities))
    conflicts = list(
        dict.fromkeys([*deterministic_conflicts, *parsed.conflicting_evidence])
    )

    supported_numbers = _collect_supported_numbers(subs, baseline_resources)
    grounded_resources: list[ResourceRequirementSchema] = []
    seen_res: set[tuple[str, str]] = set()
    fabricated_qty_detected = False

    for res_item in parsed.requested_resources:
        clean_name, _ = redact_pii_and_secrets(res_item.name.strip())
        clean_unit = (res_item.unit or "").strip()[:64]
        if res_item.quantity is None:
            missing_info.append(f"Quantity for '{clean_name[:60]}'")
            continue
        if float(res_item.quantity) not in supported_numbers:
            fabricated_qty_detected = True
            guard_warnings.append(
                f"Removed ungrounded AI resource quantity ({res_item.quantity} {clean_unit or 'units'} for '{clean_name[:60]}') not backed by source evidence."
            )
            missing_info.append("required_resources")
            continue
        key = (clean_name.lower(), (clean_unit or "units").lower())
        if key not in seen_res:
            seen_res.add(key)
            grounded_resources.append(
                ResourceRequirementSchema(
                    name=clean_name[:200],
                    quantity=float(res_item.quantity),
                    unit=clean_unit or "units",
                )
            )

    if not grounded_resources:
        grounded_resources = list(baseline_resources)
        if fabricated_qty_detected:
            missing_info.append("required_resources")

    # Locality grounding check
    grounded_locality = baseline_locality
    if parsed.general_locality and parsed.general_locality.strip():
        supported_loc_tokens = _collect_supported_location_tokens(subs, group)
        candidate_tokens = [
            tok
            for tok in re.findall(r"[a-z0-9]+", parsed.general_locality.lower())
            if len(tok) >= 3
        ]
        if candidate_tokens and any(
            tok in supported_loc_tokens for tok in candidate_tokens
        ):
            grounded_locality = redact_pii_and_secrets(parsed.general_locality.strip())[
                0
            ][:200]
        else:
            guard_warnings.append(
                "AI proposed a locality not supported by source submissions; preserved source locality."
            )
            ambiguities.append("Unverified locality mention removed from AI suggestion")

    # Time-window date grounding check
    grounded_time_window: str | None = None
    if parsed.relevant_time_window and parsed.relevant_time_window.strip():
        supported_dates = _collect_supported_dates(subs)
        ai_dates = _ISO_DATE_RE.findall(parsed.relevant_time_window)
        if ai_dates and any(d not in supported_dates for d in ai_dates):
            guard_warnings.append(
                "AI proposed a specific date not found in source reports; cleared time window for human clarification."
            )
            ambiguities.append("Ambiguous or ungrounded target date/time window")
        else:
            grounded_time_window = redact_pii_and_secrets(
                parsed.relevant_time_window.strip()
            )[0][:160]

    # Category validation against canonical NeedCategory enum
    resolved_category = baseline_category
    if parsed.resource_category:
        try:
            resolved_category = NeedCategory(parsed.resource_category.strip().lower())
        except ValueError:
            resolved_category = baseline_category

    # Cap and sanitize generated title & description
    clean_ai_title, _ = redact_pii_and_secrets(parsed.draft_title.strip())
    clean_ai_desc, _ = redact_pii_and_secrets(parsed.need_description.strip())
    max_out = max(500, cfg.ai_need_draft_max_output_chars)
    final_title = (clean_ai_title or baseline_title)[:200]
    final_desc = (clean_ai_desc or baseline_summary)[:max_out]

    missing_info = list(dict.fromkeys(missing_info))
    ambiguities = list(dict.fromkeys(ambiguities))
    conflicts = list(dict.fromkeys(conflicts))

    # 9. Server-authoritative readiness state calculation
    if conflicts:
        readiness_state = NeedDraftReadinessState.CONFLICTING_SOURCE_INFORMATION
    elif (
        parsed.readiness_state == NeedDraftReadinessState.INSUFFICIENT_EVIDENCE
        or parsed.evidence_strength == EvidenceStrength.INSUFFICIENT
    ):
        readiness_state = NeedDraftReadinessState.INSUFFICIENT_EVIDENCE
    elif (
        missing_info
        or ambiguities
        or unverified_source_count > 0
        or pending_duplicate_count > 0
        or parsed.readiness_state == NeedDraftReadinessState.NEEDS_CLARIFICATION
    ):
        readiness_state = NeedDraftReadinessState.NEEDS_CLARIFICATION
    else:
        readiness_state = NeedDraftReadinessState.READY_FOR_HUMAN_REVIEW

    combined_warnings = list(
        dict.fromkeys(
            [*deterministic_warnings, *parsed.review_warnings, *guard_warnings]
        )
    )

    provenance_fields: dict[str, Any] = {
        "task_id": TaskIdentifier.NEED_DRAFT_ASSISTANCE.value,
        "schema_version": NEED_DRAFT_ASSISTANCE_SCHEMA_VERSION,
        "mode": "gateway_ai_assisted_draft",
        "external_ai_used": True,
        "ai_availability_state": "ai_generated",
        "readiness_state": readiness_state.value,
        "gateway_request_id": ai_response.request_id,
        "provider_id": (
            ai_response.provider_id.value if ai_response.provider_id else None
        ),
        "model_id": ai_response.model_id,
        "is_mock": is_mock_provider,
        "fallback_used": bool(ai_response.fallback_used),
        "latency_ms": ai_response.usage.latency_ms,
        "source_context_fingerprint": fingerprint,
        "generated_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "evidence_strength": (
            parsed.evidence_strength.value if parsed.evidence_strength else None
        ),
        "missing_information": missing_info,
        "ambiguities": ambiguities,
        "conflicting_evidence": conflicts,
        "stale": False,
    }

    return NeedDraftAssistanceResult(
        suggested_title=final_title,
        problem_summary=final_desc,
        category=resolved_category,
        locality=grounded_locality,
        recommended_resources=grounded_resources,
        readiness_state=readiness_state,
        readiness_label=get_readiness_label(readiness_state),
        ai_availability_state="ai_generated",
        external_ai_used=True,
        human_review_required=True,
        missing_information=missing_info,
        ambiguities=ambiguities,
        conflicting_evidence=conflicts,
        relevant_time_window=grounded_time_window,
        evidence_strength=(
            parsed.evidence_strength.value if parsed.evidence_strength else None
        ),
        review_warnings=combined_warnings,
        source_context_fingerprint=fingerprint,
        provenance_fields=provenance_fields,
    )


def evaluate_persisted_draft_readiness(
    need: CommunityNeed,
    source_subs: list[FieldSubmission],
    group: AssessmentGroup | None = None,
    *,
    settings: Settings | None = None,
    now_utc: datetime | None = None,
) -> tuple[str | None, bool, str | None]:
    """Compute live `(draft_readiness_state, is_stale, stale_reason)` for a persisted Need Draft."""
    cfg = settings or get_settings()

    if need.workflow_status != NeedWorkflowStatus.DRAFT.value:
        return NeedDraftReadinessState.HUMAN_SUBMITTED.value, False, None

    prov = need.ai_provenance if isinstance(need.ai_provenance, dict) else None
    if not prov:
        return None, False, None

    stale, stale_reason = is_draft_ai_context_stale(
        prov,
        source_subs,
        group=group,
        now_utc=now_utc,
        ttl_hours=cfg.ai_need_draft_ttl_hours,
    )
    if stale:
        return NeedDraftReadinessState.STALE_DRAFT.value, True, stale_reason

    if prov.get("human_edited") is True:
        return NeedDraftReadinessState.HUMAN_EDITED.value, False, None

    stored_state = prov.get("readiness_state")
    if isinstance(stored_state, str) and stored_state.strip():
        return stored_state, False, None

    return None, False, None


def invalidate_stale_drafts_for_submission(
    session: Session,
    submission_id: UUID,
) -> int:
    """Proactively mark AI-assisted drafts linked to a modified FieldSubmission as stale."""
    need_ids = list(
        session.scalars(
            select(NeedSourceSubmission.need_id).where(
                NeedSourceSubmission.submission_id == submission_id
            )
        ).all()
    )
    if not need_ids:
        return 0
    drafts = list(
        session.scalars(
            select(CommunityNeed).where(
                CommunityNeed.id.in_(need_ids),
                CommunityNeed.workflow_status == NeedWorkflowStatus.DRAFT.value,
                CommunityNeed.ai_provenance.is_not(None),
            )
        ).all()
    )
    invalidated = 0
    now_iso = _utcnow().isoformat()
    for draft in drafts:
        prov = dict(draft.ai_provenance or {})
        prov["stale"] = True
        prov["stale_reason"] = "source_submission_corrected"
        prov["invalidated_at"] = now_iso
        prov["readiness_state"] = NeedDraftReadinessState.STALE_DRAFT.value
        draft.ai_provenance = prov
        invalidated += 1
    if invalidated:
        session.flush()
    return invalidated
