"""Phase 7 Inventory Assistance & Task-Specific Catalog-Grounded Recommendations.

Core UniteCare Rules:
- Every recommendation is grounded strictly in the verified item & kit catalog
  (`backend/app/needs_officer/catalog.py`). Unknown, inactive, or unverified
  catalog entries are rejected deterministically.
- AI NEVER fabricates or infers authoritative stock balances, warehouse quantities,
  expiry dates, batch numbers, prices, or guaranteed availability.
- `catalog_verified` and `stock_verified` are kept strictly separate. Because
  UniteCare does not currently maintain a live warehouse stock ledger,
  `stock_verified` is always `False`, and any Need-level commitment data is
  explicitly labeled as a non-live snapshot.
- All AI reasoning routes exclusively through `UnifiedAIGateway`
  (`TaskIdentifier.INVENTORY_ASSISTANCE`) after strict privacy minimization.
- Recommendations are advisory only and NEVER reserve, transfer, dispatch,
  consume, or adjust stock or finalize/approve Needs.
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
    InventoryAssistanceState,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    CatalogCandidateItemSummary,
    InventoryAssistanceInput,
    InventoryAssistanceOutput,
    InventoryCommitmentSnapshotItem,
    InventoryIncompatibleEntry,
    InventoryRecommendedEntry,
)
from app.core.config import Settings, get_settings
from app.needs.enums import NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs_officer.catalog import (
    RESOURCE_CATALOG_VERSION,
    RESOURCE_ITEM_CATALOG_DEFINITIONS,
    RESOURCE_KIT_CATALOG_DEFINITIONS,
    ResourceItemDefinition,
    ResourceKitDefinition,
    compute_resource_catalog_fingerprint,
    filter_candidate_catalog_for_context,
    get_verified_resource_catalog,
)
from app.needs_officer.matching_verification import (
    _PRIVACY_RESTRICTED_MARKERS_RE,
    _contains_privacy_restricted_content,
    _ensure_utc,
    _utcnow,
)
from app.needs_officer.models import FieldSubmission, NeedSourceSubmission

logger = logging.getLogger("unitecare.needs_officer.inventory_assistance")

INVENTORY_ASSISTANCE_SCHEMA_VERSION = "phase7.v1"
INVENTORY_PROVENANCE_KEY = "inventory_assistance"

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")

_STATE_LABELS: dict[InventoryAssistanceState, str] = {
    InventoryAssistanceState.RECOMMENDED_FOR_HUMAN_REVIEW: (
        "Catalog Suggestions Ready — Officer Review Required (Stock Not Checked)"
    ),
    InventoryAssistanceState.PARTIAL_RECOMMENDATION: (
        "Partial Catalog Suggestions — Missing Scale or Context (Stock Not Checked)"
    ),
    InventoryAssistanceState.INSUFFICIENT_CONTEXT: (
        "Insufficient Context — Add Operational Details Manually"
    ),
    InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS: (
        "No Suitable Verified Catalog Items Found"
    ),
    InventoryAssistanceState.INCOMPATIBILITY_WARNING: (
        "Catalog Suggestions With Compatibility / Handling Warnings"
    ),
    InventoryAssistanceState.PRIVACY_BLOCKED: (
        "Privacy-Restricted Content — External AI Blocked (Manual Entry Only)"
    ),
    InventoryAssistanceState.AI_UNAVAILABLE: (
        "Inventory AI Unavailable — Manual Catalog Selection Available"
    ),
    InventoryAssistanceState.STALE_CONTEXT: (
        "Stale Recommendation — Source Need or Catalog Changed"
    ),
    InventoryAssistanceState.HUMAN_REVIEWED: ("Officer Reviewed Supply Plan"),
}


def get_inventory_assistance_state_label(
    state: InventoryAssistanceState | str | None,
) -> str:
    if state is None:
        return "Not Evaluated — Manual Catalog Selection Available"
    try:
        enum_val = (
            state
            if isinstance(state, InventoryAssistanceState)
            else InventoryAssistanceState(str(state))
        )
        return _STATE_LABELS[enum_val]
    except ValueError:
        return "Inventory Assistance — Officer Review Required"


def compute_inventory_context_fingerprint(
    *,
    category: str,
    urgency: str,
    operational_summary: str,
    need: CommunityNeed | None = None,
    submission: FieldSubmission | None = None,
    catalog_fingerprint: str | None = None,
) -> str:
    """Compute canonical SHA-256 prefix over operational context and verified catalog."""
    payload: dict[str, Any] = {
        "v": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
        "catalog_fingerprint": catalog_fingerprint
        or compute_resource_catalog_fingerprint(),
        "category": (category or "").strip().lower(),
        "urgency": (urgency or "").strip().lower(),
        "summary": (operational_summary or "").strip(),
    }
    if need is not None:
        payload["need"] = {
            "id": str(need.id),
            "title": (need.title or "").strip(),
            "description": (need.description or "").strip(),
            "category": need.category,
            "urgency": need.urgency,
            "affected_people_count": need.affected_people_count,
            "affected_families_count": need.affected_families_count,
            "required_resources": list(need.required_resources or []),
        }
    if submission is not None:
        payload["submission"] = {
            "id": str(submission.id),
            "title": (submission.title or "").strip(),
            "description": (submission.description or "").strip(),
            "category": submission.category,
            "urgency": submission.urgency,
            "affected_people_count": submission.affected_people_count,
            "affected_families_count": submission.affected_families_count,
        }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def is_inventory_assistance_stale(
    provenance: dict[str, Any] | None,
    *,
    current_fingerprint: str | None = None,
    current_catalog_fingerprint: str | None = None,
    now_utc: datetime | None = None,
    ttl_hours: int = 168,
) -> tuple[bool, str | None]:
    """Return `(is_stale, reason)` if source context or catalog changed or TTL expired."""
    if not isinstance(provenance, dict) or not provenance:
        return False, None

    if provenance.get("stale") is True:
        return True, str(provenance.get("stale_reason") or "source_context_changed")

    stored_cat_fp = provenance.get("catalog_fingerprint")
    if (
        stored_cat_fp
        and current_catalog_fingerprint
        and str(stored_cat_fp) != str(current_catalog_fingerprint)
    ):
        return True, "verified_catalog_updated"

    stored_fp = provenance.get("source_context_fingerprint")
    if stored_fp and current_fingerprint and str(stored_fp) != str(current_fingerprint):
        return True, "source_context_changed"

    generated_raw = provenance.get("generated_at")
    if isinstance(generated_raw, str) and generated_raw.strip():
        try:
            gen_dt = _ensure_utc(datetime.fromisoformat(generated_raw))
        except ValueError:
            gen_dt = None
        if gen_dt is not None:
            now = _ensure_utc(now_utc) or _utcnow()
            if now - gen_dt > timedelta(hours=max(1, ttl_hours)):
                return True, "inventory_recommendation_ttl_expired"

    return False, None


def invalidate_stale_inventory_assistance_for_need(
    session: Session,
    need: CommunityNeed,
    *,
    reason: str = "need_draft_updated",
) -> bool:
    """Proactively mark stored inventory assistance provenance on a Need Draft as stale."""
    prov = need.ai_provenance
    if not isinstance(prov, dict):
        return False
    inv_prov = prov.get(INVENTORY_PROVENANCE_KEY)
    if not isinstance(inv_prov, dict):
        return False
    updated_inv = dict(inv_prov)
    updated_inv["stale"] = True
    updated_inv["stale_reason"] = reason
    updated_inv["invalidated_at"] = _utcnow().isoformat()
    updated_inv["assistance_state"] = InventoryAssistanceState.STALE_CONTEXT.value
    updated_prov = dict(prov)
    updated_prov[INVENTORY_PROVENANCE_KEY] = updated_inv
    need.ai_provenance = updated_prov
    session.flush()
    return True


def invalidate_stale_inventory_assistance_for_submission(
    session: Session,
    submission_id: UUID,
    *,
    reason: str = "source_submission_corrected",
) -> int:
    """Proactively mark inventory assistance provenance stale on linked Need Drafts."""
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
    count = 0
    for draft in drafts:
        if invalidate_stale_inventory_assistance_for_need(
            session, draft, reason=reason
        ):
            count += 1
    return count


def _build_commitment_snapshot(
    need: CommunityNeed | None,
) -> list[InventoryCommitmentSnapshotItem]:
    if need is None or not need.required_resources:
        return []
    contrib_map: dict[tuple[str, str], float] = {}
    for col in getattr(need, "collaborations", None) or []:
        for item in getattr(col, "contributed_resources", None) or []:
            if isinstance(item, dict) and item.get("name"):
                key = (
                    str(item["name"]).strip().lower(),
                    str(item.get("unit") or "units").strip().lower(),
                )
                contrib_map[key] = contrib_map.get(key, 0.0) + float(
                    item.get("quantity") or 0.0
                )

    snapshot: list[InventoryCommitmentSnapshotItem] = []
    for req in (need.required_resources or [])[:15]:
        if not isinstance(req, dict) or not req.get("name"):
            continue
        raw_name = redact_pii_and_secrets(str(req["name"]))[0][:200]
        unit = str(req.get("unit") or "units")[:40]
        req_qty = max(0.0, float(req.get("quantity") or 0.0))
        committed = contrib_map.get((raw_name.lower(), unit.lower()), 0.0)
        snapshot.append(
            InventoryCommitmentSnapshotItem(
                name=raw_name,
                required_quantity=req_qty,
                committed_quantity=committed,
                unmet_quantity=max(0.0, req_qty - committed),
                unit=unit,
                snapshot_note="need_commitment_snapshot_not_live_stock",
            )
        )
    return snapshot


def _collect_supported_quantities(
    *,
    operational_summary: str,
    affected_people_count: int | None,
    affected_families_count: int | None,
    need: CommunityNeed | None,
    submission: FieldSubmission | None,
) -> bool:
    """Return True if any explicit positive scale/quantity signal exists in source context."""
    if affected_people_count and affected_people_count > 0:
        return True
    if affected_families_count and affected_families_count > 0:
        return True
    if need is not None:
        if need.affected_people_count or need.affected_families_count:
            return True
        if need.required_resources:
            return True
    if submission is not None and (
        submission.affected_people_count or submission.affected_families_count
    ):
        return True
    return bool(_NUMBER_RE.search(operational_summary or ""))


def _map_gateway_error_to_state(error_category: AIErrorCategory | None) -> str:
    if error_category == AIErrorCategory.PRIVACY_POLICY_BLOCKED:
        return "privacy_blocked"
    if error_category == AIErrorCategory.QUOTA_EXHAUSTED:
        return "quota_exhausted"
    if error_category == AIErrorCategory.PROVIDER_IN_COOLDOWN:
        return "cooldown_active"
    if error_category in (
        AIErrorCategory.AI_DISABLED,
        AIErrorCategory.USER_PREFERENCE_DISABLED,
        AIErrorCategory.TASK_DISABLED,
    ):
        return "disabled"
    return "unavailable"


@dataclass
class InventoryAssistanceResult:
    """Complete backend result for `POST /api/v1/needs-officer/inventory/recommend`."""

    assistance_state: InventoryAssistanceState
    state_label: str
    ai_availability_state: str
    external_ai_used: bool
    catalog_verified: bool
    stock_verified: bool
    stock_verification_note: str
    human_review_required: bool
    catalog_version: str
    catalog_fingerprint: str
    source_context_fingerprint: str
    recommendations: list[InventoryRecommendedEntry] = field(default_factory=list)
    incompatible_items: list[InventoryIncompatibleEntry] = field(default_factory=list)
    commitment_snapshot: list[InventoryCommitmentSnapshotItem] = field(
        default_factory=list
    )
    missing_context: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rationale: str = ""
    stale: bool = False
    stale_reason: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)


def build_privacy_safe_inventory_input(
    *,
    reference_id: str,
    category: str,
    urgency: str,
    operational_summary: str,
    affected_people_count: int | None = None,
    affected_families_count: int | None = None,
    need: CommunityNeed | None = None,
    submission: FieldSubmission | None = None,
    settings: Settings | None = None,
    items_source: tuple[
        ResourceItemDefinition, ...
    ] = RESOURCE_ITEM_CATALOG_DEFINITIONS,
    kits_source: tuple[ResourceKitDefinition, ...] = RESOURCE_KIT_CATALOG_DEFINITIONS,
) -> tuple[
    InventoryAssistanceInput | None,
    dict[str, tuple[str, ResourceItemDefinition | ResourceKitDefinition]],
    list[InventoryCommitmentSnapshotItem],
    str,
    str,
    list[str],
]:
    """Build strictly privacy-minimized, catalog-grounded input for `inventory_assistance`."""
    cfg = settings or get_settings()

    if submission is not None and _contains_privacy_restricted_content(submission):
        return None, {}, [], "", "", ["privacy_restricted_source"]

    if _PRIVACY_RESTRICTED_MARKERS_RE.search(operational_summary or ""):
        return None, {}, [], "", "", ["privacy_restricted_source"]

    clean_summary, _ = redact_pii_and_secrets((operational_summary or "").strip())
    max_chars = max(500, cfg.ai_inventory_assistance_max_source_chars)
    clean_summary = clean_summary[:max_chars]
    if len(clean_summary.strip()) < 10:
        fallback_cat_fp = compute_resource_catalog_fingerprint(
            items_source=items_source, kits_source=kits_source
        )
        return (
            None,
            {},
            _build_commitment_snapshot(need),
            fallback_cat_fp,
            "",
            ["insufficient_context"],
        )

    cat_fp = compute_resource_catalog_fingerprint(
        items_source=items_source, kits_source=kits_source
    )
    ctx_fp = compute_inventory_context_fingerprint(
        category=category,
        urgency=urgency,
        operational_summary=clean_summary,
        need=need,
        submission=submission,
        catalog_fingerprint=cat_fp,
    )

    candidate_items, candidate_kits = filter_candidate_catalog_for_context(
        category=category,
        query_text=clean_summary,
        max_items=cfg.ai_inventory_assistance_max_items,
        max_kits=min(4, cfg.ai_inventory_assistance_max_items),
        items_source=items_source,
        kits_source=kits_source,
    )
    max_total_candidates = max(1, cfg.ai_inventory_assistance_max_items)
    candidate_kits = candidate_kits[
        : min(len(candidate_kits), max(1, max_total_candidates // 3))
    ]
    candidate_items = candidate_items[
        : max(0, max_total_candidates - len(candidate_kits))
    ]

    all_verified_items, _ = get_verified_resource_catalog(
        items_source=items_source, kits_source=kits_source
    )
    item_by_code = {i.code: i for i in all_verified_items}

    candidate_summaries: list[CatalogCandidateItemSummary] = []
    candidate_lookup: dict[
        str, tuple[str, ResourceItemDefinition | ResourceKitDefinition]
    ] = {}

    for item in candidate_items:
        candidate_lookup[item.code] = ("item", item)
        candidate_summaries.append(
            CatalogCandidateItemSummary(
                code=item.code,
                kind="item",
                label=item.label,
                category=item.category.value,
                default_unit=item.default_unit,
                allowed_units=list(item.allowed_units),
                description=item.description[:400],
                requires_cold_chain=item.requires_cold_chain,
                requires_clinical_oversight=item.requires_clinical_oversight,
                incompatible_with=list(item.incompatible_with),
                compatibility_notes=item.compatibility_notes[:400],
            )
        )

    for kit in candidate_kits:
        candidate_lookup[kit.code] = ("kit", kit)
        components = [
            {
                "item_code": comp_code,
                "label": item_by_code[comp_code].label
                if comp_code in item_by_code
                else comp_code,
                "quantity": qty,
                "unit": unit,
            }
            for comp_code, qty, unit in kit.component_items
        ]
        candidate_summaries.append(
            CatalogCandidateItemSummary(
                code=kit.code,
                kind="kit",
                label=kit.label,
                category=kit.category.value,
                default_unit=kit.default_unit,
                allowed_units=[kit.default_unit],
                description=kit.description[:400],
                compatibility_notes=kit.compatibility_notes[:400],
                component_items=components,
            )
        )

    commitment_snapshot = _build_commitment_snapshot(need)
    current_items = [
        {"name": snap.name, "quantity": snap.required_quantity, "unit": snap.unit}
        for snap in commitment_snapshot
    ]

    people_val = affected_people_count
    families_val = affected_families_count
    if people_val is None and need is not None:
        people_val = need.affected_people_count
    if families_val is None and need is not None:
        families_val = need.affected_families_count
    if people_val is None and submission is not None:
        people_val = submission.affected_people_count
    if families_val is None and submission is not None:
        families_val = submission.affected_families_count

    payload = InventoryAssistanceInput(
        need_reference_id=reference_id[:64],
        category=category[:64],
        urgency=urgency[:32],
        operational_summary=clean_summary or f"{category} support summary",
        affected_people_count=people_val,
        affected_families_count=families_val,
        current_items=current_items,
        commitment_snapshot=commitment_snapshot,
        verified_catalog_candidates=candidate_summaries,
        catalog_version=RESOURCE_CATALOG_VERSION,
        catalog_fingerprint=cat_fp,
        source_context_fingerprint=ctx_fp,
        stock_ledger_available=False,
    )
    return payload, candidate_lookup, commitment_snapshot, cat_fp, ctx_fp, []


def recommend_inventory_for_context(
    *,
    db: Session | None,
    reference_id: str,
    category: str,
    urgency: str,
    operational_summary: str,
    affected_people_count: int | None = None,
    affected_families_count: int | None = None,
    need: CommunityNeed | None = None,
    submission: FieldSubmission | None = None,
    user_ai_assist_enabled: bool = True,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    items_source: tuple[
        ResourceItemDefinition, ...
    ] = RESOURCE_ITEM_CATALOG_DEFINITIONS,
    kits_source: tuple[ResourceKitDefinition, ...] = RESOURCE_KIT_CATALOG_DEFINITIONS,
    now_utc: datetime | None = None,
) -> InventoryAssistanceResult:
    """Generate catalog-grounded, non-authoritative inventory recommendations via UnifiedAIGateway."""
    cfg = settings or get_settings()
    now = _ensure_utc(now_utc) or _utcnow()

    stock_note = (
        "Need-level commitment snapshot included for planning context only (NOT live warehouse stock). "
        "Physical warehouse availability has not been checked."
        if need is not None and need.required_resources
        else "Availability has not been checked. No live warehouse stock ledger exists; "
        "verify physical stock manually before committing or dispatching supplies."
    )

    # 1. Privacy inspection BEFORE anything else
    (
        ai_input,
        candidate_lookup,
        commitment_snapshot,
        cat_fp,
        ctx_fp,
        block_reasons,
    ) = build_privacy_safe_inventory_input(
        reference_id=reference_id,
        category=category,
        urgency=urgency,
        operational_summary=operational_summary,
        affected_people_count=affected_people_count,
        affected_families_count=affected_families_count,
        need=need,
        submission=submission,
        settings=cfg,
        items_source=items_source,
        kits_source=kits_source,
    )

    if block_reasons or ai_input is None:
        fallback_cat_fp = cat_fp or compute_resource_catalog_fingerprint(
            items_source=items_source, kits_source=kits_source
        )
        if "insufficient_context" in block_reasons:
            return InventoryAssistanceResult(
                assistance_state=InventoryAssistanceState.INSUFFICIENT_CONTEXT,
                state_label=get_inventory_assistance_state_label(
                    InventoryAssistanceState.INSUFFICIENT_CONTEXT
                ),
                ai_availability_state="insufficient_context",
                external_ai_used=False,
                catalog_verified=True,
                stock_verified=False,
                stock_verification_note=stock_note,
                human_review_required=True,
                catalog_version=RESOURCE_CATALOG_VERSION,
                catalog_fingerprint=fallback_cat_fp,
                source_context_fingerprint="",
                commitment_snapshot=commitment_snapshot,
                missing_context=[
                    "operational_summary_details",
                    "beneficiary_or_family_scale",
                ],
                warnings=[
                    "Operational summary is too brief to recommend catalog items reliably. Provide clear needs context or select catalog items manually."
                ],
                rationale="Insufficient operational context to match verified catalog items.",
                provenance={
                    "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                    "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                    "mode": "insufficient_context",
                    "external_ai_used": False,
                    "assistance_state": InventoryAssistanceState.INSUFFICIENT_CONTEXT.value,
                    "catalog_version": RESOURCE_CATALOG_VERSION,
                    "catalog_fingerprint": fallback_cat_fp,
                    "generated_at": now.isoformat(),
                    "stale": False,
                },
            )
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.PRIVACY_BLOCKED,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.PRIVACY_BLOCKED
            ),
            ai_availability_state="privacy_blocked",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=fallback_cat_fp,
            source_context_fingerprint="",
            commitment_snapshot=commitment_snapshot,
            warnings=[
                "Source content contains privacy-restricted markers; external AI was blocked. Select verified catalog items manually."
            ],
            rationale="External AI blocked by privacy policy; manual catalog planning remains available.",
            provenance={
                "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                "mode": "privacy_blocked",
                "external_ai_used": False,
                "assistance_state": InventoryAssistanceState.PRIVACY_BLOCKED.value,
                "catalog_version": RESOURCE_CATALOG_VERSION,
                "catalog_fingerprint": fallback_cat_fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 2. Check insufficient operational context before calling gateway
    if len(ai_input.operational_summary.strip()) < 10:
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.INSUFFICIENT_CONTEXT,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.INSUFFICIENT_CONTEXT
            ),
            ai_availability_state="insufficient_context",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            missing_context=[
                "operational_summary_details",
                "beneficiary_or_family_scale",
            ],
            warnings=[
                "Operational summary is too brief to recommend catalog items reliably. Provide clear needs context or select catalog items manually."
            ],
            rationale="Insufficient operational context to match verified catalog items.",
            provenance={
                "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                "mode": "insufficient_context",
                "external_ai_used": False,
                "assistance_state": InventoryAssistanceState.INSUFFICIENT_CONTEXT.value,
                "catalog_version": RESOURCE_CATALOG_VERSION,
                "catalog_fingerprint": cat_fp,
                "source_context_fingerprint": ctx_fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 3. Check empty verified catalog candidates
    if not ai_input.verified_catalog_candidates:
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS
            ),
            ai_availability_state="no_catalog_match",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            missing_context=["verified_catalog_match"],
            warnings=[
                "No active verified catalog items matched this operational category and description."
            ],
            rationale="No suitable verified catalog items were found for the supplied context.",
            provenance={
                "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                "mode": "no_suitable_catalog_items",
                "external_ai_used": False,
                "assistance_state": InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS.value,
                "catalog_version": RESOURCE_CATALOG_VERSION,
                "catalog_fingerprint": cat_fp,
                "source_context_fingerprint": ctx_fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 4. Feature-flag & user preference gates (Phase 7 flag defaults to False)
    if not cfg.ai_enabled or not cfg.ai_inventory_assistance_enabled:
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.AI_UNAVAILABLE
            ),
            ai_availability_state="disabled",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            warnings=[
                "AI inventory assistance is disabled by backend configuration. Browse the verified catalog or enter items manually."
            ],
            rationale="AI inventory assistance is disabled; manual catalog planning remains active.",
            provenance={
                "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                "mode": "ai_disabled",
                "external_ai_used": False,
                "assistance_state": InventoryAssistanceState.AI_UNAVAILABLE.value,
                "catalog_version": RESOURCE_CATALOG_VERSION,
                "catalog_fingerprint": cat_fp,
                "source_context_fingerprint": ctx_fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    if not user_ai_assist_enabled:
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.AI_UNAVAILABLE
            ),
            ai_availability_state="user_preference_disabled",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            warnings=[
                "Your AI assistance preference is turned OFF. Manual catalog selection remains available."
            ],
            rationale="User AI assistance preference is disabled; manual catalog planning continues.",
            provenance={
                "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                "mode": "user_preference_disabled",
                "external_ai_used": False,
                "assistance_state": InventoryAssistanceState.AI_UNAVAILABLE.value,
                "catalog_version": RESOURCE_CATALOG_VERSION,
                "catalog_fingerprint": cat_fp,
                "source_context_fingerprint": ctx_fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 5. Regeneration cooldown when invoked repeatedly on same unchanged Need context
    cooldown_sec = cfg.ai_inventory_assistance_regeneration_cooldown_seconds
    if need is not None and isinstance(need.ai_provenance, dict) and cooldown_sec > 0:
        existing_inv = need.ai_provenance.get(INVENTORY_PROVENANCE_KEY)
        if isinstance(existing_inv, dict):
            stale_now, _ = is_inventory_assistance_stale(
                existing_inv,
                current_fingerprint=ctx_fp,
                current_catalog_fingerprint=cat_fp,
                now_utc=now,
                ttl_hours=cfg.ai_inventory_assistance_ttl_hours,
            )
            gen_raw = existing_inv.get("generated_at")
            if not stale_now and isinstance(gen_raw, str):
                try:
                    gen_dt = _ensure_utc(datetime.fromisoformat(gen_raw))
                except ValueError:
                    gen_dt = None
                if gen_dt is not None and (now - gen_dt).total_seconds() < cooldown_sec:
                    return InventoryAssistanceResult(
                        assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
                        state_label=get_inventory_assistance_state_label(
                            InventoryAssistanceState.AI_UNAVAILABLE
                        ),
                        ai_availability_state="cooldown_active",
                        external_ai_used=False,
                        catalog_verified=True,
                        stock_verified=False,
                        stock_verification_note=stock_note,
                        human_review_required=True,
                        catalog_version=RESOURCE_CATALOG_VERSION,
                        catalog_fingerprint=cat_fp,
                        source_context_fingerprint=ctx_fp,
                        commitment_snapshot=commitment_snapshot,
                        warnings=[
                            f"Recent recommendation already generated within {cooldown_sec}s cooldown window; wait briefly before regenerating."
                        ],
                        rationale="Regeneration cooldown active to protect free-tier quota.",
                        provenance=dict(existing_inv),
                    )

    # 6. Route exclusively through UnifiedAIGateway
    resolved_gateway = resolve_ai_gateway(settings=cfg, db=db, gateway=gateway)
    ai_response = resolved_gateway.execute(
        AIRequest(
            task_id=TaskIdentifier.INVENTORY_ASSISTANCE.value,
            payload=ai_input.model_dump(mode="json"),
            data_classification=DataClassification.MINIMIZED_NON_PII,
            user_ai_assist_enabled=user_ai_assist_enabled,
            correlation_id=f"inv-{reference_id[:16]}",
        )
    )

    if not ai_response.success or not ai_response.structured_output:
        avail_state = _map_gateway_error_to_state(ai_response.error_category)
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.AI_UNAVAILABLE
            ),
            ai_availability_state=avail_state,
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            warnings=[
                ai_response.error_message
                or "AI inventory service is temporarily unavailable; use verified catalog selection manually."
            ],
            rationale="AI gateway unavailable; manual verified catalog selection remains functional.",
            provenance={
                "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
                "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
                "mode": "gateway_unavailable",
                "external_ai_used": False,
                "ai_availability_state": avail_state,
                "error_category": (
                    ai_response.error_category.value
                    if ai_response.error_category
                    else None
                ),
                "assistance_state": InventoryAssistanceState.AI_UNAVAILABLE.value,
                "catalog_version": RESOURCE_CATALOG_VERSION,
                "catalog_fingerprint": cat_fp,
                "source_context_fingerprint": ctx_fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    is_mock_provider = ai_response.provider_id == AIProviderId.MOCK
    if is_mock_provider and (cfg.is_production or cfg.is_staging):
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.AI_UNAVAILABLE
            ),
            ai_availability_state="unavailable",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            warnings=["Mock provider cannot be used in staging or production."],
            rationale="Mock AI blocked in non-test deployment environment.",
        )

    # 7. Strict Schema & Anti-Hallucination / Grounding Validation
    try:
        parsed = InventoryAssistanceOutput.model_validate(ai_response.structured_output)
    except ValidationError:
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.AI_UNAVAILABLE
            ),
            ai_availability_state="invalid_ai_output",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            warnings=[
                "AI returned malformed inventory output; rejected by backend validation. Select catalog items manually."
            ],
            rationale="AI output failed schema validation.",
        )

    if (
        parsed.human_review_required is not True
        or parsed.stock_verified is True
        or parsed.has_prohibited_authority_or_stock_claims()
    ):
        return InventoryAssistanceResult(
            assistance_state=InventoryAssistanceState.AI_UNAVAILABLE,
            state_label=get_inventory_assistance_state_label(
                InventoryAssistanceState.AI_UNAVAILABLE
            ),
            ai_availability_state="prohibited_claim_rejected",
            external_ai_used=False,
            catalog_verified=True,
            stock_verified=False,
            stock_verification_note=stock_note,
            human_review_required=True,
            catalog_version=RESOURCE_CATALOG_VERSION,
            catalog_fingerprint=cat_fp,
            source_context_fingerprint=ctx_fp,
            commitment_snapshot=commitment_snapshot,
            warnings=[
                "AI output claimed stock verification, expiry/batch details, or approval authority and was rejected."
            ],
            rationale="Prohibited stock or authority claim rejected by backend safeguards.",
        )

    has_scale_signal = _collect_supported_quantities(
        operational_summary=ai_input.operational_summary,
        affected_people_count=ai_input.affected_people_count,
        affected_families_count=ai_input.affected_families_count,
        need=need,
        submission=submission,
    )

    all_verified_items, _ = get_verified_resource_catalog(
        items_source=items_source, kits_source=kits_source
    )
    item_by_code = {i.code: i for i in all_verified_items}

    grounded_recs: list[InventoryRecommendedEntry] = []
    guard_warnings: list[str] = []
    missing_context = list(dict.fromkeys(parsed.missing_context))
    seen_codes: set[str] = set()
    rejected_unknown_count = 0
    quantity_stripped = False

    # Normalize entries from `recommendations` (or fallback from legacy `recommended_items`)
    raw_entries: list[InventoryRecommendedEntry] = list(parsed.recommendations)
    if not raw_entries and parsed.recommended_items:
        for raw_item in parsed.recommended_items[
            : cfg.ai_inventory_assistance_max_items
        ]:
            if isinstance(raw_item, dict) and raw_item.get("catalog_code"):
                try:
                    raw_entries.append(
                        InventoryRecommendedEntry(
                            catalog_code=str(raw_item["catalog_code"]),
                            kind="kit" if raw_item.get("kind") == "kit" else "item",
                            label=str(
                                raw_item.get("label")
                                or raw_item.get("name")
                                or raw_item["catalog_code"]
                            ),
                            recommended_quantity=(
                                float(raw_item["quantity"])
                                if raw_item.get("quantity") is not None
                                else None
                            ),
                            unit=str(raw_item.get("unit") or "units"),
                            reason=str(
                                raw_item.get("reason")
                                or "Catalog-matched operational suggestion."
                            ),
                        )
                    )
                except ValidationError, ValueError, TypeError:
                    rejected_unknown_count += 1

    for entry in raw_entries[: cfg.ai_inventory_assistance_max_items]:
        code = entry.catalog_code.strip()
        if code in seen_codes:
            continue
        catalog_hit = candidate_lookup.get(code)
        if catalog_hit is None:
            rejected_unknown_count += 1
            continue
        seen_codes.add(code)
        hit_kind, hit_def = catalog_hit

        qty = entry.recommended_quantity
        if qty is not None and not has_scale_signal:
            qty = None
            quantity_stripped = True

        clean_reason, _ = redact_pii_and_secrets(entry.reason)

        if hit_kind == "item":
            assert isinstance(hit_def, ResourceItemDefinition)
            unit = (
                entry.unit.strip()
                if entry.unit.strip() in hit_def.allowed_units
                else hit_def.default_unit
            )
            if unit != entry.unit.strip():
                guard_warnings.append(
                    f"Adjusted unit for '{hit_def.label}' to verified catalog unit '{unit}'."
                )
            if hit_def.requires_cold_chain:
                guard_warnings.append(
                    f"'{hit_def.label}' requires 2C-8C cold-chain handling; confirm local storage capability."
                )
            if hit_def.requires_clinical_oversight:
                guard_warnings.append(
                    f"'{hit_def.label}' requires licensed clinical oversight prior to distribution."
                )
            grounded_recs.append(
                InventoryRecommendedEntry(
                    catalog_code=hit_def.code,
                    kind="item",
                    label=hit_def.label,
                    recommended_quantity=qty,
                    unit=unit,
                    reason=clean_reason[:600],
                    confidence_level=entry.confidence_level,
                    kit_components=[],
                    requires_cold_chain=hit_def.requires_cold_chain,
                    requires_clinical_oversight=hit_def.requires_clinical_oversight,
                    requires_human_confirmation=True,
                    catalog_verified=True,
                    stock_verified=False,
                )
            )
        else:
            assert isinstance(hit_def, ResourceKitDefinition)
            kit_components = [
                {
                    "item_code": comp_code,
                    "label": item_by_code[comp_code].label
                    if comp_code in item_by_code
                    else comp_code,
                    "quantity_per_kit": comp_qty,
                    "unit": comp_unit,
                }
                for comp_code, comp_qty, comp_unit in hit_def.component_items
            ]
            grounded_recs.append(
                InventoryRecommendedEntry(
                    catalog_code=hit_def.code,
                    kind="kit",
                    label=hit_def.label,
                    recommended_quantity=qty,
                    unit=hit_def.default_unit,
                    reason=clean_reason[:600],
                    confidence_level=entry.confidence_level,
                    kit_components=kit_components,
                    requires_cold_chain=False,
                    requires_clinical_oversight=False,
                    requires_human_confirmation=True,
                    catalog_verified=True,
                    stock_verified=False,
                )
            )

    if rejected_unknown_count > 0:
        guard_warnings.append(
            f"Rejected {rejected_unknown_count} unverified or unknown catalog item reference(s) not present in UniteCare's verified catalog."
        )
    if quantity_stripped:
        guard_warnings.append(
            "Source context lacked beneficiary or item counts; AI-invented quantities were removed for human entry."
        )
        if "beneficiary_or_unit_quantities" not in missing_context:
            missing_context.append("beneficiary_or_unit_quantities")

    # 8. Grounded incompatibility detection across recommended catalog items
    incompatibilities: list[InventoryIncompatibleEntry] = []
    for inc in parsed.incompatible_items:
        if inc.catalog_code in candidate_lookup:
            hit_kind, hit_def = candidate_lookup[inc.catalog_code]
            incompatibilities.append(
                InventoryIncompatibleEntry(
                    catalog_code=inc.catalog_code,
                    label=hit_def.label,
                    reason=redact_pii_and_secrets(inc.reason)[0][:400],
                )
            )

    rec_item_codes = {r.catalog_code for r in grounded_recs if r.kind == "item"}
    seen_incompat: set[str] = {i.catalog_code for i in incompatibilities}
    for rec in grounded_recs:
        if rec.kind != "item":
            continue
        item_def = item_by_code.get(rec.catalog_code)
        if item_def is None:
            continue
        overlap = [c for c in item_def.incompatible_with if c in rec_item_codes]
        if overlap and rec.catalog_code not in seen_incompat:
            other_labels = ", ".join(
                item_by_code[c].label if c in item_by_code else c for c in overlap
            )
            seen_incompat.add(rec.catalog_code)
            incompatibilities.append(
                InventoryIncompatibleEntry(
                    catalog_code=rec.catalog_code,
                    label=rec.label,
                    reason=(
                        f"Catalog compatibility warning with {other_labels}: "
                        f"{item_def.compatibility_notes or 'Review operational compatibility before combining.'}"
                    )[:400],
                )
            )

    # 9. Final authoritative state resolution
    if not grounded_recs:
        final_state = (
            InventoryAssistanceState.INSUFFICIENT_CONTEXT
            if parsed.insufficient_catalog_evidence
            and not rejected_unknown_count
            and parsed.assistance_state == InventoryAssistanceState.INSUFFICIENT_CONTEXT
            else InventoryAssistanceState.NO_SUITABLE_CATALOG_ITEMS
        )
    elif incompatibilities:
        final_state = InventoryAssistanceState.INCOMPATIBILITY_WARNING
    elif missing_context or quantity_stripped or parsed.insufficient_catalog_evidence:
        final_state = InventoryAssistanceState.PARTIAL_RECOMMENDATION
    else:
        final_state = InventoryAssistanceState.RECOMMENDED_FOR_HUMAN_REVIEW

    clean_rationale, _ = redact_pii_and_secrets(parsed.rationale)
    combined_warnings = list(dict.fromkeys([*parsed.warnings, *guard_warnings]))
    expires_at = now + timedelta(hours=max(1, cfg.ai_inventory_assistance_ttl_hours))

    provenance = {
        "task_id": TaskIdentifier.INVENTORY_ASSISTANCE.value,
        "schema_version": INVENTORY_ASSISTANCE_SCHEMA_VERSION,
        "mode": "gateway_catalog_grounded_recommendation",
        "external_ai_used": True,
        "ai_availability_state": "ai_generated",
        "assistance_state": final_state.value,
        "gateway_request_id": ai_response.request_id,
        "provider_id": (
            ai_response.provider_id.value if ai_response.provider_id else None
        ),
        "model_id": ai_response.model_id,
        "is_mock": is_mock_provider,
        "fallback_used": bool(ai_response.fallback_used),
        "latency_ms": ai_response.usage.latency_ms,
        "catalog_version": RESOURCE_CATALOG_VERSION,
        "catalog_fingerprint": cat_fp,
        "source_context_fingerprint": ctx_fp,
        "catalog_verified": True,
        "stock_verified": False,
        "recommended_codes": [r.catalog_code for r in grounded_recs],
        "generated_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "stale": False,
    }

    return InventoryAssistanceResult(
        assistance_state=final_state,
        state_label=get_inventory_assistance_state_label(final_state),
        ai_availability_state="ai_generated",
        external_ai_used=True,
        catalog_verified=True,
        stock_verified=False,
        stock_verification_note=stock_note,
        human_review_required=True,
        catalog_version=RESOURCE_CATALOG_VERSION,
        catalog_fingerprint=cat_fp,
        source_context_fingerprint=ctx_fp,
        recommendations=grounded_recs,
        incompatible_items=incompatibilities,
        commitment_snapshot=commitment_snapshot,
        missing_context=missing_context,
        warnings=combined_warnings,
        rationale=clean_rationale[:2000],
        stale=False,
        stale_reason=None,
        provenance=provenance,
    )
