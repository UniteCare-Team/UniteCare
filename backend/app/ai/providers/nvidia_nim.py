"""Live NVIDIA NIM provider adapter behind UniteCare's AIProviderAdapter interface (Phase 2).

Endpoint family: https://integrate.api.nvidia.com/v1
Free-tier policy notes:
- Uses backend-only `NVIDIA_NIM_API_KEY`.
- NVIDIA's hosted developer tier on build.nvidia.com is intended for prototyping,
  development, testing, and research (not unlimited commercial production).
- Only explicitly allowlisted free-tier models registered in `ModelRegistry` may be invoked.
"""

from __future__ import annotations

from app.ai.enums import AIProviderId
from app.ai.providers.openai_compatible import OpenAICompatibleAdapter

NVIDIA_NIM_DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"

# Default verified open-weight models eligible on NVIDIA NIM developer free tier
DEFAULT_NVIDIA_NIM_APPROVED_MODELS: frozenset[str] = frozenset(
    {
        "meta/llama-3.1-8b-instruct",
        "meta/llama-3.3-70b-instruct",
    }
)


class NvidiaNimProviderAdapter(OpenAICompatibleAdapter):
    """NVIDIA NIM OpenAI-compatible chat completions adapter."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = NVIDIA_NIM_DEFAULT_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
    ) -> None:
        effective_allowed = (
            frozenset(m.strip() for m in allowed_models if str(m).strip())
            if allowed_models
            else DEFAULT_NVIDIA_NIM_APPROVED_MODELS
        )
        super().__init__(
            provider_id=AIProviderId.NVIDIA_NIM,
            base_url=base_url,
            api_key=api_key,
            allowed_models=effective_allowed,
        )
