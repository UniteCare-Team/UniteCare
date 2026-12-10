"""Unified AI Gateway implementation for UniteCare (Phase 1).

Enforces:
- Task-specific cluster routing (no universal model assumption)
- Multimodal capability verification before dispatch
- Algorithm + AI Context Verification contract for matching and clustering
- Strict zero-billing & free-tier controls
- Privacy boundary & data minimization before external provider calls
- Bounded retries, cooldowns/circuit-breaking, usage accounting, and graceful fallback
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any
from uuid import uuid4

from pydantic import ValidationError

from app.ai.accounting import CooldownManager, UsageAccountant, UsageEvent, _utcnow
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ContextVerificationStatus,
    CooldownState,
    DataClassification,
    Modality,
    ModelAvailabilityStatus,
    PricingStatus,
    TaskIdentifier,
    normalize_provider_id,
)
from app.ai.exceptions import (
    AIGatewayError,
    AIValidationError,
    sanitize_ai_error_message,
)
from app.ai.privacy import PrivacyPolicyEnforcer
from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
    ProviderRegistry,
    ProviderRuntimeConfig,
)
from app.ai.providers.cloudflare import CloudflareWorkersAIAdapter
from app.ai.providers.gemini import GeminiProviderAdapter
from app.ai.providers.groq import GroqProviderAdapter
from app.ai.providers.mock import MockAIProvider
from app.ai.providers.nvidia_nim import NvidiaNimProviderAdapter
from app.ai.providers.openrouter import OpenRouterFreeProviderAdapter
from app.ai.registry import (
    ModelRegistry,
    TaskRegistry,
    build_default_model_registry,
    build_default_task_registry,
)
from app.ai.schemas import (
    AIGatewayStatusResponse,
    AIRequest,
    AIResponse,
    AIUsageSummary,
    MatchingVerificationInput,
    MatchingVerificationOutput,
    ModelRegistryStatusItem,
    ModelSpec,
    ProviderHealthStatus,
    TaskAvailabilityItem,
    TaskConfig,
)
from app.core.config import Settings, get_settings

logger = logging.getLogger("unitecare.ai.gateway")

# Authoritative mapping from registered tasks to their dedicated Settings feature flags.
# Keeping this mapping in UnifiedAIGateway guarantees `/api/v1/ai/status` and `execute()`
# share the exact same task-enablement policy enforced by the Needs Officer services.
_TASK_SETTINGS_FLAGS: dict[str, str] = {
    TaskIdentifier.NEED_MATCHING_VERIFICATION.value: "ai_matching_verification_enabled",
    TaskIdentifier.NEED_CLUSTERING_VERIFICATION.value: "ai_cluster_verification_enabled",
    TaskIdentifier.NEED_DRAFT_ASSISTANCE.value: "ai_need_draft_assistance_enabled",
    TaskIdentifier.NEED_INTAKE_EXTRACTION.value: "ai_need_intake_extraction_enabled",
    TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value: (
        "ai_ngo_document_field_report_understanding_enabled"
    ),
    TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value: (
        "ai_ngo_document_field_report_understanding_enabled"
    ),
    TaskIdentifier.INVENTORY_ASSISTANCE.value: "ai_inventory_assistance_enabled",
    TaskIdentifier.MULTILINGUAL_TRANSLATION.value: "ai_multilingual_translation_enabled",
    TaskIdentifier.TEXT_SUMMARIZATION.value: "ai_text_summarization_enabled",
    TaskIdentifier.IMAGE_DOCUMENT_OCR.value: "ai_image_document_ocr_enabled",
    TaskIdentifier.AUDIO_SPEECH_PROCESSING.value: "ai_audio_speech_processing_enabled",
    TaskIdentifier.SEMANTIC_EMBEDDING.value: "semantic_matching_enabled",
    TaskIdentifier.IMPACT_SUMMARIZATION.value: "ai_impact_summarization_enabled",
}


class UnifiedAIGateway:
    """Centralized, task-specific, zero-billing-safe AI gateway."""

    def __init__(
        self,
        *,
        settings: Settings,
        task_registry: TaskRegistry | None = None,
        model_registry: ModelRegistry | None = None,
        provider_registry: ProviderRegistry | None = None,
        privacy_enforcer: PrivacyPolicyEnforcer | None = None,
        cooldown_manager: CooldownManager | None = None,
        accountant: UsageAccountant | None = None,
    ) -> None:
        self._settings = settings
        self._tasks = task_registry or build_default_task_registry()
        self._models = model_registry or build_default_model_registry()
        self._providers = provider_registry or ProviderRegistry()
        self._privacy = privacy_enforcer or PrivacyPolicyEnforcer()
        self._cooldowns = cooldown_manager or CooldownManager(
            failure_threshold=settings.ai_cooldown_failure_threshold,
            default_cooldown_seconds=settings.ai_cooldown_seconds,
        )
        self._accountant = accountant or UsageAccountant()

    @property
    def accounting_scope(self) -> str:
        if self._accountant.is_persistent and self._cooldowns.is_persistent:
            return "database_persistent"
        return "per_process_in_memory"

    @property
    def task_registry(self) -> TaskRegistry:
        return self._tasks

    @property
    def model_registry(self) -> ModelRegistry:
        return self._models

    @property
    def provider_registry(self) -> ProviderRegistry:
        return self._providers

    @property
    def cooldown_manager(self) -> CooldownManager:
        return self._cooldowns

    @property
    def accountant(self) -> UsageAccountant:
        return self._accountant

    def _is_task_enabled(self, task: TaskConfig) -> bool:
        disabled = {t.strip() for t in self._settings.ai_disabled_tasks if t.strip()}
        if task.task_id in disabled:
            return False
        flag_attr = _TASK_SETTINGS_FLAGS.get(task.task_id)
        if flag_attr is None:
            # Fail closed when a task lacks an explicit safety flag mapping.
            return False
        # Deferred/registry-disabled tasks (e.g. audio_speech_processing) stay
        # disabled unless both the task definition and dedicated flag are enabled.
        if not task.enabled:
            return False
        return bool(getattr(self._settings, flag_attr, False))

    def _fail_response(
        self,
        *,
        request_id: str,
        task_id: str,
        error_category: AIErrorCategory,
        error_message: str,
        human_review_required: bool = True,
        usage: AIUsageSummary | None = None,
        redacted_fields: list[str] | None = None,
    ) -> AIResponse:
        return AIResponse(
            request_id=request_id,
            task_id=task_id,
            success=False,
            provider_id=None,
            model_id=None,
            structured_output=None,
            output_text=None,
            verification_status=None,
            fallback_used=False,
            fallback_to_manual=True,
            human_review_required=human_review_required,
            error_category=error_category,
            error_message=sanitize_ai_error_message(error_message),
            usage=usage or AIUsageSummary(),
            redacted_fields=redacted_fields or [],
            provenance={
                "gateway": "unitecare_unified_ai_gateway",
                "phase": "phase_2",
                "accounting_scope": self.accounting_scope,
                "fallback_to_manual": True,
                "error_category": error_category.value,
            },
        )

    def _check_model_eligibility(
        self,
        *,
        task: TaskConfig,
        model_id: str,
        required_input_modalities: tuple[Modality, ...],
        classification: DataClassification,
        provider_id: AIProviderId | None = None,
    ) -> tuple[ModelSpec | None, AIProviderAdapter | None, AIErrorCategory | None, str]:
        disabled_models = {
            m.strip() for m in self._settings.ai_disabled_models if m.strip()
        }
        if model_id in disabled_models:
            return (
                None,
                None,
                AIErrorCategory.NO_ELIGIBLE_MODEL,
                f"Model '{model_id}' is disabled by configuration.",
            )

        spec = self._models.get(model_id, provider_id=provider_id)
        if (
            provider_id is None
            and task.allowed_providers
            and (spec is None or spec.provider_id not in task.allowed_providers)
        ):
            for allowed_prov in task.allowed_providers:
                candidate_spec = self._models.get(model_id, provider_id=allowed_prov)
                if candidate_spec is not None:
                    spec = candidate_spec
                    break
        if spec is None:
            return (
                None,
                None,
                AIErrorCategory.NO_ELIGIBLE_MODEL,
                f"Model '{model_id}' is not registered.",
            )

        if spec.is_deprecated or spec.availability_status in (
            ModelAvailabilityStatus.DEPRECATED,
            ModelAvailabilityStatus.UNAVAILABLE,
        ):
            return (
                None,
                None,
                AIErrorCategory.NO_ELIGIBLE_MODEL,
                f"Model '{model_id}' is deprecated or unavailable.",
            )

        if spec.availability_status == ModelAvailabilityStatus.REQUIRES_VERIFICATION:
            return (
                None,
                None,
                AIErrorCategory.NO_ELIGIBLE_MODEL,
                f"Model '{model_id}' requires live account/endpoint verification before use.",
            )

        if spec.supported_tasks and task.task_id not in spec.supported_tasks:
            return (
                None,
                None,
                AIErrorCategory.CAPABILITY_MISMATCH,
                f"Model '{model_id}' is not enabled for task '{task.task_id}'.",
            )

        if task.allowed_providers and spec.provider_id not in task.allowed_providers:
            return (
                None,
                None,
                AIErrorCategory.NO_ELIGIBLE_MODEL,
                f"Provider '{spec.provider_id.value}' is not eligible for task '{task.task_id}'.",
            )

        # Free-tier & strict zero-billing policy checks
        if not self._settings.ai_allow_paid_models and (
            spec.is_paid
            or not spec.is_free_tier_approved
            or spec.pricing_status != PricingStatus.VERIFIED_FREE
        ):
            return (
                None,
                None,
                AIErrorCategory.BILLING_POLICY_BLOCKED,
                f"Zero-billing policy blocks paid or unverified model '{model_id}'.",
            )

        # Modality & capability check before selecting model
        if not spec.capabilities.supports_all_modalities(
            required_input_modalities,
            task.required_output_modalities,
            requires_structured_json=task.requires_structured_json,
            requires_embeddings=task.requires_embeddings,
        ):
            return (
                None,
                None,
                AIErrorCategory.CAPABILITY_MISMATCH,
                f"Model '{model_id}' does not support required task modalities or structured output.",
            )

        adapter = self._providers.get_adapter(spec.provider_id)
        if adapter is None:
            return (
                None,
                None,
                AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                f"Provider '{spec.provider_id.value}' adapter is not registered.",
            )

        # Critical rule: Mock provider is NEVER allowed in production/staging or as production verification bypass
        if adapter.is_mock and (
            self._settings.is_production
            or self._settings.is_staging
            or not self._settings.ai_allow_mock_provider
            or (
                task.requires_context_verification
                and not task.allows_mock_in_production
                and (self._settings.is_production or self._settings.is_staging)
            )
        ):
            return (
                None,
                None,
                AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION,
                "Mock provider cannot be used when mock execution is disabled or in production/staging.",
            )

        # Explicit allowlist check for external models
        if adapter.is_external and self._settings.ai_allowed_models:
            allowed_set = {
                m.strip() for m in self._settings.ai_allowed_models if m.strip()
            }
            if spec.model_id not in allowed_set:
                return (
                    None,
                    None,
                    AIErrorCategory.BILLING_POLICY_BLOCKED,
                    f"External model '{model_id}' is not in configured AI_ALLOWED_MODELS allowlist.",
                )

        # Privacy check against model & provider
        if not self._privacy.model_allows_classification(
            model_allowed_classifications=spec.allowed_data_classifications,
            request_classification=classification,
            target_is_external=adapter.is_external,
        ):
            return (
                None,
                None,
                AIErrorCategory.PRIVACY_POLICY_BLOCKED,
                f"Privacy policy blocks '{classification.value}' data on model '{model_id}'.",
            )

        avail_ok, avail_reason = self._providers.is_available_for_dispatch(
            spec.provider_id,
            data_classification=classification,
        )
        if not avail_ok:
            return (
                None,
                None,
                AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                avail_reason or "Provider unavailable.",
            )

        # Cooldown / circuit breaker check
        if self._cooldowns.is_in_cooldown(spec.provider_id, spec.model_id):
            return (
                None,
                None,
                AIErrorCategory.PROVIDER_IN_COOLDOWN,
                f"Provider '{spec.provider_id.value}' model '{spec.model_id}' is currently in cooldown.",
            )

        # Quota accounting check
        prov_cfg = self._providers.get_config(spec.provider_id)
        prov_limit = (
            prov_cfg.daily_request_limit
            if prov_cfg is not None
            else self._settings.ai_provider_daily_request_limit
        )
        task_limit = min(
            task.max_daily_requests, self._settings.ai_task_daily_request_limit
        )
        quota_ok, quota_reason = self._accountant.check_quota(
            provider_id=spec.provider_id,
            task_id=task.task_id,
            provider_daily_limit=prov_limit,
            task_daily_limit=task_limit,
        )
        if not quota_ok:
            return (
                None,
                None,
                AIErrorCategory.QUOTA_EXHAUSTED,
                quota_reason or "Free-tier quota exhausted.",
            )

        return spec, adapter, None, ""

    def _validate_and_parse_output(
        self,
        task: TaskConfig,
        result: ProviderCallResult,
    ) -> tuple[dict[str, Any], str | None]:
        raw_obj: Any = result.structured_output
        if raw_obj is None and result.output_text is not None:
            text_stripped = result.output_text.strip()
            if task.requires_structured_json or task.requires_embeddings:
                try:
                    raw_obj = json.loads(text_stripped)
                except ValueError as exc:
                    raise AIValidationError(
                        "AI output was not valid JSON for structured task.",
                        error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                    ) from exc
            else:
                raw_obj = {"text": text_stripped}

        if not isinstance(raw_obj, dict):
            raise AIValidationError(
                "AI output payload must be a JSON object.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            )

        try:
            validated = task.output_schema.model_validate(raw_obj)
        except ValidationError as exc:
            raise AIValidationError(
                f"AI output failed schema validation for task '{task.task_id}'.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            ) from exc

        dumped = validated.model_dump(mode="json")

        # Enforce AI is assistance, not authority for context verification tasks
        if task.requires_context_verification:
            status_val = dumped.get("verification_status")
            try:
                ContextVerificationStatus(str(status_val))
            except ValueError as exc:
                raise AIValidationError(
                    "Context verification output missing valid verification_status.",
                    error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                ) from exc
            if dumped.get("human_review_required") is not True:
                raise AIValidationError(
                    "Context verification output must require human review.",
                    error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                )

        return dumped, result.output_text

    def execute(self, request: AIRequest) -> AIResponse:
        """Route, validate, execute, and account for a task-specific AI request."""
        request_id = request.correlation_id or f"ai-{uuid4().hex[:12]}"

        # 1. Master global AI kill switch
        if not self._settings.ai_enabled:
            return self._fail_response(
                request_id=request_id,
                task_id=request.task_id,
                error_category=AIErrorCategory.AI_DISABLED,
                error_message="AI gateway is disabled by backend configuration (AI_ENABLED=false).",
            )

        # 2. Respect canonical user AI preference when supplied
        if request.user_ai_assist_enabled is False:
            return self._fail_response(
                request_id=request_id,
                task_id=request.task_id,
                error_category=AIErrorCategory.USER_PREFERENCE_DISABLED,
                error_message="User AI assistance preference is disabled; manual workflow continues.",
            )

        # 3. Verify task exists
        task = self._tasks.get(request.task_id)
        if task is None:
            return self._fail_response(
                request_id=request_id,
                task_id=request.task_id,
                error_category=AIErrorCategory.TASK_NOT_FOUND,
                error_message=f"AI task '{request.task_id}' is not registered.",
            )

        # 4. Verify task is enabled
        if not self._is_task_enabled(task):
            return self._fail_response(
                request_id=request_id,
                task_id=task.task_id,
                error_category=AIErrorCategory.TASK_DISABLED,
                error_message=f"AI task '{task.task_id}' is currently disabled.",
                human_review_required=task.requires_human_review,
            )

        # 5. Validate input schema
        try:
            validated_input = task.input_schema.model_validate(request.payload)
        except ValidationError as exc:
            return self._fail_response(
                request_id=request_id,
                task_id=task.task_id,
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                error_message=f"Invalid input payload for task '{task.task_id}': {exc.errors()[0].get('msg', 'validation error')}",
                human_review_required=task.requires_human_review,
            )

        effective_classification = (
            request.data_classification or task.data_classification
        )
        required_inputs = tuple(
            dict.fromkeys(
                [
                    *task.required_input_modalities,
                    *(att.modality for att in request.attachments),
                ]
            )
        )
        attachment_bytes = sum(att.size_bytes for att in request.attachments)

        # 6. Build candidate (provider_id, model_id) sequence
        candidate_pairs = self._resolve_candidate_pairs(task=task, request=request)

        last_error_category = AIErrorCategory.NO_ELIGIBLE_MODEL
        last_error_message = f"No eligible model available for task '{task.task_id}'."
        diagnostic_reasons: list[tuple[AIErrorCategory, str]] = []
        total_attempts = 0
        fallback_used = False

        for idx, (target_provider, model_id) in enumerate(candidate_pairs):
            spec, adapter, reject_cat, reject_msg = self._check_model_eligibility(
                task=task,
                model_id=model_id,
                required_input_modalities=required_inputs,
                classification=effective_classification,
                provider_id=target_provider,
            )
            if spec is None or adapter is None:
                if reject_cat is not None:
                    diagnostic_reasons.append((reject_cat, reject_msg))
                continue

            # Enforce privacy boundary & input limits right before invoking adapter
            try:
                privacy_result = self._privacy.enforce_and_minimize(
                    payload=validated_input.model_dump(mode="json"),
                    classification=effective_classification,
                    max_input_bytes=min(
                        task.max_input_bytes, self._settings.ai_max_input_bytes
                    )
                    if not request.attachments
                    else task.max_input_bytes,
                    allow_external_provider=task.allow_external_provider,
                    target_is_external=adapter.is_external,
                    attachment_bytes_total=attachment_bytes,
                )
            except AIGatewayError as exc:
                last_error_category = exc.error_category
                last_error_message = exc.safe_message
                if exc.error_category == AIErrorCategory.INPUT_VALIDATION_ERROR:
                    return self._fail_response(
                        request_id=request_id,
                        task_id=task.task_id,
                        error_category=exc.error_category,
                        error_message=exc.safe_message,
                        human_review_required=task.requires_human_review,
                    )
                continue

            if idx > 0:
                fallback_used = True

            # Bounded retry loop per eligible model
            max_retries = min(
                task.retry_policy.max_retries, self._settings.ai_max_retries
            )
            max_tokens = min(
                task.max_output_tokens,
                spec.capabilities.max_output_tokens,
                self._settings.ai_max_output_tokens,
            )

            prov_cfg = self._providers.get_config(spec.provider_id)
            prov_limit = (
                prov_cfg.daily_request_limit
                if prov_cfg is not None
                else self._settings.ai_provider_daily_request_limit
            )
            task_limit = min(
                task.max_daily_requests, self._settings.ai_task_daily_request_limit
            )

            for attempt in range(max_retries + 1):
                reserved, reserve_reason = self._accountant.reserve_quota(
                    provider_id=spec.provider_id,
                    task_id=task.task_id,
                    provider_daily_limit=prov_limit,
                    task_daily_limit=task_limit,
                    model_id=spec.model_id,
                    request_id=request_id,
                )
                if not reserved:
                    last_error_category = AIErrorCategory.QUOTA_EXHAUSTED
                    last_error_message = (
                        reserve_reason or "Free-tier daily quota exhausted."
                    )
                    break

                total_attempts += 1
                started = time.perf_counter()
                try:
                    call_req = ProviderCallRequest(
                        request_id=request_id,
                        task=task,
                        model_id=spec.model_id,
                        minimized_payload=privacy_result.minimized_payload,
                        attachments=tuple(request.attachments),
                        timeout_seconds=min(
                            task.timeout_seconds,
                            self._settings.ai_request_timeout_seconds,
                        ),
                        max_output_tokens=max_tokens,
                        prompt_template=task.prompt_template,
                        model_spec=spec,
                    )
                    raw_res = adapter.invoke(call_req)
                    parsed_output, output_text = self._validate_and_parse_output(
                        task, raw_res
                    )
                    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)

                    self._cooldowns.record_success(spec.provider_id, spec.model_id)
                    self._accountant.record_event(
                        UsageEvent(
                            timestamp=_utcnow(),
                            request_id=request_id,
                            task_id=task.task_id,
                            provider_id=spec.provider_id,
                            model_id=spec.model_id,
                            success=True,
                            latency_ms=latency_ms,
                            input_tokens=raw_res.input_tokens,
                            output_tokens=raw_res.output_tokens,
                            fallback_used=fallback_used,
                        ),
                        count_against_quota=False,
                    )
                    logger.info(
                        "AI gateway task=%s provider=%s model=%s success=True latency_ms=%.2f fallback=%s",
                        task.task_id,
                        spec.provider_id.value,
                        spec.model_id,
                        latency_ms,
                        fallback_used,
                    )

                    ver_status: ContextVerificationStatus | None = None
                    if task.requires_context_verification and parsed_output.get(
                        "verification_status"
                    ):
                        ver_status = ContextVerificationStatus(
                            str(parsed_output["verification_status"])
                        )

                    return AIResponse(
                        request_id=request_id,
                        task_id=task.task_id,
                        success=True,
                        provider_id=spec.provider_id,
                        model_id=spec.model_id,
                        structured_output=parsed_output,
                        output_text=output_text,
                        verification_status=ver_status,
                        fallback_used=fallback_used,
                        fallback_to_manual=False,
                        human_review_required=task.requires_human_review,
                        usage=AIUsageSummary(
                            input_tokens=raw_res.input_tokens,
                            output_tokens=raw_res.output_tokens,
                            total_tokens=raw_res.input_tokens + raw_res.output_tokens,
                            latency_ms=latency_ms,
                            attempts=total_attempts,
                        ),
                        redacted_fields=list(privacy_result.redacted_fields),
                        provenance={
                            "gateway": "unitecare_unified_ai_gateway",
                            "phase": "phase_2",
                            "accounting_scope": self.accounting_scope,
                            "task_id": task.task_id,
                            "provider_id": spec.provider_id.value,
                            "model_id": spec.model_id,
                            "is_mock": adapter.is_mock,
                            "fallback_used": fallback_used,
                            "human_review_required": task.requires_human_review,
                            "data_classification": effective_classification.value,
                            "latency_ms": latency_ms,
                            "has_reasoning": raw_res.has_reasoning,
                        },
                    )
                except AIGatewayError as exc:
                    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                    last_error_category = exc.error_category
                    last_error_message = exc.safe_message
                    is_rl = exc.error_category == AIErrorCategory.RATE_LIMITED
                    is_quota = exc.error_category == AIErrorCategory.QUOTA_EXHAUSTED
                    is_billing = (
                        exc.error_category == AIErrorCategory.BILLING_POLICY_BLOCKED
                    )
                    cooldown_triggered = False
                    if not is_billing:
                        cooldown_triggered = self._cooldowns.record_failure(
                            spec.provider_id,
                            spec.model_id,
                            is_rate_limit=(is_rl or is_quota),
                            cooldown_seconds=task.cooldown_seconds,
                            retry_after_seconds=exc.retry_after_seconds,
                            reason=exc.error_category.value,
                        )
                    self._accountant.record_event(
                        UsageEvent(
                            timestamp=_utcnow(),
                            request_id=request_id,
                            task_id=task.task_id,
                            provider_id=spec.provider_id,
                            model_id=spec.model_id,
                            success=False,
                            latency_ms=latency_ms,
                            rate_limited=is_rl,
                            cooldown_triggered=cooldown_triggered,
                            fallback_used=fallback_used,
                            quota_exhausted=is_quota,
                            error_category=exc.error_category,
                        ),
                        count_against_quota=False,
                    )
                    logger.warning(
                        "AI gateway failure task=%s provider=%s model=%s category=%s cooldown=%s attempt=%d",
                        task.task_id,
                        spec.provider_id.value,
                        spec.model_id,
                        exc.error_category.value,
                        cooldown_triggered,
                        attempt + 1,
                    )

                    # Do not retry rate-limited, quota-exhausted, billing-blocked, or cooled-down models
                    should_retry = (
                        exc.retryable
                        and not is_rl
                        and not is_quota
                        and not is_billing
                        and not cooldown_triggered
                        and exc.error_category in task.retry_policy.retryable_categories
                        and attempt < max_retries
                    )
                    if should_retry:
                        backoff = min(
                            task.retry_policy.max_backoff_seconds,
                            task.retry_policy.initial_backoff_seconds * (2**attempt),
                        )
                        if backoff > 0:
                            time.sleep(backoff)
                        continue
                    break
                except Exception as exc:  # noqa: BLE001
                    latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
                    last_error_category = AIErrorCategory.TRANSIENT_ERROR
                    last_error_message = sanitize_ai_error_message(str(exc))
                    cooldown_triggered = self._cooldowns.record_failure(
                        spec.provider_id,
                        spec.model_id,
                        cooldown_seconds=task.cooldown_seconds,
                        reason="unexpected_adapter_exception",
                    )
                    self._accountant.record_event(
                        UsageEvent(
                            timestamp=_utcnow(),
                            request_id=request_id,
                            task_id=task.task_id,
                            provider_id=spec.provider_id,
                            model_id=spec.model_id,
                            success=False,
                            latency_ms=latency_ms,
                            cooldown_triggered=cooldown_triggered,
                            fallback_used=fallback_used,
                            error_category=AIErrorCategory.TRANSIENT_ERROR,
                        ),
                        count_against_quota=False,
                    )
                    break

        if (
            last_error_category == AIErrorCategory.NO_ELIGIBLE_MODEL
            and diagnostic_reasons
        ):
            priority_order = (
                AIErrorCategory.PRIVACY_POLICY_BLOCKED,
                AIErrorCategory.QUOTA_EXHAUSTED,
                AIErrorCategory.PROVIDER_IN_COOLDOWN,
                AIErrorCategory.CAPABILITY_MISMATCH,
                AIErrorCategory.BILLING_POLICY_BLOCKED,
                AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION,
                AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            )
            chosen: tuple[AIErrorCategory, str] = diagnostic_reasons[-1]
            for cat in priority_order:
                match = next(
                    (pair for pair in diagnostic_reasons if pair[0] == cat), None
                )
                if match is not None:
                    chosen = match
                    break
            last_error_category, last_error_message = chosen

        return self._fail_response(
            request_id=request_id,
            task_id=task.task_id,
            error_category=last_error_category,
            error_message=last_error_message,
            human_review_required=task.requires_human_review,
            usage=AIUsageSummary(attempts=total_attempts),
        )

    def verify_matching_candidates(
        self,
        payload: MatchingVerificationInput,
        *,
        user_ai_assist_enabled: bool | None = None,
        correlation_id: str | None = None,
    ) -> tuple[AIResponse, MatchingVerificationOutput | None]:
        """Enforce the Algorithm + AI Context Verification contract for candidate matches.

        Never allows deterministic candidates to be promoted as AI-supported matches
        without a valid structured `MatchingVerificationOutput` from an eligible
        non-bypassed verification model.
        """
        response = self.execute(
            AIRequest(
                task_id=TaskIdentifier.NEED_MATCHING_VERIFICATION.value,
                payload=payload.model_dump(mode="json"),
                data_classification=DataClassification.MINIMIZED_NON_PII,
                user_ai_assist_enabled=user_ai_assist_enabled,
                correlation_id=correlation_id,
            )
        )
        if not response.success or not response.structured_output:
            return response, None
        parsed = MatchingVerificationOutput.model_validate(response.structured_output)
        return response, parsed

    def _parse_override_target(
        self, raw_override: str
    ) -> tuple[AIProviderId | None, str]:
        cleaned = raw_override.strip()
        if "::" in cleaned:
            prov_str, model_str = cleaned.split("::", 1)
            return normalize_provider_id(prov_str), model_str.strip()
        if ":" in cleaned:
            prefix, rest = cleaned.split(":", 1)
            norm = normalize_provider_id(prefix)
            if norm is not None and rest.strip() and rest.strip() != "free":
                return norm, rest.strip()
        return None, cleaned

    def _resolve_candidate_pairs(
        self,
        *,
        task: TaskConfig,
        request: AIRequest | None = None,
    ) -> list[tuple[AIProviderId | None, str]]:
        raw_pairs: list[tuple[AIProviderId | None, str]] = []
        allow_fallback = (
            request.allow_fallback if request is not None else True
        ) and task.allow_fallback

        req_prov = request.preferred_provider if request is not None else None
        req_model = (
            (request.preferred_model or "").strip() if request is not None else ""
        )

        if req_model:
            parsed_prov, parsed_model = self._parse_override_target(req_model)
            raw_pairs.append((req_prov or parsed_prov, parsed_model))
        elif req_prov is not None:
            prov_cfg = self._providers.get_config(req_prov)
            if prov_cfg is not None and prov_cfg.default_model:
                raw_pairs.append((req_prov, prov_cfg.default_model.strip()))
            for m in (task.primary_model, *task.fallback_models):
                spec = self._models.get(m, provider_id=req_prov) or self._models.get(m)
                if spec is not None and spec.provider_id == req_prov:
                    raw_pairs.append((req_prov, m))

        if req_prov is None:
            route_cfg = self._settings.ai_task_routing.get(task.task_id)
            if isinstance(route_cfg, dict):
                r_prov = normalize_provider_id(route_cfg.get("provider"))
                r_model = str(route_cfg.get("model") or "").strip()
                if r_model:
                    raw_pairs.append((r_prov, r_model))
                elif r_prov is not None:
                    prov_cfg = self._providers.get_config(r_prov)
                    if prov_cfg is not None and prov_cfg.default_model:
                        raw_pairs.append((r_prov, prov_cfg.default_model.strip()))

            override_raw = (
                self._settings.ai_task_model_overrides.get(task.task_id) or ""
            ).strip()
            if override_raw:
                raw_pairs.append(self._parse_override_target(override_raw))

            for cfg in self._providers.list_configs():
                if (
                    cfg.enabled
                    and cfg.default_model
                    and (
                        not task.allowed_providers
                        or cfg.provider_id in task.allowed_providers
                    )
                ):
                    raw_pairs.append((cfg.provider_id, cfg.default_model.strip()))

            raw_pairs.append((None, task.primary_model))
            for fb in task.fallback_models:
                if fb:
                    raw_pairs.append((None, fb))

        seen: set[tuple[str | None, str]] = set()
        deduped: list[tuple[AIProviderId | None, str]] = []
        for prov, mid in raw_pairs:
            if not mid:
                continue
            key = (prov.value if prov else None, mid)
            if key not in seen:
                seen.add(key)
                deduped.append((prov, mid))

        if not allow_fallback and deduped:
            return deduped[:1]
        return deduped

    def _evaluate_task_availability(
        self,
        task: TaskConfig,
        *,
        user_ai_assist_enabled: bool,
    ) -> TaskAvailabilityItem:
        task_enabled = self._is_task_enabled(task)
        task_limit = min(
            task.max_daily_requests, self._settings.ai_task_daily_request_limit
        )
        task_requests = self._accountant.get_task_requests_today(task.task_id)
        task_quota_exhausted = task_requests >= task_limit
        candidate_pairs = self._resolve_candidate_pairs(task=task)
        effective_primary = (
            candidate_pairs[0][1] if candidate_pairs else task.primary_model
        )

        available = False
        unavailable_reason: str | None = None
        in_cooldown = False
        quota_exhausted = task_quota_exhausted

        if not self._settings.ai_enabled:
            unavailable_reason = AIErrorCategory.AI_DISABLED.value
        elif not user_ai_assist_enabled:
            unavailable_reason = AIErrorCategory.USER_PREFERENCE_DISABLED.value
        elif not task_enabled:
            unavailable_reason = AIErrorCategory.TASK_DISABLED.value
        elif task_quota_exhausted:
            unavailable_reason = AIErrorCategory.QUOTA_EXHAUSTED.value
        else:
            reject_cats: list[AIErrorCategory] = []
            for target_prov, model_id in candidate_pairs:
                spec, adapter, reject_cat, _ = self._check_model_eligibility(
                    task=task,
                    model_id=model_id,
                    required_input_modalities=task.required_input_modalities,
                    classification=task.data_classification,
                    provider_id=target_prov,
                )
                if spec is not None and adapter is not None:
                    available = True
                    break
                if reject_cat is not None:
                    reject_cats.append(reject_cat)

            if not available:
                if AIErrorCategory.QUOTA_EXHAUSTED in reject_cats:
                    quota_exhausted = True
                    unavailable_reason = AIErrorCategory.QUOTA_EXHAUSTED.value
                elif AIErrorCategory.PROVIDER_IN_COOLDOWN in reject_cats:
                    in_cooldown = True
                    unavailable_reason = AIErrorCategory.PROVIDER_IN_COOLDOWN.value
                elif reject_cats:
                    unavailable_reason = reject_cats[0].value
                else:
                    unavailable_reason = AIErrorCategory.NO_ELIGIBLE_MODEL.value

        return TaskAvailabilityItem(
            task_id=task.task_id,
            purpose=task.purpose,
            enabled=task_enabled,
            available=available,
            unavailable_reason=unavailable_reason,
            required_input_modalities=list(task.required_input_modalities),
            required_output_modalities=list(task.required_output_modalities),
            primary_model=effective_primary,
            allowed_providers=list(task.allowed_providers),
            requires_context_verification=task.requires_context_verification,
            requires_human_review=task.requires_human_review,
            data_classification=task.data_classification,
            requests_today=task_requests,
            daily_limit=task_limit,
            quota_exhausted=quota_exhausted,
            in_cooldown=in_cooldown,
        )

    def get_status(
        self,
        *,
        user_ai_assist_enabled: bool = True,
    ) -> AIGatewayStatusResponse:
        """Return sanitized, secret-free operational status for clients and diagnostics.

        Never executes live external HTTP health probes on status requests; relies strictly
        on local configuration, persistent quota counters, and persistent cooldown state.
        """
        providers_status: list[ProviderHealthStatus] = []
        configured_categories: list[str] = []

        disabled_models = {
            m.strip() for m in self._settings.ai_disabled_models if m.strip()
        }
        all_registered_models = self._models.list_models()
        default_models_by_provider = {
            cfg.provider_id: cfg.default_model
            for cfg in self._providers.list_configs()
            if cfg.default_model
        }

        for cfg in self._providers.list_configs():
            adapter = self._providers.get_adapter(cfg.provider_id)
            is_mock = bool(adapter.is_mock) if adapter else False
            cd_state, cd_remaining, cd_reason = self._cooldowns.get_provider_status(
                cfg.provider_id
            )
            requests_today = self._accountant.get_provider_requests_today(
                cfg.provider_id
            )
            quota_exhausted = requests_today >= cfg.daily_request_limit
            mock_blocked = is_mock and (
                self._settings.is_production
                or self._settings.is_staging
                or not self._settings.ai_allow_mock_provider
            )
            operational_available = bool(
                self._settings.ai_enabled
                and cfg.enabled
                and (cfg.api_key_configured or is_mock)
                and not mock_blocked
                and cd_state != CooldownState.OPEN
                and not quota_exhausted
            )

            last_health = "ok"
            last_err_cat: AIErrorCategory | None = None
            if not self._settings.ai_enabled:
                last_health = "ai_disabled"
                last_err_cat = AIErrorCategory.AI_DISABLED
            elif not cfg.enabled:
                last_health = "provider_disabled"
                last_err_cat = AIErrorCategory.PROVIDER_NOT_CONFIGURED
            elif mock_blocked:
                last_health = "mock_forbidden"
                last_err_cat = AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION
            elif not is_mock and not cfg.api_key_configured:
                last_health = "not_configured"
                last_err_cat = AIErrorCategory.PROVIDER_NOT_CONFIGURED
            elif cd_state == CooldownState.OPEN:
                last_health = "cooldown_open"
                last_err_cat = AIErrorCategory.PROVIDER_IN_COOLDOWN
            elif quota_exhausted:
                last_health = "quota_exhausted"
                last_err_cat = AIErrorCategory.QUOTA_EXHAUSTED

            if cfg.api_key_configured and not is_mock:
                if "external_free_tier" not in configured_categories:
                    configured_categories.append("external_free_tier")
            elif (
                is_mock
                and not mock_blocked
                and cfg.enabled
                and "mock_offline" not in configured_categories
            ):
                configured_categories.append("mock_offline")

            provider_models = [
                m.model_id
                for m in all_registered_models
                if m.provider_id == cfg.provider_id
                and not m.is_deprecated
                and m.availability_status == ModelAvailabilityStatus.AVAILABLE
                and m.pricing_status == PricingStatus.VERIFIED_FREE
                and m.model_id not in disabled_models
            ]

            providers_status.append(
                ProviderHealthStatus(
                    provider_id=cfg.provider_id,
                    enabled=cfg.enabled,
                    configured=cfg.api_key_configured,
                    is_mock=is_mock,
                    operational_available=operational_available,
                    cooldown_state=cd_state,
                    cooldown_remaining_seconds=cd_remaining,
                    last_cooldown_reason=cd_reason,
                    requests_today=requests_today,
                    daily_limit=cfg.daily_request_limit,
                    quota_exhausted=quota_exhausted,
                    default_model=cfg.default_model,
                    available_models=provider_models,
                    last_health_check=last_health,
                    last_error_category=last_err_cat,
                    base_url=cfg.base_url,
                )
            )

        models_status: list[ModelRegistryStatusItem] = []
        verified_free_count = 0
        for spec in all_registered_models:
            if spec.pricing_status == PricingStatus.VERIFIED_FREE:
                verified_free_count += 1
            eff_avail = (
                ModelAvailabilityStatus.UNAVAILABLE
                if spec.model_id in disabled_models
                else spec.availability_status
            )
            models_status.append(
                ModelRegistryStatusItem(
                    provider_id=spec.provider_id,
                    model_id=spec.model_id,
                    display_name=spec.display_name,
                    model_type=spec.model_type,
                    input_modalities=list(spec.capabilities.input_modalities),
                    output_modalities=list(spec.capabilities.output_modalities),
                    availability_status=eff_avail,
                    pricing_status=spec.pricing_status or PricingStatus.UNKNOWN,
                    is_default_for_provider=(
                        default_models_by_provider.get(spec.provider_id)
                        == spec.model_id
                    ),
                    requests_today=self._accountant.get_model_requests_today(
                        spec.provider_id, spec.model_id
                    ),
                    in_cooldown=self._cooldowns.is_in_cooldown(
                        spec.provider_id, spec.model_id
                    ),
                    context_limit=(
                        spec.capabilities.context_limit
                        or spec.capabilities.max_input_tokens
                    ),
                    last_verified_at=spec.last_verified_at,
                )
            )

        tasks_status = [
            self._evaluate_task_availability(
                t, user_ai_assist_enabled=user_ai_assist_enabled
            )
            for t in self._tasks.list_tasks()
        ]

        any_usable_provider = any(p.operational_available for p in providers_status)
        any_usable_external = any(
            p.operational_available and not p.is_mock for p in providers_status
        )

        return AIGatewayStatusResponse(
            ai_enabled=self._settings.ai_enabled,
            user_ai_assist_enabled=user_ai_assist_enabled,
            effective_ai_available=bool(
                self._settings.ai_enabled
                and user_ai_assist_enabled
                and any_usable_provider
            ),
            external_ai_available=bool(
                self._settings.ai_enabled
                and user_ai_assist_enabled
                and any_usable_external
            ),
            zero_billing_enforced=not self._settings.ai_allow_paid_models,
            allow_paid_models=self._settings.ai_allow_paid_models,
            allow_billing_upgrade=self._settings.ai_allow_billing_upgrade,
            allow_automatic_credit_purchase=self._settings.ai_allow_automatic_credit_purchase,
            environment=self._settings.environment,
            multi_instance_accounting_scope=self.accounting_scope,
            configured_provider_categories=configured_categories,
            providers=providers_status,
            model_registry_count=len(models_status),
            verified_free_model_count=verified_free_count,
            models=models_status,
            tasks=tasks_status,
        )


def build_ai_gateway(
    settings: Settings | None = None,
    *,
    mock_provider: MockAIProvider | None = None,
    cooldown_manager: CooldownManager | None = None,
    accountant: UsageAccountant | None = None,
) -> UnifiedAIGateway:
    """Build a configured `UnifiedAIGateway` from UniteCare application settings."""
    cfg = settings or get_settings()
    enabled_providers = {
        norm.value
        for p in cfg.ai_enabled_providers
        if p.strip()
        for norm in (normalize_provider_id(p),)
        if norm is not None
    }

    provider_registry = ProviderRegistry()

    # Mock provider (registered only when explicitly allowed and never in staging/prod)
    mock_allowed = (
        cfg.ai_allow_mock_provider and not cfg.is_production and not cfg.is_staging
    )
    mock_adapter = mock_provider or MockAIProvider()
    provider_registry.register(
        mock_adapter,
        ProviderRuntimeConfig(
            provider_id=AIProviderId.MOCK,
            enabled=mock_allowed,
            api_key_configured=mock_allowed,
            daily_request_limit=cfg.ai_provider_daily_request_limit,
            notes="Deterministic offline mock provider (test/dev only).",
        ),
    )

    # Live external provider adapters (all disabled by default until explicitly enabled)
    provider_registry.register(
        GroqProviderAdapter(
            api_key=cfg.groq_api_key,
            base_url=cfg.groq_base_url,
            allowed_models=cfg.ai_groq_allowed_models or None,
        ),
        ProviderRuntimeConfig(
            provider_id=AIProviderId.GROQ,
            enabled=(cfg.groq_enabled or AIProviderId.GROQ.value in enabled_providers),
            api_key_configured=bool(cfg.groq_api_key),
            base_url=cfg.groq_base_url,
            default_model=cfg.groq_default_model,
            daily_request_limit=(
                cfg.ai_groq_daily_request_limit or cfg.ai_provider_daily_request_limit
            ),
            notes="Groq free-tier OpenAI-compatible adapter (explicit allowlist).",
        ),
    )
    nvidia_deployment_mode = (
        "self_hosted_nim" if cfg.nvidia_self_hosted_enabled else "hosted_catalog"
    )
    nvidia_effective_base_url = (
        (cfg.nvidia_self_hosted_base_url or "")
        if cfg.nvidia_self_hosted_enabled
        else cfg.nvidia_base_url
    )
    nvidia_effective_key = (
        cfg.nvidia_self_hosted_api_key
        if cfg.nvidia_self_hosted_enabled
        else cfg.nvidia_nim_api_key
    )
    provider_registry.register(
        NvidiaNimProviderAdapter(
            api_key=nvidia_effective_key,
            base_url=nvidia_effective_base_url,
            allowed_models=cfg.ai_nvidia_nim_allowed_models or None,
            deployment_mode=nvidia_deployment_mode,
        ),
        ProviderRuntimeConfig(
            provider_id=AIProviderId.NVIDIA_NIM,
            enabled=(
                cfg.nvidia_enabled
                or cfg.nvidia_self_hosted_enabled
                or AIProviderId.NVIDIA_NIM.value in enabled_providers
            ),
            api_key_configured=bool(nvidia_effective_key),
            base_url=nvidia_effective_base_url,
            default_model=cfg.nvidia_default_model,
            deployment_mode=nvidia_deployment_mode,
            daily_request_limit=(
                cfg.ai_nvidia_nim_daily_request_limit
                or cfg.ai_provider_daily_request_limit
            ),
            notes="NVIDIA API Catalog multi-model adapter (one key, multiple catalog models).",
        ),
    )
    provider_registry.register(
        OpenRouterFreeProviderAdapter(
            api_key=cfg.openrouter_api_key,
            base_url=cfg.openrouter_base_url,
            allowed_models=cfg.ai_openrouter_allowed_models or None,
            site_url=cfg.ai_openrouter_site_url,
            app_name=cfg.ai_openrouter_app_name,
        ),
        ProviderRuntimeConfig(
            provider_id=AIProviderId.OPENROUTER,
            enabled=(
                cfg.openrouter_enabled
                or AIProviderId.OPENROUTER.value in enabled_providers
            ),
            api_key_configured=bool(cfg.openrouter_api_key),
            base_url=cfg.openrouter_base_url,
            default_model=cfg.openrouter_default_model,
            daily_request_limit=(
                cfg.ai_openrouter_daily_request_limit
                or cfg.ai_provider_daily_request_limit
            ),
            notes="OpenRouter explicit free-route adapter (allow_fallbacks=false).",
        ),
    )
    provider_registry.register(
        CloudflareWorkersAIAdapter(
            account_id=cfg.cloudflare_account_id,
            api_token=cfg.cloudflare_ai_api_token,
            allowed_models=cfg.ai_cloudflare_allowed_models or None,
        ),
        ProviderRuntimeConfig(
            provider_id=AIProviderId.CLOUDFLARE_WORKERS_AI,
            enabled=(
                cfg.cloudflare_enabled
                or AIProviderId.CLOUDFLARE_WORKERS_AI.value in enabled_providers
                or cfg.ai_provider.strip().lower()
                in ("cloudflare", AIProviderId.CLOUDFLARE_WORKERS_AI.value)
            ),
            api_key_configured=bool(
                cfg.cloudflare_ai_api_token and cfg.cloudflare_account_id
            ),
            base_url="https://api.cloudflare.com/client/v4",
            default_model=cfg.cloudflare_default_model,
            daily_request_limit=(
                cfg.ai_cloudflare_daily_request_limit
                or cfg.ai_provider_daily_request_limit
            ),
            notes="Cloudflare Workers AI REST adapter (10,000 free daily neurons on Free plan).",
        ),
    )
    provider_registry.register(
        GeminiProviderAdapter(
            api_key=cfg.gemini_api_key,
            allowed_models=cfg.ai_gemini_allowed_models or None,
        ),
        ProviderRuntimeConfig(
            provider_id=AIProviderId.GEMINI,
            enabled=(
                cfg.gemini_enabled
                or AIProviderId.GEMINI.value in enabled_providers
                or cfg.ai_provider.strip().lower() == AIProviderId.GEMINI.value
            ),
            api_key_configured=bool(cfg.gemini_api_key),
            base_url="https://generativelanguage.googleapis.com/v1beta",
            default_model=cfg.gemini_default_model,
            daily_request_limit=(
                cfg.ai_gemini_daily_request_limit or cfg.ai_provider_daily_request_limit
            ),
            notes="Google Gemini SDK adapter (text, multimodal OCR, & semantic embeddings).",
        ),
    )

    return UnifiedAIGateway(
        settings=cfg,
        provider_registry=provider_registry,
        cooldown_manager=cooldown_manager,
        accountant=accountant,
    )
