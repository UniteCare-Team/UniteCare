"""Deterministic Mock AI Provider for offline Phase 1 testing without API credits.

Safety rule:
- `MockAIProvider` is strictly for automated tests and local development.
- The Unified AI Gateway refuses `MockAIProvider` in staging/production and
  never allows mock responses to bypass production context verification.
"""

from __future__ import annotations

import json
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ContextVerificationStatus,
    TaskIdentifier,
)
from app.ai.exceptions import (
    AIProviderExecutionError,
    AIRateLimitError,
    AITimeoutError,
)
from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
)


class MockScenario(StrEnum):
    """Controllable mock execution outcomes for gateway testing."""

    SUCCESS = "success"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    TRANSIENT_ERROR = "transient_error"
    PERMANENT_ERROR = "permanent_error"
    MALFORMED_OUTPUT = "malformed_output"
    INVALID_SCHEMA_OUTPUT = "invalid_schema_output"


@dataclass(frozen=True, slots=True)
class MockBehavior:
    """Single scripted behavior step for a mock model or task."""

    scenario: MockScenario = MockScenario.SUCCESS
    retry_after_seconds: float | None = None
    verification_status: ContextVerificationStatus = (
        ContextVerificationStatus.NEEDS_HUMAN_REVIEW
    )
    custom_structured_output: dict[str, Any] | None = None
    custom_output_text: str | None = None
    input_tokens: int = 32
    output_tokens: int = 48


