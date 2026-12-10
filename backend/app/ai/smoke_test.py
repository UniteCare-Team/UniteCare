"""Temporary staging-only smoke-test service for independent AI provider checks.

This module intentionally bypasses the operational ``AI_ENABLED`` gate ONLY for
an explicit, Platform-Admin-triggered, non-production, single-provider synthetic
probe. It never enables operational AI tasks, never mutates ``AI_ENABLED``,
never retries, and never falls back to another provider or model.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime

from app.ai.enums import AIErrorCategory, AIProviderId, DataClassification, Modality
from app.ai.exceptions import AIGatewayError
from app.ai.providers.base import ProviderCallRequest, ProviderRegistry
from app.ai.registry import ModelRegistry, build_default_model_registry
from app.ai.schemas import (
    AISmokeTestRequest,
    AISmokeTestResponse,
    RetryPolicy,
    TaskConfig,
)
from app.core.config import Settings

SMOKE_TEST_ALLOWLIST: dict[AIProviderId, str] = {
    AIProviderId.GROQ: "llama-3.3-70b-versatile",
    AIProviderId.GEMINI: "gemini-2.5-flash",
    AIProviderId.OPENROUTER: "meta-llama/llama-3.3-70b-instruct:free",
    AIProviderId.NVIDIA_NIM: "meta/llama-3.1-8b-instruct",
    AIProviderId.CLOUDFLARE_WORKERS_AI: "@cf/meta/llama-3.1-8b-instruct",
}

SMOKE_TEST_PROMPT = "Respond with exactly: OK"
SMOKE_TEST_TIMEOUT_SECONDS = 8.0
SMOKE_TEST_MAX_OUTPUT_TOKENS = 16


class SmokeTestRejectedError(ValueError):
    """Raised when a smoke-test request violates environment or allowlist rules."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _build_synthetic_task(provider_id: AIProviderId, model_id: str) -> TaskConfig:
    return TaskConfig(
        task_id="staging_smoke_test",
        purpose="Temporary staging-only synthetic provider smoke test",
        input_schema=AISmokeTestRequest,
        output_schema=AISmokeTestResponse,
        primary_model=model_id,
        fallback_models=(),
        allowed_providers=(provider_id,),
        required_input_modalities=(Modality.TEXT,),
        required_output_modalities=(Modality.TEXT,),
        requires_structured_json=False,
        max_output_tokens=SMOKE_TEST_MAX_OUTPUT_TOKENS,
        timeout_seconds=SMOKE_TEST_TIMEOUT_SECONDS,
        retry_policy=RetryPolicy(max_retries=0),
        allows_mock_in_production=False,
        requires_context_verification=False,
    )


def run_provider_smoke_test(
    *,
    provider_id: AIProviderId,
    model_id: str,
    settings: Settings,
    provider_registry: ProviderRegistry,
    model_registry: ModelRegistry | None = None,
) -> AISmokeTestResponse:
    """Execute a single bounded synthetic smoke test against one allowlisted provider/model."""
    if not settings.is_staging:
        raise SmokeTestRejectedError(
            "AI smoke test is only available in staging.",
            status_code=403,
        )

    expected_model = SMOKE_TEST_ALLOWLIST.get(provider_id)
    if expected_model is None or model_id != expected_model:
        raise SmokeTestRejectedError(
            f"Provider/model pair '{provider_id.value}:{model_id}' is not allowlisted for smoke testing.",
            status_code=400,
        )

    registry = model_registry or build_default_model_registry()
    spec = registry.get(model_id)
    if spec is None:
        raise SmokeTestRejectedError(
            f"Model '{model_id}' is not registered.",
            status_code=400,
        )

    if spec.provider_id != provider_id:
        raise SmokeTestRejectedError(
            f"Model '{model_id}' does not belong to provider '{provider_id.value}'.",
            status_code=400,
        )

    if spec.is_deprecated:
        raise SmokeTestRejectedError(
            f"Model '{model_id}' is deprecated.",
            status_code=400,
        )

    if spec.is_paid or not spec.is_free_tier_approved:
        raise SmokeTestRejectedError(
            f"Zero-billing policy blocks paid or unapproved model '{model_id}'.",
            status_code=400,
        )

    if settings.ai_allowed_models:
        allowed_set = {m.strip() for m in settings.ai_allowed_models if m.strip()}
        if spec.model_id not in allowed_set:
            raise SmokeTestRejectedError(
                f"Model '{model_id}' is not in configured AI_ALLOWED_MODELS allowlist.",
                status_code=400,
            )

    adapter = provider_registry.get_adapter(provider_id)
    if adapter is None:
        raise SmokeTestRejectedError(
            f"Provider '{provider_id.value}' adapter is not registered.",
            status_code=400,
        )

    if adapter.is_mock:
        raise SmokeTestRejectedError(
            "Mock provider cannot be used for external provider smoke testing.",
            status_code=400,
        )

    avail_ok, avail_reason = provider_registry.is_available_for_dispatch(
        provider_id,
        data_classification=DataClassification.PUBLIC,
    )
    if not avail_ok:
        raise SmokeTestRejectedError(
            avail_reason or f"Provider '{provider_id.value}' is not available for dispatch.",
            status_code=400,
        )

    request_id = f"smoke-{uuid.uuid4().hex[:12]}"
    task = _build_synthetic_task(provider_id, model_id)
    call_request = ProviderCallRequest(
        request_id=request_id,
        task=task,
        model_id=model_id,
        minimized_payload={
            "classification": DataClassification.PUBLIC.value,
            "prompt": SMOKE_TEST_PROMPT,
        },
        timeout_seconds=SMOKE_TEST_TIMEOUT_SECONDS,
        max_output_tokens=SMOKE_TEST_MAX_OUTPUT_TOKENS,
        prompt_template=SMOKE_TEST_PROMPT,
    )

    started = time.monotonic()
    timestamp = datetime.now(UTC).isoformat()
    try:
        result = adapter.invoke(call_request)
        latency_ms = int((time.monotonic() - started) * 1000)
        preview = (result.output_text or "").strip()[:120] or None
        return AISmokeTestResponse(
            request_id=request_id,
            provider_id=provider_id,
            model_id=model_id,
            status="ok",
            environment=settings.environment,
            ai_enabled=settings.ai_enabled,
            latency_ms=latency_ms,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            output_preview=preview,
            error_category=None,
            error_message=None,
            timestamp=timestamp,
        )
    except AIGatewayError as exc:
        latency_ms = int((time.monotonic() - started) * 1000)
        return AISmokeTestResponse(
            request_id=request_id,
            provider_id=provider_id,
            model_id=model_id,
            status="failed",
            environment=settings.environment,
            ai_enabled=settings.ai_enabled,
            latency_ms=latency_ms,
            error_category=exc.error_category,
            error_message=str(exc)[:200],
            timestamp=timestamp,
        )
    except Exception as exc:  # noqa: BLE001  # pragma: no cover - defensive fallback
        latency_ms = int((time.monotonic() - started) * 1000)
        return AISmokeTestResponse(
            request_id=request_id,
            provider_id=provider_id,
            model_id=model_id,
            status="failed",
            environment=settings.environment,
            ai_enabled=settings.ai_enabled,
            latency_ms=latency_ms,
            error_category=AIErrorCategory.PROVIDER_ERROR,
            error_message=type(exc).__name__,
            timestamp=timestamp,
        )
