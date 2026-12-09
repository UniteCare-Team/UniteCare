"""Live Google Gemini provider adapter behind AIProviderAdapter (Phase 2).

Migrates UniteCare's existing Gemini Vision OCR (`generateContent`) and optional
semantic embedding (`embedContent`) capabilities behind the Unified AI Gateway.

Security & zero-billing safeguards:
- Uses `x-goog-api-key` HTTP header (NEVER passes `GEMINI_API_KEY` in URL query params).
- Explicitly blocks retired/deprecated models (`gemini-2.0-flash`, `gemini-1.5-*`,
  `text-embedding-004`, `embedding-001`).
- Enforces explicit free-tier model allowlists and structured error normalization.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from app.ai.enums import AIErrorCategory, AIProviderId, Modality, TaskIdentifier
from app.ai.exceptions import (
    AIBillingPolicyError,
    AIConfigurationError,
    AIProviderExecutionError,
    AIQuotaExceededError,
    AIRateLimitError,
    AITimeoutError,
    AIValidationError,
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
        "gemini-2.5-flash",
        "gemini-embedding-001",
    }
)

DEPRECATED_GEMINI_MODELS: frozenset[str] = frozenset(
    {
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


class GeminiProviderAdapter(AIProviderAdapter):
    """Google Gemini REST adapter for multimodal generateContent and embedContent."""

    provider_id = AIProviderId.GEMINI
    is_mock = False
    is_external = True

    def __init__(
        self,
        *,
        api_key: str | None,
        base_url: str = GEMINI_DEFAULT_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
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

    def _post_json(
        self,
        *,
        url: str,
        body: dict[str, Any],
        timeout_seconds: float,
        model_id: str,
    ) -> dict[str, Any]:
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
            retry_after = parse_retry_after(exc.headers)
            body_lower = read_error_body_safely(exc).lower()
            if exc.code == 402 or (
                exc.code == 429
                and any(
                    kw in body_lower
                    for kw in ("billing", "daily quota", "quota exceeded")
                )
            ):
                raise AIQuotaExceededError(
                    f"Gemini upstream quota/billing boundary reached (HTTP {exc.code}).",
                    provider_id=self.provider_id.value,
                    model_id=model_id,
                ) from exc
            if exc.code == 429:
                raise AIRateLimitError(
                    "Gemini API returned HTTP 429 rate limit.",
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=model_id,
                ) from exc
            if exc.code in (401, 403):
                raise AIProviderExecutionError(
                    f"Gemini API authentication/authorization failed (HTTP {exc.code}).",
                    error_category=AIErrorCategory.PERMANENT_ERROR,
                    retryable=False,
                    provider_id=self.provider_id.value,
                    model_id=model_id,
                ) from exc
            if exc.code >= 500 or exc.code == 408:
                raise AIProviderExecutionError(
                    f"Gemini API transient HTTP {exc.code}.",
                    error_category=AIErrorCategory.TRANSIENT_ERROR,
                    retryable=True,
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=model_id,
                ) from exc
            raise AIProviderExecutionError(
                f"Gemini API returned HTTP {exc.code}.",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=model_id,
            ) from exc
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

    def _invoke_embedding(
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
        data = self._post_json(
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

    def _invoke_generate_content(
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

        gen_config: dict[str, Any] = {
            "maxOutputTokens": request.max_output_tokens,
            "temperature": 0.1,
        }
        if request.task.requires_structured_json and not is_ocr_task:
            gen_config["responseMimeType"] = "application/json"

        body: dict[str, Any] = {
            "contents": [{"parts": parts}],
            "generationConfig": gen_config,
        }
        data = self._post_json(
            url=url,
            body=body,
            timeout_seconds=request.timeout_seconds,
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
        content_obj = (
            first.get("content") if isinstance(first.get("content"), dict) else {}
        )
        res_parts = content_obj.get("parts") or []
        text_out = "\n".join(
            str(p.get("text") or "")
            for p in res_parts
            if isinstance(p, dict) and p.get("text")
        ).strip()

        if not text_out:
            raise AIValidationError(
                "Gemini generateContent returned empty text content.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=bare_model,
            )

        usage = (
            data.get("usageMetadata")
            if isinstance(data.get("usageMetadata"), dict)
            else {}
        )
        in_tokens = max(0, int(usage.get("promptTokenCount") or 0))
        out_tokens = max(0, int(usage.get("candidatesTokenCount") or 0))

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
            )

        if request.task.requires_structured_json:
            text_out = strip_json_code_fence(text_out)

        return ProviderCallResult(
            output_text=text_out,
            structured_output=None,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            raw_model_id=bare_model,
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
        if request.task.requires_embeddings:
            return self._invoke_embedding(request, bare_model)
        return self._invoke_generate_content(request, bare_model)
