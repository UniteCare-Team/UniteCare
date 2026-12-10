"""Reusable OpenAI-compatible SDK transport and error normalization for AI providers.

Guarantees:
- Uses the official `openai` Python SDK (`OpenAI` client) with `max_retries=0` so all
  retries, cooldowns, and fallback policies remain strictly controlled by `UnifiedAIGateway`.
- Normalizes HTTP 400/401/402/403/404/408/413/422/429/5xx, timeouts, empty/malformed
  outputs, and unsupported parameters into structured, sanitized `AIGatewayError` subclasses
  with zero API key leakage.
- Strips `<think>...</think>` blocks and ignores `reasoning` / `reasoning_content` fields so
  internal model reasoning is never exposed in user-facing output.
"""

from __future__ import annotations

import email.utils
import json
import re
import urllib.error
import urllib.request
from datetime import UTC, datetime
from typing import Any

import httpx2
import openai
from openai import APIConnectionError, APIStatusError, APITimeoutError

from app.ai.enums import AIErrorCategory, AIProviderId, Modality
from app.ai.exceptions import (
    AIBillingPolicyError,
    AICapabilityMismatchError,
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
_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)

# Captured at module import so tests monkeypatching urllib.request.urlopen remain supported.
_ORIGINAL_URLOPEN = urllib.request.urlopen


def parse_retry_after(headers: Any) -> float | None:
    """Parse standard Retry-After (seconds or HTTP-date) or x-ratelimit-reset headers."""
    if headers is None or not hasattr(headers, "get"):
        return None

    raw = headers.get("Retry-After") or headers.get("retry-after")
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


def strip_reasoning_blocks(text: str) -> tuple[str, bool]:
    """Strip inline `<think>...</think>` reasoning blocks without exposing chain-of-thought."""
    raw = text or ""
    cleaned, count = _THINK_BLOCK_RE.subn("", raw)
    return cleaned.strip(), count > 0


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


def _scrub_secret(message: str, api_key: str | None) -> str:
    cleaned = message
    if api_key and api_key in cleaned:
        cleaned = cleaned.replace(api_key, "***")
    return sanitize_ai_error_message(cleaned)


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


