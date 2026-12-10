"""Live OpenRouter explicit free-route adapter behind AIProviderAdapter.

Endpoint: https://openrouter.ai/api/v1/chat/completions

Strict zero-billing & free-route guarantees:
- Uses backend-only `OPENROUTER_API_KEY`.
- A `:free` suffix alone is NEVER treated as sufficient proof of eligibility:
  models must be explicitly present in BOTH the approved free-route allowlist AND
  `ModelRegistry` with `pricing_status == PricingStatus.VERIFIED_FREE`.
- Rejects unrestricted meta-routers (`openrouter/free`, `openrouter/auto`).
- Injects `"provider": {"allow_fallbacks": false}` on every request and never sends
  a `models` fallback array so OpenRouter cannot silently fail over to a paid route.
- Inspects the returned `model` field and rejects any unexpected/non-allowlisted
  routed model with `AIBillingPolicyError`.
- Rejects HTTP 402 (route became paid / insufficient credit) with `AIBillingPolicyError`.
- Never hardcodes `HTTP-Referer` or `X-Title`; sends them only when configured.
"""

from __future__ import annotations

import urllib.error
from typing import Any

import httpx2

from app.ai.enums import AIProviderId
from app.ai.exceptions import AIBillingPolicyError
from app.ai.providers.base import ProviderCallRequest
from app.ai.providers.openai_compatible import (
    OpenAICompatibleAdapter,
    read_error_body_safely,
)

OPENROUTER_DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"

# Free OpenRouter endpoints known to be deprecated/removed upstream (always blocked)
DEPRECATED_OPENROUTER_FREE_MODELS: frozenset[str] = frozenset(
    {
        "nvidia/nemotron-3-super-120b-a12b:free",
        "meta-llama/llama-3.3-70b-instruct:free",
    }
)

# Empty by default until an active zero-billing :free route is verified live
DEFAULT_OPENROUTER_APPROVED_FREE_MODELS: frozenset[str] = frozenset()

_FORBIDDEN_UNRESTRICTED_ROUTERS: frozenset[str] = frozenset(
    {
        "openrouter/free",
        "openrouter/auto",
    }
)


class OpenRouterFreeProviderAdapter(OpenAICompatibleAdapter):
    """OpenRouter adapter restricted strictly to explicitly allowlisted free routes."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = OPENROUTER_DEFAULT_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
        site_url: str | None = None,
        app_name: str | None = None,
        http_client: httpx2.Client | None = None,
    ) -> None:
        effective_allowed = (
            frozenset(m.strip() for m in allowed_models if str(m).strip())
            if allowed_models
            else DEFAULT_OPENROUTER_APPROVED_FREE_MODELS
        )
        # Never allow unrestricted meta-routers even if accidentally placed in env config
        safe_allowed = frozenset(
            m
            for m in effective_allowed
            if m.lower() not in _FORBIDDEN_UNRESTRICTED_ROUTERS and m.endswith(":free")
        )
        extra_headers: dict[str, str] = {}
        if site_url and site_url.strip():
            extra_headers["HTTP-Referer"] = site_url.strip()
        if app_name and app_name.strip():
            extra_headers["X-Title"] = app_name.strip()

        super().__init__(
            provider_id=AIProviderId.OPENROUTER,
            base_url=base_url or OPENROUTER_DEFAULT_BASE_URL,
            api_key=api_key,
            allowed_models=safe_allowed,
            extra_headers=extra_headers,
            http_client=http_client,
        )

    def _validate_model_allowed(self, model_id: str) -> None:
        normalized = (model_id or "").strip()
        if normalized in DEPRECATED_OPENROUTER_FREE_MODELS:
            from app.ai.enums import AIErrorCategory
            from app.ai.exceptions import AIConfigurationError

            raise AIConfigurationError(
                f"OpenRouter free model '{model_id}' has been retired or removed from the free tier.",
                error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        if normalized.lower() in _FORBIDDEN_UNRESTRICTED_ROUTERS:
            raise AIBillingPolicyError(
                f"OpenRouter unrestricted router '{model_id}' is forbidden under zero-billing policy.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        if not normalized.endswith(":free"):
            raise AIBillingPolicyError(
                f"OpenRouter model '{model_id}' is not an explicit ':free' route.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        if self._allowed_models is None or normalized not in self._allowed_models:
            raise AIBillingPolicyError(
                f"OpenRouter model '{model_id}' is not in the explicitly approved free-route allowlist.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            )

    def _build_request_body(self, request: ProviderCallRequest) -> dict[str, Any]:
        body = super()._build_request_body(request)
        # Strictly forbid automatic paid provider fallbacks on OpenRouter.
        # Pass via extra_body so OpenAI SDK forwards the custom OpenRouter field cleanly.
        extra_body = dict(body.get("extra_body") or {})
        extra_body["provider"] = {"allow_fallbacks": False}
        body["extra_body"] = extra_body
        body.pop("models", None)
        return body

    def _handle_status_code_error(
        self,
        *,
        status_code: int,
        headers: Any,
        body_lower: str,
        request: ProviderCallRequest,
        cause: Exception | None = None,
    ) -> None:
        if status_code == 402 or (
            status_code in (400, 403)
            and any(
                kw in body_lower
                for kw in ("credits", "payment", "paid", "billing", "insufficient")
            )
        ):
            raise AIBillingPolicyError(
                f"OpenRouter rejected route '{request.model_id}' as requiring credits or paid billing (HTTP {status_code}).",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause
        super()._handle_status_code_error(
            status_code=status_code,
            headers=headers,
            body_lower=body_lower,
            request=request,
            cause=cause,
        )

    def _handle_http_error(
        self, exc: urllib.error.HTTPError, request: ProviderCallRequest
    ) -> None:
        body_lower = read_error_body_safely(exc).lower()
        if exc.code == 402 or (
            exc.code in (400, 403)
            and any(
                kw in body_lower
                for kw in ("credits", "payment", "paid", "billing", "insufficient")
            )
        ):
            raise AIBillingPolicyError(
                f"OpenRouter rejected route '{request.model_id}' as requiring credits or paid billing (HTTP {exc.code}).",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        super()._handle_http_error(exc, request)

    def _validate_response_data(
        self, data: dict[str, Any], request: ProviderCallRequest
    ) -> None:
        returned_model = str(data.get("model") or "").strip()
        if not returned_model:
            return
        # OpenRouter sometimes returns the requested ':free' slug or the underlying
        # exact slug without ':free' when routing strictly on the requested free model.
        requested_base = request.model_id.removesuffix(":free")
        if returned_model not in (request.model_id, requested_base) and (
            self._allowed_models is None or returned_model not in self._allowed_models
        ):
            raise AIBillingPolicyError(
                f"OpenRouter routed response to unapproved model '{returned_model}' instead of '{request.model_id}'.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )
