"""Stage G AI Impact Summarization Contract (Strictly Disabled by Default, Mock/Deterministic Only).

Guarantees:
- Only consumes human-verified NeedImpactRecord aggregates (never unverified deliveries).
- Passes payloads through AI Gateway privacy minimization (strips/redacts any PII).
- Stays disabled under default zero-billing settings (`AI_ENABLED=false` and
  `AI_IMPACT_SUMMARIZATION_ENABLED=false`) and degrades cleanly to a deterministic summary.
- Never sends requests to external paid/commercial providers (`allow_external_provider=False`).
- Always labels AI drafts as AI-generated and requires human officer review before publication.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.ai.dependencies import resolve_ai_gateway, resolve_user_ai_assist_enabled
from app.ai.enums import AIProviderId, DataClassification, TaskIdentifier
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import AIRequest
from app.core.config import Settings, get_settings
from app.deliveries.schemas import (
    ImpactAISummaryRequest,
    ImpactAISummaryResponse,
    NeedImpactSummaryResponse,
)
from app.deliveries.service import DeliveryService
from app.identity.contracts import AuthenticatedPrincipal


class ImpactSummarizationService:
    """Produces privacy-safe deterministic or mock-AI summaries of verified impact."""

    def __init__(
        self,
        session: Session,
        *,
        settings: Settings | None = None,
        gateway: UnifiedAIGateway | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._gateway = gateway
        self._delivery_service = DeliveryService(session, settings=self._settings)

    @staticmethod
    def _build_deterministic_summary(
        impact: NeedImpactSummaryResponse,
        *,
        max_highlights: int,
        redactions: list[str],
    ) -> tuple[str, list[str]]:
        excluded_total = sum(impact.excluded_counts.values())
        if impact.total_verified_deliveries_count == 0:
            msg = (
                "No human-verified deliveries match the selected scope yet. "
                f"({excluded_total} unverified, dispatched, failed, disputed, cancelled, or reversed deliveries excluded.)"
            )
            return (
                msg,
                [
                    "Verified deliveries included: 0",
                    f"Non-verified deliveries excluded from impact totals: {excluded_total}",
                    "Verify reported deliveries through authorized officer review before publishing impact.",
                ][:max_highlights],
            )

        summary = (
            f"Verified operational impact across {impact.total_verified_deliveries_count} "
            f"verified delivery record(s) totaling {impact.total_verified_quantity:g} delivered resource unit(s) "
            f"({impact.partial_verified_deliveries_count} partial). "
            f"{excluded_total} non-verified or reversed delivery record(s) excluded."
        )
        highlights: list[str] = [
            f"Verified deliveries: {impact.total_verified_deliveries_count} (partial: {impact.partial_verified_deliveries_count})",
            f"Total verified resource quantity: {impact.total_verified_quantity:g}",
        ]
        for cat in impact.by_category[: max(1, max_highlights - 3)]:
            safe_res, extra = redact_pii_and_secrets(cat.resource_name)
            if extra:
                redactions.extend(extra)
            highlights.append(
                f"{cat.category}: {cat.total_verified_quantity:g} {cat.unit} of {safe_res} ({cat.verified_deliveries_count} deliveries)"
            )
        highlights.append(
            f"Excluded unverified/failed/disputed/cancelled/reversed items: {excluded_total}"
        )
        return summary, highlights[:max_highlights]

    def summarize_verified_impact(
        self,
        principal: AuthenticatedPrincipal,
        payload: ImpactAISummaryRequest,
    ) -> ImpactAISummaryResponse:
        impact = self._delivery_service.get_impact_summary(
            principal,
            organization_id=payload.organization_id,
            branch_id=payload.branch_id,
            need_id=payload.need_id,
            collaboration_id=payload.collaboration_id,
            category=payload.category,
            date_from=payload.date_from,
            date_to=payload.date_to,
        )

        excluded_total = sum(impact.excluded_counts.values())
        source_ids = [r.id for r in impact.records]
        redactions: list[str] = []

        # Minimize strictly verified non-PII aggregates (zero beneficiary info, zero unverified deliveries)
        category_agg: list[dict[str, Any]] = []
        for item in impact.by_category:
            clean_res, extra = redact_pii_and_secrets(item.resource_name)
            if extra:
                redactions.extend(extra)
            category_agg.append(
                {
                    "category": item.category,
                    "resource_name": clean_res,
                    "unit": item.unit,
                    "verified_deliveries_count": item.verified_deliveries_count,
                    "total_verified_quantity": item.total_verified_quantity,
                }
            )

        need_agg: list[dict[str, Any]] = []
        for item in impact.by_need:
            clean_title, extra = redact_pii_and_secrets(item.need_title)
            if extra:
                redactions.extend(extra)
            need_agg.append(
                {
                    "need_id": str(item.need_id),
                    "need_title": clean_title,
                    "category": item.category,
                    "verified_deliveries_count": item.verified_deliveries_count,
                    "total_verified_quantity": item.total_verified_quantity,
                }
            )

        period_agg = [
            {
                "period": p.period,
                "verified_deliveries_count": p.verified_deliveries_count,
                "total_verified_quantity": p.total_verified_quantity,
            }
            for p in impact.by_period
        ]

        det_summary, det_points = self._build_deterministic_summary(
            impact,
            max_highlights=payload.max_highlights,
            redactions=redactions,
        )

        # Disabled by default unless explicit opt-in & non-production mock testing
        if (
            not self._settings.ai_enabled
            or not self._settings.ai_impact_summarization_enabled
        ):
            return ImpactAISummaryResponse(
                ai_generated=False,
                fallback_used=True,
                ai_enabled=False,
                provider_id=AIProviderId.LOCAL_DETERMINISTIC.value,
                model_id=None,
                state="ai_disabled_deterministic_fallback",
                human_review_required=True,
                publishable_without_review=False,
                summary=det_summary,
                key_points=det_points,
                source_impact_record_ids=source_ids,
                verified_deliveries_count=impact.total_verified_deliveries_count,
                excluded_unverified_count=excluded_total,
                privacy_redactions_applied=sorted(set(redactions)),
                warnings=[
                    "AI Impact Summarization is disabled by configuration; deterministic verified-only fallback returned.",
                ],
            )

        user_pref = resolve_user_ai_assist_enabled(self._session, principal.user_id)
        gateway = resolve_ai_gateway(
            settings=self._settings, db=self._session, gateway=self._gateway
        )
        ai_req = AIRequest(
            task_id=TaskIdentifier.IMPACT_SUMMARIZATION.value,
            payload={
                "verified_deliveries_count": impact.total_verified_deliveries_count,
                "partial_verified_deliveries_count": impact.partial_verified_deliveries_count,
                "total_verified_quantity": impact.total_verified_quantity,
                "excluded_unverified_count": excluded_total,
                "category_aggregates": category_agg,
                "need_aggregates": need_agg,
                "period_aggregates": period_agg,
                "source_impact_record_ids": [str(i) for i in source_ids],
            },
            data_classification=DataClassification.MINIMIZED_NON_PII,
            user_id=principal.user_id,
            user_ai_assist_enabled=user_pref,
            organization_id=payload.organization_id,
        )
        ai_resp = gateway.execute(ai_req)

        if not ai_resp.success or not ai_resp.structured_output:
            return ImpactAISummaryResponse(
                ai_generated=False,
                fallback_used=True,
                ai_enabled=True,
                provider_id=AIProviderId.LOCAL_DETERMINISTIC.value,
                model_id=None,
                state=f"fallback:{ai_resp.error_category.value if ai_resp.error_category else 'unavailable'}",
                human_review_required=True,
                publishable_without_review=False,
                summary=det_summary,
                key_points=det_points,
                source_impact_record_ids=source_ids,
                verified_deliveries_count=impact.total_verified_deliveries_count,
                excluded_unverified_count=excluded_total,
                privacy_redactions_applied=sorted(
                    set(redactions + list(ai_resp.redacted_fields))
                ),
                warnings=[
                    ai_resp.error_message
                    or "AI provider unavailable; deterministic summary returned."
                ],
            )

        out = ai_resp.structured_output
        returned_refs: list[UUID] = []
        valid_id_strs = {str(sid) for sid in source_ids}
        for raw_ref in out.get("source_impact_record_ids") or []:
            if str(raw_ref) in valid_id_strs:
                returned_refs.append(UUID(str(raw_ref)))
        if not returned_refs:
            returned_refs = source_ids

        return ImpactAISummaryResponse(
            ai_generated=True,
            fallback_used=False,
            ai_enabled=True,
            provider_id=(
                ai_resp.provider_id.value
                if ai_resp.provider_id
                else AIProviderId.MOCK.value
            ),
            model_id=ai_resp.model_id,
            state="ai_generated_pending_human_review",
            human_review_required=True,
            publishable_without_review=False,
            summary=str(out.get("summary") or det_summary),
            key_points=[str(k) for k in (out.get("key_points") or det_points)][
                : payload.max_highlights
            ],
            source_impact_record_ids=returned_refs,
            verified_deliveries_count=impact.total_verified_deliveries_count,
            excluded_unverified_count=excluded_total,
            privacy_redactions_applied=sorted(
                set(redactions + list(ai_resp.redacted_fields))
            ),
            warnings=[
                "AI-generated narrative draft must be reviewed by an authorized officer before publication."
            ],
        )