def _default_structured_payload(
    task_id: str,
    minimized_payload: dict[str, Any],
    *,
    verification_status: ContextVerificationStatus,
) -> dict[str, Any]:
    if task_id == TaskIdentifier.NEED_MATCHING_VERIFICATION.value:
        src_ref = str(
            (minimized_payload.get("source_candidate") or {}).get("reference_id")
            or "src"
        )
        tgt_ref = str(
            (minimized_payload.get("target_candidate") or {}).get("reference_id")
            or "tgt"
        )
        return {
            "verification_status": verification_status.value,
            "candidate_reference": f"{src_ref}::{tgt_ref}",
            "explanation": (
                f"Mock context assessment for candidates {src_ref} and {tgt_ref}: "
                "requires officer review against local field context."
            ),
            "supporting_factors": ["Shared operational category or locality context"],
            "limitations": [
                "Mock provider output; not valid for production verification"
            ],
            "conflicting_signals": [],
            "missing_context": [],
            "resource_compatibility": "uncertain",
            "location_time_compatibility": "compatible",
            "duplicate_or_overlap_concerns": [],
            "evidence_strength": "moderate",
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value:
        cluster_ref = str(minimized_payload.get("cluster_reference_id") or "cluster")
        return {
            "verification_status": verification_status.value,
            "cluster_reference": cluster_ref,
            "explanation": (
                f"Mock cluster cohesion review for {cluster_ref}: "
                "officer confirmation required before finalizing group."
            ),
            "supporting_factors": [
                "Candidate group shares consistent domain and locality signals across members"
            ],
            "limitations": [
                "Mock provider output; not valid for production verification"
            ],
            "conflicting_signals": [],
            "missing_context": [],
            "group_cohesion_assessment": (
                "cohesive"
                if verification_status == ContextVerificationStatus.SUPPORTED
                else "insufficient"
            ),
            "resource_compatibility": (
                "compatible"
                if verification_status == ContextVerificationStatus.SUPPORTED
                else "uncertain"
            ),
            "location_time_compatibility": (
                "compatible"
                if verification_status == ContextVerificationStatus.SUPPORTED
                else "uncertain"
            ),
            "duplicate_or_overlap_concerns": [],
            "recommended_action": (
                "keep_group"
                if verification_status == ContextVerificationStatus.SUPPORTED
                else "needs_human_review"
            ),
            "evidence_strength": (
                "moderate"
                if verification_status == ContextVerificationStatus.SUPPORTED
                else "weak"
            ),
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.NEED_DRAFT_ASSISTANCE.value:
        sources = minimized_payload.get("sources") or []
        baseline = minimized_payload.get("deterministic_draft") or {}
        conflicts = list(minimized_payload.get("deterministic_conflicts") or [])
        missing = list(minimized_payload.get("deterministic_missing_fields") or [])
        source_refs = [
            str(s.get("source_reference_id"))
            for s in sources
            if isinstance(s, dict) and s.get("source_reference_id")
        ]
        if conflicts:
            readiness = "conflicting_source_information"
        elif missing:
            readiness = "needs_clarification"
        elif not sources:
            readiness = "insufficient_evidence"
        else:
            readiness = "ready_for_human_review"
        return {
            "readiness_state": readiness,
            "draft_title": str(
                baseline.get("suggested_title")
                or "Community Need Draft (Review Required)"
            )[:200],
            "need_description": (
                f"Structured draft prepared from {len(sources)} source report(s) for officer review. "
                + str(
                    baseline.get("problem_summary") or "Source summary pending review."
                )
            )[:2000],
            "resource_category": baseline.get("category"),
            "requested_resources": list(baseline.get("recommended_resources") or []),
            "relevant_time_window": baseline.get("relevant_time_window"),
            "general_locality": baseline.get("locality"),
            "source_references": source_refs,
            "missing_information": missing,
            "ambiguities": [],
            "conflicting_evidence": conflicts,
            "evidence_strength": "moderate" if sources and not conflicts else "weak",
            "review_warnings": [
                "Mock provider output; not valid for production verification. Human review required before submission."
            ],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value:
        kind = str(minimized_payload.get("document_kind") or "ngo_document")
        src_ref = str(minimized_payload.get("source_reference_id") or "doc-ref")
        return {
            "summary": f"Mock structured extraction summary for {kind} ({src_ref}; human review required).",
            "detected_fields": {"document_kind": kind, "source_reference": src_ref},
            "uncertain_fields": ["registration_validity"],
            "missing_fields": [],
            "conflicting_statements": [],
            "ambiguities": [],
            "evidence_references": list(
                minimized_payload.get("attachment_references") or []
            ),
            "evidence_strength": "moderate",
            "understanding_state": "needs_clarification",
            "warnings": [
                "Mock provider output; AI assistance only; human compliance verification required."
            ],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value:
        ref_id = str(minimized_payload.get("report_reference_id") or "sub-ref")
        det = minimized_payload.get("deterministic_fields") or {}
        return {
            "document_type": str(
                minimized_payload.get("document_type") or "field_report"
            ),
            "source_reference": ref_id,
            "suggested_title": str(
                det.get("title") or "Draft Field Need Summary (Review Required)"
            )[:200],
            "summary": "Mock field report understanding summary prepared for officer review.",
            "incident_description": str(det.get("description") or "")[:1000] or None,
            "suggested_category": det.get("category"),
            "suggested_urgency": det.get("urgency"),
            "extracted_resources": [],
            "relevant_time_window": None,
            "general_locality": det.get("locality"),
            "observed_conditions": ["Field observations pending officer confirmation"],
            "evidence_references": list(
                minimized_payload.get("attachment_references") or []
            ),
            "uncertain_fields": ["affected_families_count", "urgency"],
            "missing_fields": ["pin_code"],
            "ambiguities": [],
            "conflicting_statements": [],
            "evidence_strength": "moderate",
            "understanding_state": "needs_clarification",
            "warnings": [
                "Mock provider output; review and confirm every field manually before acting."
            ],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.INVENTORY_ASSISTANCE.value:
        candidates = list(minimized_payload.get("verified_catalog_candidates") or [])
        if not candidates:
            return {
                "assistance_state": "no_suitable_catalog_items",
                "recommended_items": [],
                "recommendations": [],
                "incompatible_items": [],
                "missing_context": ["verified_catalog_candidates"],
                "insufficient_catalog_evidence": True,
                "catalog_verified": True,
                "stock_verified": False,
                "stock_verification_note": (
                    "Warehouse stock availability has not been checked; no matching verified "
                    "catalog items were provided."
                ),
                "rationale": "No suitable verified catalog items matched the supplied operational summary.",
                "warnings": [
                    "Select items manually or expand operational category details."
                ],
                "human_review_required": True,
            }

        recs: list[dict[str, Any]] = []
        legacy_items: list[dict[str, Any]] = []
        families = minimized_payload.get("affected_families_count")
        people = minimized_payload.get("affected_people_count")
        qty: float | None = None
        if isinstance(families, int) and families > 0:
            qty = float(families)
        elif isinstance(people, int) and people > 0:
            qty = float(people)

        for cand in candidates[:2]:
            code = str(cand.get("code") or "")
            label = str(cand.get("label") or code)
            unit = str(cand.get("default_unit") or "units")
            kind = str(cand.get("kind") or "item")
            recs.append(
                {
                    "catalog_code": code,
                    "kind": kind if kind in ("item", "kit") else "item",
                    "label": label,
                    "recommended_quantity": qty,
                    "unit": unit,
                    "reason": (
                        f"Matched verified catalog entry '{label}' for category "
                        f"'{minimized_payload.get('category', 'other')}'."
                    ),
                    "confidence_level": "medium",
                    "kit_components": list(cand.get("component_items") or []),
                    "requires_cold_chain": bool(cand.get("requires_cold_chain", False)),
                    "requires_clinical_oversight": bool(
                        cand.get("requires_clinical_oversight", False)
                    ),
                    "requires_human_confirmation": True,
                    "catalog_verified": True,
                    "stock_verified": False,
                }
            )
            legacy_items.append(
                {
                    "catalog_code": code,
                    "name": label,
                    "quantity": qty,
                    "unit": unit,
                }
            )

        return {
            "assistance_state": "recommended_for_human_review",
            "recommended_items": legacy_items,
            "recommendations": recs,
            "incompatible_items": [],
            "missing_context": []
            if qty is not None
            else ["beneficiary_or_family_scale"],
            "insufficient_catalog_evidence": False,
            "catalog_verified": True,
            "stock_verified": False,
            "stock_verification_note": (
                "Warehouse stock availability has not been checked; catalog recommendations "
                "do not confirm stock or guarantee fulfillment."
            ),
            "rationale": "Mock catalog-grounded recommendation generated for human officer review.",
            "warnings": [
                "Mock provider output; confirm physical stock availability manually."
            ],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.MULTILINGUAL_TRANSLATION.value:
        src = str(minimized_payload.get("source_text") or "").strip()
        target_lang = (
            str(minimized_payload.get("target_language") or "en").strip().lower()
        )
        requested_src_lang = (
            str(minimized_payload.get("source_language") or "auto").strip().lower()
        )
        if requested_src_lang and requested_src_lang != "auto":
            detected = requested_src_lang
        elif any("\u0980" <= ch <= "\u09ff" for ch in src):
            detected = "bn"
        elif any("\u0900" <= ch <= "\u097f" for ch in src):
            detected = "hi"
        else:
            detected = "en"
        preserved = list(
            minimized_payload.get("preserved_numeric_tokens") or []
        ) + list(minimized_payload.get("preserved_date_tokens") or [])
        return {
            "translated_text": f"[mock:{target_lang}] {src}",
            "detected_source_language": detected,
            "target_language": target_lang,
            "translation_state": "translated_for_human_review",
            "confidence_level": "medium",
            "preserved_tokens": [str(tok) for tok in preserved[:20]],
            "missing_context": [],
            "warnings": ["Verify translated terms, units, and quantities manually."],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.TEXT_SUMMARIZATION.value:
        return {
            "summary": "Mock concise summary of minimized operational text.",
            "key_points": ["Human review required before acting on summary."],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.NEED_INTAKE_EXTRACTION.value:
        text_val = str(minimized_payload.get("requirement_text") or "").strip()
        lower = text_val.lower()
        category = (
            "food_and_nutrition"
            if any(w in lower for w in ("food", "ration", "meal", "rice"))
            else "disaster_relief"
            if any(w in lower for w in ("flood", "cyclone", "storm", "disaster"))
            else "healthcare"
            if any(w in lower for w in ("medicine", "medical", "clinic", "doctor"))
            else None
        )
        city = "Kolkata" if "kolkata" in lower else None
        urgency = (
            "high"
            if any(
                w in lower for w in ("within two days", "urgent", "immediately", "asap")
            )
            else None
        )
        resources: list[dict[str, Any]] = []
        if "200" in lower and "food packet" in lower:
            resources.append(
                {"name": "Food Packets", "quantity": 200, "unit": "packets"}
            )
        missing: list[str] = []
        if not city:
            missing.append("City / town")
        missing.extend(
            [
                "Street/site address or locality",
                "State / Province",
                "NGO contact details",
            ]
        )
        return {
            "title": (
                "Flood Relief Food Packets — Kolkata"
                if city == "Kolkata" and resources
                else "Structured Community Need Draft (Review Required)"
            ),
            "category": category,
            "subcategory": "Flood Food Relief"
            if "flood" in lower and category == "food_and_nutrition"
            else None,
            "description": text_val[:500] if text_val else None,
            "required_resources": resources,
            "location": {
                "address_line": None,
                "locality": None,
                "city": city,
                "district": None,
                "state_province": None,
                "pin_code": None,
                "country_code": None,
            },
            "urgency": urgency,
            "requested_deadline_text": "within two days"
            if "within two days" in lower
            else None,
            "target_date": None,
            "beneficiary_description": (
                "Families affected by flooding"
                if "families affected by flooding" in lower
                else None
            ),
            "supporting_information": (
                "Request from community centre" if "community centre" in lower else None
            ),
            "missing_information": missing,
            "ambiguities": (
                [
                    "Exact calendar deadline date not specified for 'within two days'",
                    "Number of affected families unspecified",
                ]
                if "within two days" in lower
                else []
            ),
            "validation_warnings": [
                "Mock provider output; not valid for production verification. Officer review required before submission."
            ],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.IMPACT_SUMMARIZATION.value:
        count = int(minimized_payload.get("verified_deliveries_count") or 0)
        qty = float(minimized_payload.get("total_verified_quantity") or 0.0)
        excluded = int(minimized_payload.get("excluded_unverified_count") or 0)
        refs = list(minimized_payload.get("source_impact_record_ids") or [])
        return {
            "summary": (
                f"[AI-Generated Draft] Verified operational impact across {count} verified "
                f"deliveries totaling {qty:g} delivered resource units "
                f"({excluded} unverified/non-final deliveries excluded)."
            ),
            "key_points": [
                f"Verified deliveries included: {count}",
                f"Total verified resource quantity: {qty:g}",
                f"Unverified/dispatched/failed/disputed records excluded: {excluded}",
                "Mandatory human officer review required before publishing.",
            ],
            "source_impact_record_ids": [str(r) for r in refs[:50]],
            "ai_generated_label": "AI-generated draft summary (requires human review)",
            "human_review_required": True,
            "publishable_without_review": False,
        }

    if task_id == TaskIdentifier.IMAGE_DOCUMENT_OCR.value:
        return {
            "transcribed_text": "Mock OCR transcription from attached evidence.",
            "warnings": ["Confirm numbers and names against original image."],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.AUDIO_SPEECH_PROCESSING.value:
        return {
            "transcript": "Mock audio transcript.",
            "detected_language": str(minimized_payload.get("language_hint") or "en"),
            "warnings": ["Verify transcript accuracy manually."],
            "human_review_required": True,
        }

    if task_id == TaskIdentifier.SEMANTIC_EMBEDDING.value:
        dim = int(minimized_payload.get("output_dimensionality") or 128)
        vec = [round(1.0 / (i + 1), 6) for i in range(min(dim, 16))]
        return {"dimensions": len(vec), "vector": vec}

    return {"result": "mock_ok", "human_review_required": True}


class MockAIProvider(AIProviderAdapter):
    """Deterministic in-memory provider supporting scripted test scenarios."""

    provider_id = AIProviderId.MOCK
    is_mock = True
    is_external = False

    def __init__(
        self,
        *,
        default_verification_status: ContextVerificationStatus = (
            ContextVerificationStatus.NEEDS_HUMAN_REVIEW
        ),
        custom_handler: Callable[[ProviderCallRequest], ProviderCallResult]
        | None = None,
    ) -> None:
        self._default_verification_status = default_verification_status
        self._custom_handler = custom_handler
        self._queues: dict[str, deque[MockBehavior]] = defaultdict(deque)
        self.call_history: list[dict[str, Any]] = []

    def enqueue_behavior(self, key: str, behavior: MockBehavior) -> None:
        """Queue a scripted behavior for a model_id, task_id, or '*'."""
        self._queues[key].append(behavior)

    def reset(self) -> None:
        self._queues.clear()
        self.call_history.clear()

    def _next_behavior(self, request: ProviderCallRequest) -> MockBehavior:
        for key in (request.model_id, request.task.task_id, "*"):
            q = self._queues.get(key)
            if q:
                return q.popleft()
        return MockBehavior(
            scenario=MockScenario.SUCCESS,
            verification_status=self._default_verification_status,
        )

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        self.call_history.append(
            {
                "request_id": request.request_id,
                "task_id": request.task.task_id,
                "model_id": request.model_id,
                "attachment_count": len(request.attachments),
                "timeout_seconds": request.timeout_seconds,
            }
        )

        if self._custom_handler is not None:
            return self._custom_handler(request)

        behavior = self._next_behavior(request)

        if behavior.scenario == MockScenario.TIMEOUT:
            raise AITimeoutError(
                f"Mock timeout after {request.timeout_seconds}s on model '{request.model_id}'.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if behavior.scenario == MockScenario.RATE_LIMITED:
            raise AIRateLimitError(
                f"Mock rate limit (429) on model '{request.model_id}'.",
                retry_after_seconds=behavior.retry_after_seconds,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if behavior.scenario == MockScenario.TRANSIENT_ERROR:
            raise AIProviderExecutionError(
                f"Mock transient service error (503) on '{request.model_id}'.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if behavior.scenario == MockScenario.PERMANENT_ERROR:
            raise AIProviderExecutionError(
                f"Mock permanent provider error (400) on '{request.model_id}'.",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if behavior.scenario == MockScenario.MALFORMED_OUTPUT:
            return ProviderCallResult(
                output_text="{not valid json",
                structured_output=None,
                input_tokens=behavior.input_tokens,
                output_tokens=10,
                raw_model_id=request.model_id,
            )

        if behavior.scenario == MockScenario.INVALID_SCHEMA_OUTPUT:
            return ProviderCallResult(
                output_text='{"unexpected": "shape"}',
                structured_output={"unexpected": "shape"},
                input_tokens=behavior.input_tokens,
                output_tokens=12,
                raw_model_id=request.model_id,
            )

        structured = (
            behavior.custom_structured_output
            if behavior.custom_structured_output is not None
            else _default_structured_payload(
                request.task.task_id,
                request.minimized_payload,
                verification_status=behavior.verification_status,
            )
        )
        text_out = (
            behavior.custom_output_text
            if behavior.custom_output_text is not None
            else json.dumps(structured)
        )
        return ProviderCallResult(
            output_text=text_out,
            structured_output=structured,
            input_tokens=behavior.input_tokens,
            output_tokens=behavior.output_tokens,
            raw_model_id=request.model_id,
        )