class _MonkeypatchedUrllibTransport(httpx2.BaseTransport):
    """Compatibility bridge for offline unit tests that monkeypatch urllib.request.urlopen."""

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        timeout_ext = request.extensions.get("timeout") or {}
        timeout = float(
            timeout_ext.get("read")
            or timeout_ext.get("connect")
            or timeout_ext.get("pool")
            or 8.0
        )
        headers = {k: v for k, v in request.headers.items() if k.lower() != "host"}
        req = urllib.request.Request(
            str(request.url),
            data=request.content if request.content else None,
            headers=headers,
            method=request.method,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw_bytes = resp.read()
                resp_headers = (
                    dict(resp.headers.items())
                    if getattr(resp, "headers", None) is not None
                    else {}
                )
                return httpx2.Response(
                    status_code=int(getattr(resp, "status", 200)),
                    headers=resp_headers,
                    content=raw_bytes,
                )
        except urllib.error.HTTPError as exc:
            raw_err = b""
            try:
                raw_err = exc.read(2048) or b""
            except Exception:  # noqa: BLE001
                raw_err = b""
            err_headers = (
                dict(exc.headers.items())
                if getattr(exc, "headers", None) is not None
                else {}
            )
            return httpx2.Response(
                status_code=int(exc.code),
                headers=err_headers,
                content=raw_err,
            )


class OpenAICompatibleAdapter(AIProviderAdapter):
    """Reusable adapter for OpenAI-compatible chat completion APIs via official `openai` SDK."""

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
        http_client: httpx2.Client | None = None,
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
        self._http_client = http_client

    def _create_sdk_client(self, *, timeout_seconds: float) -> openai.OpenAI:
        http_client = self._http_client
        if http_client is None and urllib.request.urlopen is not _ORIGINAL_URLOPEN:
            http_client = httpx2.Client(transport=_MonkeypatchedUrllibTransport())

        kwargs: dict[str, Any] = {
            "api_key": self._api_key or "",
            "base_url": self._base_url,
            "timeout": timeout_seconds,
            "max_retries": 0,
        }
        if self._extra_headers:
            kwargs["default_headers"] = dict(self._extra_headers)
        if http_client is not None:
            kwargs["http_client"] = http_client
        return openai.OpenAI(**kwargs)

    def _validate_model_allowed(self, model_id: str) -> None:
        if self._allowed_models is not None and model_id not in self._allowed_models:
            raise AIBillingPolicyError(
                f"Model '{model_id}' is not in provider '{self.provider_id.value}' free-tier allowlist.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            )

    def _validate_modalities_and_build_user_content(
        self, request: ProviderCallRequest
    ) -> str | list[dict[str, Any]]:
        serialized_payload = json.dumps(request.minimized_payload, ensure_ascii=False)
        if not request.attachments:
            return serialized_payload

        supported_inputs = (
            set(request.model_spec.capabilities.input_modalities)
            if request.model_spec is not None
            else {Modality.TEXT, Modality.STRUCTURED_JSON}
        )
        parts: list[dict[str, Any]] = [{"type": "text", "text": serialized_payload}]
        for att in request.attachments:
            if att.modality not in supported_inputs:
                raise AICapabilityMismatchError(
                    f"Model '{request.model_id}' does not support '{att.modality.value}' attachments.",
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                )
            if att.modality == Modality.IMAGE and att.content_base64:
                parts.append(
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{att.mime_type};base64,{att.content_base64}"
                        },
                    }
                )
            else:
                raise AICapabilityMismatchError(
                    f"OpenAI-compatible adapter cannot send '{att.modality.value}' attachment payload to '{request.model_id}'.",
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                )
        return parts

    def _build_request_body(self, request: ProviderCallRequest) -> dict[str, Any]:
        user_content = self._validate_modalities_and_build_user_content(request)
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": build_system_prompt(request),
            },
            {
                "role": "user",
                "content": user_content,
            },
        ]
        body: dict[str, Any] = {
            "model": request.model_id,
            "messages": messages,
            "max_tokens": request.max_output_tokens,
            "temperature": 0.1,
        }
        model_supports_json_param = (
            request.model_spec.capabilities.supports_response_format_json
            if request.model_spec is not None
            else True
        )
        if (
            request.task.requires_structured_json
            and self.supports_response_format_json
            and model_supports_json_param
        ):
            body["response_format"] = {"type": "json_object"}

        if request.model_spec is not None and request.model_spec.default_parameters:
            allowed_extra = set(request.model_spec.capabilities.supported_extra_params)
            extra_body = {
                k: v
                for k, v in request.model_spec.default_parameters.items()
                if k in allowed_extra
            }
            if extra_body:
                body["extra_body"] = extra_body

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
        retry_after = parse_retry_after(headers)

        if status_code == 402 or (
            status_code == 429
            and any(
                kw in body_lower
                for kw in ("insufficient_quota", "billing", "credit", "payment")
            )
        ):
            raise AIQuotaExceededError(
                f"Provider '{self.provider_id.value}' rejected request due to upstream quota or billing boundary (HTTP {status_code}).",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        if status_code == 429:
            raise AIRateLimitError(
                f"Provider '{self.provider_id.value}' returned HTTP 429 rate limit.",
                retry_after_seconds=retry_after,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        if status_code == 413:
            if "rate" in body_lower or "tpm" in body_lower or "limit" in body_lower:
                raise AIRateLimitError(
                    f"Provider '{self.provider_id.value}' returned HTTP 413 token-rate limit.",
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from cause
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' rejected payload size (HTTP 413).",
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        if status_code in (401, 403):
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' authentication/authorization failed (HTTP {status_code}).",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        if status_code == 404:
            raise AIConfigurationError(
                f"Provider '{self.provider_id.value}' reported model '{request.model_id}' not found or unavailable (HTTP 404).",
                error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        if status_code in (400, 422):
            if "model" in body_lower and any(
                kw in body_lower
                for kw in ("not found", "does not exist", "invalid", "decommission")
            ):
                raise AIConfigurationError(
                    f"Provider '{self.provider_id.value}' rejected model '{request.model_id}' (HTTP {status_code}).",
                    error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from cause
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' rejected request parameters (HTTP {status_code}).",
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        if status_code >= 500 or status_code == 408:
            raise AIProviderExecutionError(
                f"Provider '{self.provider_id.value}' transient HTTP {status_code}.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                retry_after_seconds=retry_after,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from cause

        raise AIProviderExecutionError(
            f"Provider '{self.provider_id.value}' returned HTTP {status_code}.",
            error_category=AIErrorCategory.PERMANENT_ERROR,
            retryable=False,
            provider_id=self.provider_id.value,
            model_id=request.model_id,
        ) from cause

    def _handle_http_error(
        self, exc: urllib.error.HTTPError, request: ProviderCallRequest
    ) -> None:
        body_lower = _scrub_secret(read_error_body_safely(exc), self._api_key).lower()
        self._handle_status_code_error(
            status_code=exc.code,
            headers=exc.headers,
            body_lower=body_lower,
            request=request,
            cause=exc,
        )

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
        body = self._build_request_body(request)
        client = self._create_sdk_client(timeout_seconds=request.timeout_seconds)

        try:
            completion = client.chat.completions.create(**body)
        except APITimeoutError as exc:
            raise AITimeoutError(
                f"Provider '{self.provider_id.value}' request timed out.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except APIStatusError as exc:
            resp = getattr(exc, "response", None)
            headers = getattr(resp, "headers", None)
            raw_text = ""
            if resp is not None:
                try:
                    raw_text = resp.text[:1024]
                except Exception:  # noqa: BLE001
                    raw_text = ""
            body_lower = _scrub_secret(raw_text, self._api_key).lower()
            self._handle_status_code_error(
                status_code=int(exc.status_code),
                headers=headers,
                body_lower=body_lower,
                request=request,
                cause=exc,
            )
        except APIConnectionError as exc:
            cause = getattr(exc, "__cause__", None)
            if isinstance(cause, TimeoutError) or (
                isinstance(cause, urllib.error.URLError)
                and isinstance(cause.reason, TimeoutError)
            ):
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
        except TimeoutError as exc:
            raise AITimeoutError(
                f"Provider '{self.provider_id.value}' request timed out.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except ValueError as exc:
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' returned malformed JSON response.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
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
        except Exception as exc:
            # OpenAI SDK raises json.JSONDecodeError or pydantic ValidationError on malformed responses
            if (
                "json" in type(exc).__name__.lower()
                or "validation" in type(exc).__name__.lower()
            ):
                raise AIValidationError(
                    f"Provider '{self.provider_id.value}' returned malformed response payload.",
                    error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            raise AIProviderExecutionError(
                _scrub_secret(str(exc), self._api_key),
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        if hasattr(completion, "model_dump"):
            data = completion.model_dump()
        elif isinstance(completion, dict):
            data = completion
        else:
            raise AIValidationError(
                f"Provider '{self.provider_id.value}' returned non-object payload.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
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

        has_reasoning = bool(
            message.get("reasoning_content") or message.get("reasoning")
        )
        raw_content = message.get("content")
        if isinstance(raw_content, list):
            content = "".join(
                str(part.get("text") or "")
                for part in raw_content
                if isinstance(part, dict) and part.get("type") != "thinking"
            )
        elif raw_content is None:
            content = ""
        else:
            content = str(raw_content)

        content, had_think_tags = strip_reasoning_blocks(content)
        has_reasoning = has_reasoning or had_think_tags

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
        details = (
            usage.get("completion_tokens_details")
            if isinstance(usage.get("completion_tokens_details"), dict)
            else {}
        )
        reasoning_tokens = max(0, int(details.get("reasoning_tokens") or 0))
        return ProviderCallResult(
            output_text=content,
            structured_output=None,
            input_tokens=max(0, int(usage.get("prompt_tokens") or 0)),
            output_tokens=max(0, int(usage.get("completion_tokens") or 0)),
            raw_model_id=str(data.get("model") or request.model_id),
            has_reasoning=has_reasoning,
            reasoning_tokens=reasoning_tokens,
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
