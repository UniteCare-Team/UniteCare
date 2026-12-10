"""Live NVIDIA API Catalog / hosted NIM multi-model adapter behind AIProviderAdapter.

Endpoint family: https://integrate.api.nvidia.com/v1

Multi-model architecture:
- Uses ONE backend-only `NVIDIA_API_KEY` (alias `NVIDIA_NIM_API_KEY`) and ONE base URL.
- Routes any verified, allowlisted NVIDIA API Catalog model ID per request via the
  official `openai` Python SDK (`OpenAI(base_url=..., api_key=...)`).
- Never requires one API key or provider adapter per NVIDIA model.
- Supports optional, non-prerequisite hosted catalog listing (`discover_hosted_models`)
  without assuming `GET /v1/models` enumerates the entire NVIDIA API Catalog.
- Isolates hosted API Catalog configuration from any future self-hosted NIM endpoint.
"""

from __future__ import annotations

from typing import Any

import httpx2

from app.ai.enums import AIErrorCategory, AIProviderId
from app.ai.exceptions import AIConfigurationError, sanitize_ai_error_message
from app.ai.providers.openai_compatible import OpenAICompatibleAdapter

NVIDIA_NIM_DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Active NVIDIA API Catalog / NIM endpoints (hosted accounts use finite trial credits)
DEFAULT_NVIDIA_NIM_APPROVED_MODELS: frozenset[str] = frozenset(
    {
        "nvidia/nemotron-3-nano-30b-a3b",
        "nvidia/nemotron-3-super-120b-a12b",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    }
)

# Models deprecated on build.nvidia.com serverless catalog or retired (always blocked)
DEPRECATED_NVIDIA_MODELS: frozenset[str] = frozenset(
    {
        "meta/llama-3.1-8b-instruct",
        "meta/llama-3.3-70b-instruct",
        "deepseek-ai/deepseek-v4-flash",
    }
)


class NvidiaNimProviderAdapter(OpenAICompatibleAdapter):
    """Single NVIDIA provider adapter supporting multiple curated NVIDIA API Catalog models."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = NVIDIA_NIM_DEFAULT_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
        deployment_mode: str = "hosted_catalog",
        http_client: httpx2.Client | None = None,
    ) -> None:
        effective_allowed = (
            frozenset(m.strip() for m in allowed_models if str(m).strip())
            if allowed_models
            else DEFAULT_NVIDIA_NIM_APPROVED_MODELS
        )
        self._deployment_mode = deployment_mode
        super().__init__(
            provider_id=AIProviderId.NVIDIA_NIM,
            base_url=base_url or NVIDIA_NIM_DEFAULT_BASE_URL,
            api_key=api_key,
            allowed_models=effective_allowed,
            http_client=http_client,
        )

    @property
    def deployment_mode(self) -> str:
        return self._deployment_mode

    def _validate_model_allowed(self, model_id: str) -> None:
        normalized = (model_id or "").strip()
        if normalized in DEPRECATED_NVIDIA_MODELS:
            raise AIConfigurationError(
                f"NVIDIA model '{model_id}' is deprecated/transitioned and blocked by policy.",
                error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        super()._validate_model_allowed(normalized)

    def discover_hosted_models(self, *, timeout_seconds: float = 5.0) -> dict[str, Any]:
        """Optional diagnostic helper calling `GET /v1/models` with safe error handling.

        Never used as a prerequisite for model execution and never auto-enables models,
        since hosted NVIDIA API Catalog `/v1/models` may not list every catalog endpoint.
        """
        if not self._api_key:
            return {
                "available": False,
                "deployment_mode": self._deployment_mode,
                "discovered_model_ids": [],
                "error_category": AIErrorCategory.PROVIDER_NOT_CONFIGURED.value,
                "message": "NVIDIA API key is not configured.",
            }
        client = self._create_sdk_client(timeout_seconds=timeout_seconds)
        try:
            page = client.models.list()
            raw_items = getattr(page, "data", None) or []
            ids = sorted(
                {
                    str(getattr(item, "id", "")).strip()
                    for item in raw_items
                    if getattr(item, "id", None)
                }
            )
            return {
                "available": True,
                "deployment_mode": self._deployment_mode,
                "discovered_model_ids": ids,
                "error_category": None,
                "note": (
                    "Curated ModelRegistry remains authoritative; hosted /v1/models "
                    "does not guarantee free-tier pricing or full catalog coverage."
                ),
            }
        except Exception as exc:  # noqa: BLE001
            safe = sanitize_ai_error_message(
                str(exc).replace(self._api_key, "***") if self._api_key else str(exc)
            )
            return {
                "available": False,
                "deployment_mode": self._deployment_mode,
                "discovered_model_ids": [],
                "error_category": AIErrorCategory.TRANSIENT_ERROR.value,
                "message": safe,
            }

    def health_check(self) -> dict[str, Any]:
        base = super().health_check()
        base["deployment_mode"] = self._deployment_mode
        base["base_url"] = self._base_url
        return base
