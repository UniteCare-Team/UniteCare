"""Reusable OpenAI-compatible and external provider adapter foundations (Phase 1).

Phase 1 posture:
- Isolates provider transport details behind `AIProviderAdapter`.
- All external providers are disabled unless explicitly enabled, configured with
  backend-only credentials, and backed by an explicit free-tier model allowlist.
- Automated tests must NEVER trigger real network requests.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from app.ai.enums import AIErrorCategory, AIProviderId
from app.ai.exceptions import (
    AIConfigurationError,
    AIProviderExecutionError,
    AIRateLimitError,
    AITimeoutError,
)
from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
)


def _parse_retry_after(headers: Any) -> float | None:
    if headers is None:
        return None
    raw = headers.get("Retry-After") if hasattr(headers, "get") else None
    if not raw:
        return None
    try:
        val = float(str(raw).strip())
        return val if val > 0 else None
    except ValueError:
        return None


class OpenAICompatibleAdapter(AIProviderAdapter):
    """Reusable adapter foundation for OpenAI-compatible chat completion APIs.

    Intended for Phase 2 integration with NVIDIA NIM, Groq, and OpenRouter
    free-tier allowlisted models. Disabled by default in Phase 1.
    """

    is_mock = False
    is_external = True

    def __init__(
        self,
        *,
        provider_id: AIProviderId,
        base_url: str,
        api_key: str | None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.provider_id = provider_id
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._extra_headers = dict(extra_headers or {})

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        if not self._api_key:
            raise AIConfigurationError(
                f"Provider '{self.provider_id.value}' API key is not configured.",
                error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        url = f"{self._base_url}/chat/completions"
        messages = [
            {
                "role": "system",
                "content": request.prompt_template
                or "Return concise, accurate structured JSON without inventing facts.",
            },
            {
                "role": "user",
                "content": json.dumps(request.minimized_payload, ensure_ascii=False),
            },
        ]
        body: dict[str, Any] = {
            "model": request.model_id,
            "messages": messages,
            "max_tokens": request.max_output_tokens,
            "temperature": 0.1,
        }
        if request.task.requires_structured_json:
            body["response_format"] = {"type": "json_object"}

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            **self._extra_headers,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=request.timeout_seconds) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            retry_after = _parse_retry_after(exc.headers)
            if exc.code == 429:
                raise AIRateLimitError(
                    f"Provider '{self.provider_id.value}' returned HTTP 429 rate limit.",
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            if exc.code >= 500 or exc.code == 408:
                raise AIProviderExecutionError(
                    f"Provider '{self.provider_id.value}' transient HTTP {exc.code}.",
                    error_category=AIErrorCategory.TRANSIENT_ERROR,
                    retryable=True,
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' returned HTTP {exc.code}.",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except TimeoutError as exc:
            raise AITimeoutError(
                f"Provider '{self.provider_id.value}' request timed out.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        choices = data.get("choices") or []
        content = ""
        if choices:
            content = str((choices[0].get("message") or {}).get("content") or "")
        usage = data.get("usage") or {}
        return ProviderCallResult(
            output_text=content,
            structured_output=None,
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            raw_model_id=str(data.get("model") or request.model_id),
        )


class StubExternalProviderAdapter(AIProviderAdapter):
    """Phase 1 placeholder adapter for future provider integrations (e.g. Cloudflare Workers AI / Gemini).

    Guarantees explicit controlled failure until Phase 2 implements the live transport.
    """

    is_mock = False
    is_external = True

    def __init__(self, *, provider_id: AIProviderId) -> None:
        self.provider_id = provider_id

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        raise AIConfigurationError(
            f"Provider '{self.provider_id.value}' gateway adapter is reserved for Phase 2 activation.",
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            provider_id=self.provider_id.value,
            model_id=request.model_id,
        )
