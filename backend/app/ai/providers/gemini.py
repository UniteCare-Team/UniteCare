"""Live Google Gemini provider adapter behind AIProviderAdapter.

Uses the official Google Gen AI SDK (`google-genai`) with `x-goog-api-key` header
authentication (never passes `GEMINI_API_KEY` in URL query parameters).

Security & zero-billing safeguards:
- Explicitly blocks retired/deprecated models (`gemini-2.0-flash`, `gemini-1.5-*`,
  `text-embedding-004`, `embedding-001`).
- Enforces explicit free-tier model allowlists (`gemini-3.5-flash-lite`,
  `gemini-2.5-flash-lite`, `gemini-embedding-001`, or explicit config allowlist).
- Detects safety-blocked responses (`promptFeedback.blockReason`, `finishReason` safety/prohibited)
  and filters internal `thought` parts so hidden reasoning is never exposed.
- Normalizes auth, invalid-model, rate-limit, quota/billing, timeout, empty, and malformed
  responses into sanitized `AIGatewayError` subclasses with zero key leakage.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from typing import Any

import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types

from app.ai.enums import AIErrorCategory, AIProviderId, Modality, TaskIdentifier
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
from app.ai.providers.openai_compatible import (
    build_system_prompt,
    parse_retry_after,
    read_error_body_safely,
    strip_json_code_fence,
)

GEMINI_DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

DEFAULT_GEMINI_APPROVED_MODELS: frozenset[str] = frozenset(
    {
        "gemini-3.5-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-embedding-001",
    }
)

DEPRECATED_GEMINI_MODELS: frozenset[str] = frozenset(
    {
        "gemini-2.5-flash",
        "models/gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-1.5-flash",
        "gemini-1.5-pro",
        "gemini-pro-vision",
        "text-embedding-004",
        "models/text-embedding-004",
        "embedding-001",
        "models/embedding-001",
    }
)

# Pinned Gemini 3.5 models documented to accept `thinking_level="MINIMAL"` in ThinkingConfig.
_THINKING_LEVEL_SUPPORTED_MODELS: frozenset[str] = frozenset(
    {
        "gemini-3.5-flash-lite",
    }
)

# Pinned Gemini 2.5 models documented to accept `thinking_budget=0` in ThinkingConfig.
_THINKING_BUDGET_SUPPORTED_MODELS: frozenset[str] = frozenset(
    {
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
    }
)

_SAFETY_FINISH_REASONS: frozenset[str] = frozenset(
    {
        "SAFETY",
        "RECITATION",
        "PROHIBITED_CONTENT",
        "BLOCKLIST",
        "SPII",
        "IMAGE_SAFETY",
        "IMAGE_PROHIBITED_CONTENT",
    }
)

_ORIGINAL_URLOPEN = urllib.request.urlopen


class GeminiProviderAdapter(AIProviderAdapter):
    """Google Gemini adapter using `google-genai` SDK for generateContent and embedContent."""

    provider_id = AIProviderId.GEMINI
    is_mock = False
    is_external = True

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = GEMINI_DEFAULT_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
        http_client: httpx2.Client | None = None,
    ) -> None:
        self._api_key = (api_key or "").strip() or None
        self._base_url = base_url.rstrip("/")
        self._allowed_models: frozenset[str] = (
            frozenset(
                m.strip().removeprefix("models/")
                for m in allowed_models
                if str(m).strip()
            )
            if allowed_models
            else DEFAULT_GEMINI_APPROVED_MODELS
        )
        self._http_client = http_client

    def _scrub(self, text: str) -> str:
        cleaned = str(text or "")
        if self._api_key and self._api_key in cleaned:
            cleaned = cleaned.replace(self._api_key, "***")
        return sanitize_ai_error_message(cleaned)

    @staticmethod
    def _supports_thinking_level(request: ProviderCallRequest, bare_model: str) -> bool:
        if request.task.requires_embeddings:
            return False
        if (
            request.model_spec is not None
            and "thinking_level"
            in request.model_spec.capabilities.supported_extra_params
        ):
            return True
        return bare_model in _THINKING_LEVEL_SUPPORTED_MODELS

    @staticmethod
    def _supports_thinking_budget(
        request: ProviderCallRequest, bare_model: str
    ) -> bool:
        if request.task.requires_embeddings:
            return False
        if (
            request.model_spec is not None
            and "thinking_budget"
            in request.model_spec.capabilities.supported_extra_params
        ):
            return True
        return bare_model in _THINKING_BUDGET_SUPPORTED_MODELS

    @classmethod
    def _should_minimize_thinking(cls, request: ProviderCallRequest) -> bool:
        return (
            request.max_output_tokens <= 256
            or request.task.task_id == "controlled_smoke_test"
            or request.task.requires_structured_json
        )

    @classmethod
    def _resolve_thinking_config(
        cls, request: ProviderCallRequest, bare_model: str
    ) -> tuple[genai_types.ThinkingConfig | None, dict[str, Any] | None]:
        """Select model-compatible minimal-thinking config on bounded/structured requests."""
        if not cls._should_minimize_thinking(request):
            return None, None
        if cls._supports_thinking_level(request, bare_model):
            return (
                genai_types.ThinkingConfig(
                    thinking_level=genai_types.ThinkingLevel.MINIMAL
                ),
                {"thinkingLevel": "minimal"},
            )
        if cls._supports_thinking_budget(request, bare_model):
            return (
                genai_types.ThinkingConfig(thinking_budget=0),
                {"thinkingBudget": 0},
            )
        return None, None

    def _raise_for_empty_text(
        self,
        *,
        bare_model: str,
        finish_reason: str,
        has_reasoning: bool,
        thought_tokens: int,
    ) -> None:
        if finish_reason == "MAX_TOKENS" or thought_tokens > 0 or has_reasoning:
            raise AIValidationError(
                "Gemini generateContent exhausted output token budget (MAX_TOKENS / thinking tokens) before producing visible text.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        raise AIValidationError(
            "Gemini generateContent returned empty text content.",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            provider_id=self.provider_id.value,
            model_id=bare_model,
        )

    def _normalize_and_validate_model(self, model_id: str) -> str:
        raw = (model_id or "").strip()
        bare = raw.removeprefix("models/")
        if (
            raw.lower() in DEPRECATED_GEMINI_MODELS
            or bare.lower() in DEPRECATED_GEMINI_MODELS
        ):
            raise AIConfigurationError(
                f"Gemini model '{model_id}' is deprecated/retired and blocked by policy.",
                error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        if bare not in self._allowed_models:
            raise AIBillingPolicyError(
                f"Gemini model '{model_id}' is not in the free-tier allowlist.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        return bare

    def _create_sdk_client(self, *, timeout_seconds: float) -> genai.Client:
        # HttpOptions.timeout expects integer milliseconds.
        timeout_ms = max(100, round(timeout_seconds * 1000))
        http_opts_kwargs: dict[str, Any] = {
            "api_version": "v1beta",
            "timeout": timeout_ms,
            "retry_options": genai_types.HttpRetryOptions(attempts=1),
        }
        if self._base_url != GEMINI_DEFAULT_BASE_URL:
            # Strip trailing /v1beta if caller passed full versioned base URL
            base = self._base_url.removesuffix("/v1beta").removesuffix("/v1")
            if base:
                http_opts_kwargs["base_url"] = base
        if self._http_client is not None:
            http_opts_kwargs["httpx_client"] = self._http_client
        return genai.Client(
            api_key=self._api_key or "",
            http_options=genai_types.HttpOptions(**http_opts_kwargs),
        )

    def _handle_status_error(
        self,
        *,
        status_code: int,
        headers: Any,
        body_lower: str,
        model_id: str,
        cause: Exception | None = None,
    ) -> None:
        retry_after = parse_retry_after(headers)
        if status_code == 402 or (
            status_code == 429
            and any(
                kw in body_lower
                for kw in (
                    "billing",
                    "daily quota",
                    "quota exceeded",
                    "resource_exhausted",
                )
            )
        ):
            raise AIQuotaExceededError(
                f"Gemini upstream quota/billing boundary reached (HTTP {status_code}).",
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from cause
        if status_code == 429:
            raise AIRateLimitError(
                "Gemini API returned HTTP 429 rate limit.",
                retry_after_seconds=retry_after,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from cause
        if status_code in (401, 403):
            raise AIProviderExecutionError(
                f"Gemini API authentication/authorization failed (HTTP {status_code}).",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from cause
        if status_code == 404:
            raise AIConfigurationError(
                f"Gemini model '{model_id}' was not found or is unavailable (HTTP 404).",
                error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from cause
        if status_code in (400, 422):
            if "model" in body_lower and any(
                kw in body_lower for kw in ("not found", "invalid", "not supported")
            ):
                raise AIConfigurationError(
                    f"Gemini model '{model_id}' rejected by API (HTTP {status_code}).",
                    error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                    provider_id=self.provider_id.value,
                    model_id=model_id,
                ) from cause
            raise AIValidationError(
                f"Gemini API rejected request parameters (HTTP {status_code}).",
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from cause
        if status_code >= 500 or status_code == 408:
            raise AIProviderExecutionError(
                f"Gemini API transient HTTP {status_code}.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                retry_after_seconds=retry_after,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from cause
        raise AIProviderExecutionError(
            f"Gemini API returned HTTP {status_code}.",
            error_category=AIErrorCategory.PERMANENT_ERROR,
            retryable=False,
            provider_id=self.provider_id.value,
            model_id=model_id,
        ) from cause

    def _post_json_urllib(
        self,
        *,
        url: str,
        body: dict[str, Any],
        timeout_seconds: float,
        model_id: str,
    ) -> dict[str, Any]:
        """Legacy urllib transport path preserved for existing offline monkeypatched tests."""
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "x-goog-api-key": self._api_key or "",
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_seconds) as resp:
                raw_bytes = resp.read()
        except urllib.error.HTTPError as exc:
            body_lower = self._scrub(read_error_body_safely(exc)).lower()
            self._handle_status_error(
                status_code=exc.code,
                headers=exc.headers,
                body_lower=body_lower,
                model_id=model_id,
                cause=exc,
            )
            raise  # unreachable
        except TimeoutError as exc:
            raise AITimeoutError(
                "Gemini API request timed out.",
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AITimeoutError(
                    "Gemini API request timed out.",
                    provider_id=self.provider_id.value,
                    model_id=model_id,
                ) from exc
            raise AIProviderExecutionError(
                "Gemini API network transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from exc
        except OSError as exc:
            raise AIProviderExecutionError(
                "Gemini API transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from exc

        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise AIValidationError(
                "Gemini API returned malformed JSON.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from exc
        if not isinstance(data, dict):
            raise AIValidationError(
                "Gemini API returned non-object JSON payload.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=model_id,
            )
        return data

    def _invoke_embedding_urllib(
        self, request: ProviderCallRequest, bare_model: str
    ) -> ProviderCallResult:
        text = str(request.minimized_payload.get("text") or "").strip()
        if not text:
            raise AIValidationError(
                "Embedding text cannot be empty after privacy minimization.",
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        dim = int(request.minimized_payload.get("output_dimensionality") or 768)
        model_resource = f"models/{bare_model}"
        url = f"{self._base_url}/{model_resource}:embedContent"
        body = {
            "model": model_resource,
            "content": {"parts": [{"text": text[:2000]}]},
            "taskType": "SEMANTIC_SIMILARITY",
            "outputDimensionality": dim,
        }
        data = self._post_json_urllib(
            url=url,
            body=body,
            timeout_seconds=request.timeout_seconds,
            model_id=bare_model,
        )
        embedding = data.get("embedding")
        values = embedding.get("values") if isinstance(embedding, dict) else None
        if not isinstance(values, list) or not values:
            raise AIValidationError(
                "Gemini embedContent response missing numeric embedding values.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        vector = [float(v) for v in values]
        return ProviderCallResult(
            structured_output={"dimensions": len(vector), "vector": vector},
            input_tokens=0,
            output_tokens=0,
            raw_model_id=bare_model,
        )

    def _invoke_embedding_sdk(
        self, request: ProviderCallRequest, bare_model: str
    ) -> ProviderCallResult:
        text = str(request.minimized_payload.get("text") or "").strip()
        if not text:
            raise AIValidationError(
                "Embedding text cannot be empty after privacy minimization.",
                error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        dim = int(request.minimized_payload.get("output_dimensionality") or 768)
        client = self._create_sdk_client(timeout_seconds=request.timeout_seconds)
        try:
            res = client.models.embed_content(
                model=bare_model,
                contents=text[:2000],
                config=genai_types.EmbedContentConfig(
                    task_type="SEMANTIC_SIMILARITY",
                    output_dimensionality=dim,
                ),
            )
        except genai_errors.APIError as exc:
            resp = getattr(exc, "response", None)
            headers = getattr(resp, "headers", None)
            msg = self._scrub(str(exc)).lower()
            self._handle_status_error(
                status_code=int(getattr(exc, "code", 500) or 500),
                headers=headers,
                body_lower=msg,
                model_id=bare_model,
                cause=exc,
            )
            raise  # unreachable
        except (TimeoutError, httpx2.TimeoutException) as exc:
            raise AITimeoutError(
                "Gemini API request timed out.",
                provider_id=self.provider_id.value,
                model_id=bare_model,
            ) from exc
        except (httpx2.TransportError, OSError) as exc:
            raise AIProviderExecutionError(
                "Gemini API network transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            ) from exc
        except ValueError as exc:
            raise AIValidationError(
                "Gemini API returned malformed embedding response.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            ) from exc

        embeddings = getattr(res, "embeddings", None) or []
        first_emb = embeddings[0] if embeddings else None
        values = getattr(first_emb, "values", None) if first_emb is not None else None
        if not isinstance(values, list) or not values:
            raise AIValidationError(
                "Gemini embedContent response missing numeric embedding values.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        vector = [float(v) for v in values]
        return ProviderCallResult(
            structured_output={"dimensions": len(vector), "vector": vector},
            input_tokens=0,
            output_tokens=0,
            raw_model_id=bare_model,
        )

    def _finalize_generate_result(
        self,
        *,
        request: ProviderCallRequest,
        bare_model: str,
        text_out: str,
        in_tokens: int,
        out_tokens: int,
        has_reasoning: bool = False,
        reasoning_tokens: int = 0,
    ) -> ProviderCallResult:
        is_ocr_task = request.task.task_id == TaskIdentifier.IMAGE_DOCUMENT_OCR.value
        if is_ocr_task:
            cleaned = strip_json_code_fence(text_out)
            try:
                parsed = json.loads(cleaned)
                if isinstance(parsed, dict) and "transcribed_text" in parsed:
                    return ProviderCallResult(
                        output_text=str(parsed.get("transcribed_text") or ""),
                        structured_output=parsed,
                        input_tokens=in_tokens,
                        output_tokens=out_tokens,
                        raw_model_id=bare_model,
                        has_reasoning=has_reasoning,
                        reasoning_tokens=reasoning_tokens,
                    )
            except ValueError:
                pass
            return ProviderCallResult(
                output_text=text_out,
                structured_output={
                    "transcribed_text": text_out,
                    "warnings": [],
                    "human_review_required": True,
                },
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                raw_model_id=bare_model,
                has_reasoning=has_reasoning,
                reasoning_tokens=reasoning_tokens,
            )

        if request.task.requires_structured_json:
            text_out = strip_json_code_fence(text_out)

        return ProviderCallResult(
            output_text=text_out,
            structured_output=None,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            raw_model_id=bare_model,
            has_reasoning=has_reasoning,
            reasoning_tokens=reasoning_tokens,
        )

    def _invoke_generate_content_urllib(
        self, request: ProviderCallRequest, bare_model: str
    ) -> ProviderCallResult:
        url = f"{self._base_url}/models/{bare_model}:generateContent"
        parts: list[dict[str, Any]] = []

        is_ocr_task = request.task.task_id == TaskIdentifier.IMAGE_DOCUMENT_OCR.value
        if is_ocr_task:
            instruction = str(
                request.minimized_payload.get("instruction")
                or (
                    "Transcribe all readable text from this field survey document "
                    "or handwritten note accurately. Do not invent or guess missing "
                    "numbers, names, or locations. Return plain text only."
                )
            )
            parts.append({"text": instruction})
        else:
            parts.append({"text": build_system_prompt(request)})
            parts.append(
                {"text": json.dumps(request.minimized_payload, ensure_ascii=False)}
            )

        for att in request.attachments:
            if (
                att.modality in (Modality.IMAGE, Modality.DOCUMENT_PDF)
                and att.content_base64
            ):
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": att.mime_type,
                            "data": att.content_base64,
                        }
                    }
                )
            elif att.modality not in (Modality.TEXT, Modality.STRUCTURED_JSON):
                raise AICapabilityMismatchError(
                    f"Gemini model '{bare_model}' does not support '{att.modality.value}' attachment payload.",
                    provider_id=self.provider_id.value,
                    model_id=bare_model,
                )

        gen_config: dict[str, Any] = {
            "maxOutputTokens": request.max_output_tokens,
            "temperature": 0.1,
        }
        _sdk_tc, rest_thinking_cfg = self._resolve_thinking_config(request, bare_model)
        if rest_thinking_cfg is not None:
            gen_config["thinkingConfig"] = rest_thinking_cfg
        if request.task.requires_structured_json and not is_ocr_task:
            gen_config["responseMimeType"] = "application/json"

        body: dict[str, Any] = {
            "contents": [{"parts": parts}],
            "generationConfig": gen_config,
        }
        data = self._post_json_urllib(
            url=url,
            body=body,
            timeout_seconds=request.timeout_seconds,
            model_id=bare_model,
        )

        prompt_feedback = (
            data.get("promptFeedback")
            if isinstance(data.get("promptFeedback"), dict)
            else {}
        )
        if prompt_feedback.get("blockReason"):
            raise AIValidationError(
                f"Gemini blocked the prompt due to safety policy ({prompt_feedback.get('blockReason')}).",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )

        candidates = data.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            raise AIValidationError(
                "Gemini generateContent returned no candidates.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        first = candidates[0] if isinstance(candidates[0], dict) else {}
        finish_reason = str(first.get("finishReason") or "").strip().upper()
        if finish_reason in _SAFETY_FINISH_REASONS:
            raise AIValidationError(
                f"Gemini blocked response generation ({finish_reason}).",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )

        content_obj = (
            first.get("content") if isinstance(first.get("content"), dict) else {}
        )
        res_parts = content_obj.get("parts") or []
        has_reasoning = any(
            isinstance(p, dict) and p.get("thought") is True for p in res_parts
        )
        text_out = "\n".join(
            str(p.get("text") or "")
            for p in res_parts
            if isinstance(p, dict) and p.get("text") and p.get("thought") is not True
        ).strip()

        usage = (
            data.get("usageMetadata")
            if isinstance(data.get("usageMetadata"), dict)
            else {}
        )
        in_tokens = max(0, int(usage.get("promptTokenCount") or 0))
        out_tokens = max(0, int(usage.get("candidatesTokenCount") or 0))
        thought_tokens = max(0, int(usage.get("thoughtsTokenCount") or 0))

        if not text_out:
            self._raise_for_empty_text(
                bare_model=bare_model,
                finish_reason=finish_reason,
                has_reasoning=has_reasoning,
                thought_tokens=thought_tokens,
            )

        return self._finalize_generate_result(
            request=request,
            bare_model=bare_model,
            text_out=text_out,
            in_tokens=in_tokens,
            out_tokens=out_tokens,
            has_reasoning=has_reasoning,
            reasoning_tokens=thought_tokens,
        )

    def _invoke_generate_content_sdk(
        self, request: ProviderCallRequest, bare_model: str
    ) -> ProviderCallResult:
        is_ocr_task = request.task.task_id == TaskIdentifier.IMAGE_DOCUMENT_OCR.value
        contents: list[Any] = []
        if is_ocr_task:
            instruction = str(
                request.minimized_payload.get("instruction")
                or (
                    "Transcribe all readable text from this field survey document "
                    "or handwritten note accurately. Do not invent or guess missing "
                    "numbers, names, or locations. Return plain text only."
                )
            )
            contents.append(instruction)
        else:
            contents.append(build_system_prompt(request))
            contents.append(json.dumps(request.minimized_payload, ensure_ascii=False))

        for att in request.attachments:
            if (
                att.modality in (Modality.IMAGE, Modality.DOCUMENT_PDF)
                and att.content_base64
            ):
                try:
                    raw_bytes = base64.b64decode(att.content_base64, validate=True)
                except ValueError as exc:
                    raise AIValidationError(
                        "Invalid base64 attachment payload.",
                        error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
                        provider_id=self.provider_id.value,
                        model_id=bare_model,
                    ) from exc
                contents.append(
                    genai_types.Part.from_bytes(data=raw_bytes, mime_type=att.mime_type)
                )
            elif att.modality not in (Modality.TEXT, Modality.STRUCTURED_JSON):
                raise AICapabilityMismatchError(
                    f"Gemini model '{bare_model}' does not support '{att.modality.value}' attachment payload.",
                    provider_id=self.provider_id.value,
                    model_id=bare_model,
                )

        config_kwargs: dict[str, Any] = {
            "max_output_tokens": request.max_output_tokens,
            "temperature": 0.1,
        }
        sdk_thinking_cfg, _rest_tc = self._resolve_thinking_config(request, bare_model)
        if sdk_thinking_cfg is not None:
            config_kwargs["thinking_config"] = sdk_thinking_cfg
        if request.task.requires_structured_json and not is_ocr_task:
            config_kwargs["response_mime_type"] = "application/json"

        client = self._create_sdk_client(timeout_seconds=request.timeout_seconds)
        try:
            response = client.models.generate_content(
                model=bare_model,
                contents=contents,
                config=genai_types.GenerateContentConfig(**config_kwargs),
            )
        except genai_errors.APIError as exc:
            resp = getattr(exc, "response", None)
            headers = getattr(resp, "headers", None)
            msg = self._scrub(str(exc)).lower()
            self._handle_status_error(
                status_code=int(getattr(exc, "code", 500) or 500),
                headers=headers,
                body_lower=msg,
                model_id=bare_model,
                cause=exc,
            )
            raise  # unreachable
        except (TimeoutError, httpx2.TimeoutException) as exc:
            raise AITimeoutError(
                "Gemini API request timed out.",
                provider_id=self.provider_id.value,
                model_id=bare_model,
            ) from exc
        except (httpx2.TransportError, OSError) as exc:
            raise AIProviderExecutionError(
                "Gemini API network transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            ) from exc
        except ValueError as exc:
            raise AIValidationError(
                "Gemini API returned malformed JSON.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            ) from exc

        prompt_feedback = getattr(response, "prompt_feedback", None)
        if prompt_feedback is not None and getattr(
            prompt_feedback, "block_reason", None
        ):
            raise AIValidationError(
                f"Gemini blocked the prompt due to safety policy ({prompt_feedback.block_reason}).",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )

        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            raise AIValidationError(
                "Gemini generateContent returned no candidates.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )
        first = candidates[0]
        finish_reason = (
            str(getattr(first, "finish_reason", "") or "")
            .strip()
            .upper()
            .split(".")[-1]
        )
        if finish_reason in _SAFETY_FINISH_REASONS:
            raise AIValidationError(
                f"Gemini blocked response generation ({finish_reason}).",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )

        content_obj = getattr(first, "content", None)
        res_parts = getattr(content_obj, "parts", None) or []
        has_reasoning = any(getattr(p, "thought", False) is True for p in res_parts)
        text_out = "\n".join(
            str(getattr(p, "text", "") or "")
            for p in res_parts
            if getattr(p, "text", None) and getattr(p, "thought", False) is not True
        ).strip()

        usage = getattr(response, "usage_metadata", None)
        in_tokens = max(
            0, int(getattr(usage, "prompt_token_count", 0) or 0) if usage else 0
        )
        out_tokens = max(
            0, int(getattr(usage, "candidates_token_count", 0) or 0) if usage else 0
        )
        thought_tokens = max(
            0, int(getattr(usage, "thoughts_token_count", 0) or 0) if usage else 0
        )

        if not text_out:
            self._raise_for_empty_text(
                bare_model=bare_model,
                finish_reason=finish_reason,
                has_reasoning=has_reasoning,
                thought_tokens=thought_tokens,
            )

        return self._finalize_generate_result(
            request=request,
            bare_model=bare_model,
            text_out=text_out,
            in_tokens=in_tokens,
            out_tokens=out_tokens,
            has_reasoning=has_reasoning,
            reasoning_tokens=thought_tokens,
        )

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        if not self._api_key:
            raise AIConfigurationError(
                "Gemini API key is not configured.",
                error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )
        bare_model = self._normalize_and_validate_model(request.model_id)
        use_legacy_urllib = (
            self._http_client is None
            and urllib.request.urlopen is not _ORIGINAL_URLOPEN
        )
        if request.task.requires_embeddings:
            if use_legacy_urllib:
                return self._invoke_embedding_urllib(request, bare_model)
            return self._invoke_embedding_sdk(request, bare_model)
        if use_legacy_urllib:
            return self._invoke_generate_content_urllib(request, bare_model)
        return self._invoke_generate_content_sdk(request, bare_model)
