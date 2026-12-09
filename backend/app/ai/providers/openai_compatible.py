"""Reusable OpenAI-compatible HTTP transport and error normalization for AI providers (Phase 2).

Guarantees:
- Isolates HTTP request/response formatting behind `AIProviderAdapter`.
- Normalizes HTTP 401/402/403/408/413/429/5xx, timeouts, and malformed responses
  into structured, sanitized `AIGatewayError` subclasses with zero API key leakage.
- Enforces optional per-adapter model allowlists as defense-in-depth alongside
  gateway-level free-tier and allowlist checks.
"""

from __future__ import annotations

import email.utils
import json
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime
from typing import Any

from app.ai.enums import AIErrorCategory, AIProviderId
from app.ai.exceptions import (
    AIBillingPolicyError,
    AIConfigurationError,
    AIProviderExecutionError,
    AIQuotaExceededError,
    AIRateLimitError,
    AITimeoutError,
    AIValidationError,
    sanitize_ai_error_message,
)
from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
)

_DURATION_PART_RE = re.compile(r"(\d+(?:\.\d+)?)(ms|s|m|h)", re.IGNORECASE)
_FENCED_JSON_RE = re.compile(
    r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE
)


def parse_retry_after(headers: Any) -> float | None:
    """Parse standard Retry-After (seconds or HTTP-date) or x-ratelimit-reset headers."""
    if headers is None or not hasattr(headers, "get"):
        return None

    raw = headers.get("Retry-After")
    if raw:
        text = str(raw).strip()
        try:
            val = float(text)
            if val > 0:
                return val
        except ValueError:
            try:
                parsed_dt = email.utils.parsedate_to_datetime(text)
                if parsed_dt.tzinfo is None:
                    parsed_dt = parsed_dt.replace(tzinfo=UTC)
                delta = (parsed_dt - datetime.now(UTC)).total_seconds()
                if delta > 0:
                    return round(delta, 2)
            except TypeError, ValueError:
                pass

    # Fallback: Groq/OpenAI-style duration headers (e.g. "2m30s", "45s", "500ms")
    for header_name in ("x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
        raw_reset = headers.get(header_name)
        if not raw_reset:
            continue
        total = 0.0
        for num_str, unit in _DURATION_PART_RE.findall(str(raw_reset)):
            num = float(num_str)
            u = unit.lower()
            if u == "ms":
                total += num / 1000.0
            elif u == "s":
                total += num
            elif u == "m":
                total += num * 60.0
            elif u == "h":
                total += num * 3600.0
        if total > 0:
            return round(total, 2)
    return None


def strip_json_code_fence(text: str) -> str:
    """Unwrap a single ```json ... ``` fence if the entire payload is fenced."""
    match = _FENCED_JSON_RE.match(text or "")
    if match:
        return match.group(1).strip()
    return (text or "").strip()


def read_error_body_safely(exc: urllib.error.HTTPError) -> str:
    """Read a bounded, sanitized snippet of an HTTP error body without leaking keys."""
    try:
        raw = exc.read(1024)
        if isinstance(raw, bytes):
            decoded = raw.decode("utf-8", errors="ignore")
        else:
            decoded = str(raw or "")
        return sanitize_ai_error_message(decoded)
    except Exception:  # noqa: BLE001
        return ""


def build_system_prompt(request: ProviderCallRequest) -> str:
    """Construct concise system prompt including required JSON output schema keys."""
    base = (
        request.prompt_template.strip()
        or "Return concise, accurate structured JSON without inventing facts."
    )
    if request.task.requires_structured_json:
        fields = list(request.task.output_schema.model_fields.keys())
        return (
            f"{base}\n"
            f"Respond strictly with a single valid JSON object containing these keys: "
            f"{', '.join(fields)}."
        )
    return base


def _parse_json_response(
    raw_bytes: bytes,
    *,
    provider_id: AIProviderId,
    model_id: str,
) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise AIValidationError(
            f"Provider '{provider_id.value}' returned malformed JSON response.",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            provider_id=provider_id.value,
            model_id=model_id,
        ) from exc
    if not isinstance(parsed, dict):
        raise AIValidationError(
            f"Provider '{provider_id.value}' returned non-object JSON payload.",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            provider_id=provider_id.value,
            model_id=model_id,
        )
    return parsed


class OpenAICompatibleAdapter(AIProviderAdapter):
    """Reusable adapter for OpenAI-compatible chat completion APIs."""

    is_mock = False
    is_external = True
    supports_response_format_json: bool = True

    def __init__(
        self,
        *,
        provider_id: AIProviderId,
        base_url: str,
        api_key: str | None,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.provider_id = provider_id
        self._base_url = base_url.rstrip("/")
        self._api_key = (api_key or "").strip() or None
        self._allowed_models: frozenset[str] | None = (
            frozenset(m.strip() for m in allowed_models if str(m).strip())
            if allowed_models is not None
            else None
        )
        self._extra_headers = dict(extra_headers or {})

    def _validate_model_allowed(self, model_id: str) -> None:
        if self._allowed_models is not None and model_id not in self._allowed_models:
            raise AIBillingPolicyError(
                f"Model '{model_id}' is not in provider '{self.provider_id.value}' free-tier allowlist.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            )

    def _build_request_body(self, request: ProviderCallRequest) -> dict[str, Any]:
        messages = [
            {
                "role": "system",
                "content": build_system_prompt(request),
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
        if request.task.requires_structured_json and self.supports_response_format_json:
            body["response_format"] = {"type": "json_object"}
        return body

    def _build_headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            **self._extra_headers,
        }

    def _handle_http_error(
        self, exc: urllib.error.HTTPError, request: ProviderCallRequest
    ) -> None:
        retry_after = parse_retry_after(exc.headers)
        body_lower = read_error_body_safely(exc).lower()

        if exc.code == 402 or (
            exc.code == 429
            and any(
                kw in body_lower
                for kw in ("insufficient_quota", "billing", "credit", "payment")
            )
        ):
            raise AIQuotaExceededError(
                f"Provider '{self.provider_id.value}' rejected request due to upstream quota or billing boundary (HTTP {exc.code}).",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        if exc.code == 429:
            raise AIRateLimitError(
                f"Provider '{self.provider_id.value}' returned HTTP 429 rate limit.",
                retry_after_seconds=retry_after,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        if exc.code == 413:
            if "rate" in body_lower or "tpm" in body_lower or "limit" in body_lower:
                raise AIRateLimitError(
                    f"Provider '{self.provider_id.value}' returned HTTP 413 token-rate limit.",
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' rejected payload size (HTTP 413).",
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        if exc.code in (401, 403):
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' authentication/authorization failed (HTTP {exc.code}).",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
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

    def _validate_response_data(
        self, data: dict[str, Any], request: ProviderCallRequest
    ) -> None:
        """Hook for subclasses (e.g. OpenRouter) to inspect returned model metadata."""
        del data, request

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        if not self._api_key:
            raise AIConfigurationError(
                f"Provider '{self.provider_id.value}' API key is not configured.",
                error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        self._validate_model_allowed(request.model_id)

        url = f"{self._base_url}/chat/completions"
        body = self._build_request_body(request)
        headers = self._build_headers()

        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=request.timeout_seconds) as resp:
                raw_bytes = resp.read()
        except urllib.error.HTTPError as exc:
            self._handle_http_error(exc, request)
        except TimeoutError as exc:
            raise AITimeoutError(
                f"Provider '{self.provider_id.value}' request timed out.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AITimeoutError(
                    f"Provider '{self.provider_id.value}' request timed out.",
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' network transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except OSError as exc:
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        data = _parse_json_response(
            raw_bytes, provider_id=self.provider_id, model_id=request.model_id
        )
        self._validate_response_data(data, request)

        choices = data.get("choices")
        if not isinstance(choices, list) or not choices:
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' returned empty or invalid choices list.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first.get("message"), dict) else {}
        raw_content = message.get("content")
        if isinstance(raw_content, list):
            content = "".join(
                str(part.get("text") or "")
                for part in raw_content
                if isinstance(part, dict)
            )
        elif raw_content is None:
            content = ""
        else:
            content = str(raw_content)

        if request.task.requires_structured_json:
            content = strip_json_code_fence(content)

        if not content.strip():
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' returned empty completion content.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return ProviderCallResult(
            output_text=content,
            structured_output=None,
            input_tokens=max(0, int(usage.get("prompt_tokens") or 0)),
            output_tokens=max(0, int(usage.get("completion_tokens") or 0)),
            raw_model_id=str(data.get("model") or request.model_id),
        )


class StubExternalProviderAdapter(AIProviderAdapter):
    """Fallback placeholder adapter when an external provider transport is intentionally unconfigured."""

    is_mock = False
    is_external = True

    def __init__(self, *, provider_id: AIProviderId) -> None:
        self.provider_id = provider_id

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        raise AIConfigurationError(
            f"Provider '{self.provider_id.value}' adapter is disabled or unconfigured.",
            error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
            provider_id=self.provider_id.value,
            model_id=request.model_id,
        )
