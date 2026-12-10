"""Controlled, manually invoked, single-request synthetic smoke test for UniteCare AI providers.

Safety invariants:
- Requires explicit `provider` and `model` selection.
- Requires the provider to be explicitly enabled AND have a backend secret configured.
- Requires the model to be registered in `ModelRegistry` with `pricing_status == verified_free`
  and `availability_status == available` (blocks `paid`, `unknown`, `not_available`, deprecated).
- Uses synthetic non-PII text only; enforces `PrivacyPolicyEnforcer` and aborts if any
  PII/secret redaction or restricted marker is detected.
- Executes ONE request only (`max_retries=0`, no fallback, strict timeout & token caps).
- Never enables global `AI_ENABLED`, never activates operational tasks, and never exposes API keys.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.ai.accounting import UsageEvent
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    Modality,
    ModelAvailabilityStatus,
    PricingStatus,
    normalize_provider_id,
)
from app.ai.exceptions import AIGatewayError, sanitize_ai_error_message
from app.ai.gateway import UnifiedAIGateway, build_ai_gateway
from app.ai.privacy import PrivacyPolicyEnforcer
from app.ai.providers.base import ProviderCallRequest
from app.ai.schemas import (
    AIUsageSummary,
    RetryPolicy,
    SummarizationInput,
    SummarizationOutput,
    TaskConfig,
)
from app.core.config import Settings, get_settings

DEFAULT_SYNTHETIC_SMOKE_PROMPT = (
    "Synthetic readiness check: Summarize that 5 clean water kits were requested "
    "for Sector 1 in a training drill. Do not invent additional numbers."
)
MAX_SMOKE_TIMEOUT_SECONDS = 15.0
MAX_SMOKE_OUTPUT_TOKENS = 128


class SmokeTestRequest(BaseModel):
    """Explicit single-provider, single-model synthetic smoke test request."""

    provider: str = Field(..., min_length=2, max_length=64)
    model: str = Field(..., min_length=2, max_length=128)
    synthetic_prompt: str = Field(
        default=DEFAULT_SYNTHETIC_SMOKE_PROMPT,
        min_length=10,
        max_length=500,
    )
    timeout_seconds: float = Field(default=8.0, ge=1.0, le=MAX_SMOKE_TIMEOUT_SECONDS)
    max_output_tokens: int = Field(default=64, ge=16, le=MAX_SMOKE_OUTPUT_TOKENS)
    synthetic_data_confirmed: Literal[True] = True


class SmokeTestResult(BaseModel):
    """Non-secret diagnostic output of a single controlled smoke test."""

    success: bool
    provider_id: str
    model_id: str
    pricing_status: str = PricingStatus.UNKNOWN.value
    synthetic_only: bool = True
    global_ai_enabled_unchanged: bool = True
    usage: AIUsageSummary = Field(default_factory=AIUsageSummary)
    error_category: AIErrorCategory | None = None
    error_message: str | None = None
    output_preview: str | None = None


def run_controlled_provider_smoke_test(
    request: SmokeTestRequest,
    *,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
) -> SmokeTestResult:
    """Execute exactly ONE synthetic request against an explicitly enabled verified-free model.

    Does NOT mutate `settings.ai_enabled` or operational task flags.
    """
    cfg = settings or get_settings()
    if cfg.is_production:
        return SmokeTestResult(
            success=False,
            provider_id=request.provider.strip(),
            model_id=request.model.strip(),
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            error_message="Controlled AI smoke tests are forbidden in production environments.",
        )

    gw = gateway or build_ai_gateway(settings=cfg)

    provider_id = normalize_provider_id(request.provider)
    model_id = request.model.strip()

    if provider_id is None or provider_id in (
        AIProviderId.MOCK,
        AIProviderId.LOCAL_DETERMINISTIC,
    ):
        return SmokeTestResult(
            success=False,
            provider_id=request.provider.strip(),
            model_id=model_id,
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            error_message=(
                f"Provider '{request.provider}' is not an external live provider eligible for smoke testing."
            ),
        )

    prov_cfg = gw.provider_registry.get_config(provider_id)
    adapter = gw.provider_registry.get_adapter(provider_id)
    if prov_cfg is None or adapter is None:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            error_message=f"Provider '{provider_id.value}' is not registered.",
        )

    if not prov_cfg.enabled:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            error_message=f"Provider '{provider_id.value}' is disabled; enable it explicitly before smoke testing.",
        )

    if not prov_cfg.api_key_configured:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            error_message=f"Provider '{provider_id.value}' backend secret is not configured.",
        )

    disabled_models = {m.strip() for m in cfg.ai_disabled_models if m.strip()}
    if model_id in disabled_models:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
            error_message=f"Model '{model_id}' is disabled by configuration.",
        )

    spec = gw.model_registry.get(model_id, provider_id=provider_id)
    if spec is None:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
            error_message=(
                f"Model '{model_id}' is not in the curated registry for '{provider_id.value}'."
            ),
        )

    if (
        spec.is_deprecated
        or spec.availability_status != ModelAvailabilityStatus.AVAILABLE
    ):
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            pricing_status=(spec.pricing_status or PricingStatus.UNKNOWN).value,
            error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
            error_message=(
                f"Model '{model_id}' availability is '{spec.availability_status.value}'; cannot run live smoke test."
            ),
        )

    if (
        spec.is_paid
        or not spec.is_free_tier_approved
        or spec.pricing_status != PricingStatus.VERIFIED_FREE
    ):
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            pricing_status=(spec.pricing_status or PricingStatus.UNKNOWN).value,
            error_category=AIErrorCategory.BILLING_POLICY_BLOCKED,
            error_message=(
                f"Zero-billing smoke-test gate rejected '{model_id}': pricing_status must be 'verified_free'."
            ),
        )

    if not spec.capabilities.supports_all_modalities(
        (Modality.TEXT,),
        (Modality.TEXT,),
        requires_structured_json=False,
        requires_embeddings=spec.capabilities.supports_embeddings,
    ):
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            pricing_status=spec.pricing_status.value,
            error_category=AIErrorCategory.CAPABILITY_MISMATCH,
            error_message=f"Model '{model_id}' does not support synthetic text smoke-test execution.",
        )

    # Privacy check: reject any non-synthetic PII/secret patterns
    enforcer = PrivacyPolicyEnforcer()
    try:
        privacy_res = enforcer.enforce_and_minimize(
            payload={"source_text": request.synthetic_prompt, "max_bullets": 1},
            classification=DataClassification.MINIMIZED_NON_PII,
            max_input_bytes=2048,
            allow_external_provider=True,
            target_is_external=True,
        )
    except AIGatewayError as exc:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            pricing_status=spec.pricing_status.value,
            error_category=exc.error_category,
            error_message=exc.safe_message,
        )

    if privacy_res.redacted_fields:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=model_id,
            pricing_status=spec.pricing_status.value,
            error_category=AIErrorCategory.PRIVACY_POLICY_BLOCKED,
            error_message="Smoke test aborted: prompt contained PII or secret-like patterns; synthetic data only.",
        )

    smoke_task = TaskConfig(
        task_id="controlled_smoke_test",
        purpose="Single-request synthetic provider connectivity check.",
        required_input_modalities=(Modality.TEXT,),
        required_output_modalities=(
            (Modality.EMBEDDING,)
            if spec.capabilities.supports_embeddings
            else (Modality.TEXT,)
        ),
        requires_structured_json=False,
        requires_embeddings=spec.capabilities.supports_embeddings,
        input_schema=SummarizationInput,
        output_schema=SummarizationOutput,
        primary_model=model_id,
        allowed_providers=(provider_id,),
        prompt_template="Respond concisely in one plain-text sentence confirming synthetic check.",
        max_input_bytes=2048,
        max_output_tokens=min(
            request.max_output_tokens,
            MAX_SMOKE_OUTPUT_TOKENS,
            spec.capabilities.max_output_tokens,
        ),
        timeout_seconds=min(request.timeout_seconds, MAX_SMOKE_TIMEOUT_SECONDS),
        retry_policy=RetryPolicy(max_retries=0),
        allow_fallback=False,
        enabled=True,
    )

    payload = (
        {"text": request.synthetic_prompt, "output_dimensionality": 128}
        if spec.capabilities.supports_embeddings
        else privacy_res.minimized_payload
    )

    call_req = ProviderCallRequest(
        request_id=f"smoke-{provider_id.value}",
        task=smoke_task,
        model_id=spec.model_id,
        minimized_payload=payload,
        timeout_seconds=smoke_task.timeout_seconds,
        max_output_tokens=smoke_task.max_output_tokens,
        prompt_template=smoke_task.prompt_template,
        model_spec=spec,
    )

    reserved, reserve_reason = gw.accountant.reserve_quota(
        provider_id=provider_id,
        task_id=smoke_task.task_id,
        provider_daily_limit=prov_cfg.daily_request_limit,
        task_daily_limit=min(
            smoke_task.max_daily_requests, cfg.ai_task_daily_request_limit
        ),
        model_id=spec.model_id,
        request_id=call_req.request_id,
    )
    if not reserved:
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=spec.model_id,
            pricing_status=spec.pricing_status.value,
            error_category=AIErrorCategory.QUOTA_EXHAUSTED,
            error_message=reserve_reason or "Free-tier daily quota exhausted.",
        )

    started = time.perf_counter()
    try:
        res = adapter.invoke(call_req)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        preview = (res.output_text or "").strip()
        if not preview and res.structured_output is not None:
            preview = "[structured output received]"
        if len(preview) > 160:
            preview = preview[:157] + "..."
        gw.accountant.record_event(
            UsageEvent(
                timestamp=datetime.now(UTC),
                request_id=call_req.request_id,
                task_id=smoke_task.task_id,
                provider_id=provider_id,
                model_id=spec.model_id,
                success=True,
                latency_ms=latency_ms,
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
            ),
            count_against_quota=False,
        )
        return SmokeTestResult(
            success=True,
            provider_id=provider_id.value,
            model_id=spec.model_id,
            pricing_status=spec.pricing_status.value,
            usage=AIUsageSummary(
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
                total_tokens=res.input_tokens + res.output_tokens,
                latency_ms=latency_ms,
                attempts=1,
            ),
            output_preview=preview or None,
        )
    except AIGatewayError as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        gw.accountant.record_event(
            UsageEvent(
                timestamp=datetime.now(UTC),
                request_id=call_req.request_id,
                task_id=smoke_task.task_id,
                provider_id=provider_id,
                model_id=spec.model_id,
                success=False,
                latency_ms=latency_ms,
                rate_limited=(exc.error_category == AIErrorCategory.RATE_LIMITED),
                error_category=exc.error_category,
            ),
            count_against_quota=False,
        )
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=spec.model_id,
            pricing_status=spec.pricing_status.value,
            usage=AIUsageSummary(latency_ms=latency_ms, attempts=1),
            error_category=exc.error_category,
            error_message=exc.safe_message,
        )
    except Exception as exc:  # noqa: BLE001
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        gw.accountant.record_event(
            UsageEvent(
                timestamp=datetime.now(UTC),
                request_id=call_req.request_id,
                task_id=smoke_task.task_id,
                provider_id=provider_id,
                model_id=spec.model_id,
                success=False,
                latency_ms=latency_ms,
                error_category=AIErrorCategory.TRANSIENT_ERROR,
            ),
            count_against_quota=False,
        )
        return SmokeTestResult(
            success=False,
            provider_id=provider_id.value,
            model_id=spec.model_id,
            pricing_status=spec.pricing_status.value,
            usage=AIUsageSummary(latency_ms=latency_ms, attempts=1),
            error_category=AIErrorCategory.TRANSIENT_ERROR,
            error_message=sanitize_ai_error_message(str(exc)),
        )
