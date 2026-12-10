"""Live Groq provider adapter behind UniteCare's AIProviderAdapter interface.

Endpoint family: https://api.groq.com/openai/v1
Free-tier policy notes:
- Uses backend-only `GROQ_API_KEY`.
- Groq enforces per-model organization-level RPM, RPD, TPM, and TPD free-tier caps.
- HTTP 429 and 413 TPM/rate-limit errors are normalized with Retry-After /
  x-ratelimit-reset-* guidance into cooldowns without secret leakage.
"""

from __future__ import annotations

import httpx2

from app.ai.enums import AIProviderId
from app.ai.providers.openai_compatible import OpenAICompatibleAdapter

GROQ_DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"

# Explicitly verified Groq free-tier allowlisted models (configurable via settings)
DEFAULT_GROQ_APPROVED_MODELS: frozenset[str] = frozenset(
    {
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-120b",
    }
)


class GroqProviderAdapter(OpenAICompatibleAdapter):
    """Groq OpenAI-compatible chat completions adapter."""

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = GROQ_DEFAULT_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
        http_client: httpx2.Client | None = None,
    ) -> None:
        effective_allowed = (
            frozenset(m.strip() for m in allowed_models if str(m).strip())
            if allowed_models
            else DEFAULT_GROQ_APPROVED_MODELS
        )
        super().__init__(
            provider_id=AIProviderId.GROQ,
            base_url=base_url or GROQ_DEFAULT_BASE_URL,
            api_key=api_key,
            allowed_models=effective_allowed,
            http_client=http_client,
        )
