"""Live Cloudflare Workers AI provider adapter behind AIProviderAdapter (Phase 2).

Endpoint: https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_id}

Zero-billing & free-tier policy notes:
- Uses backend-only `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_AI_API_TOKEN`.
- Cloudflare Workers AI includes 10,000 free Neurons/day on all plans. On the
  Workers Free plan, exceeding 10,000 Neurons/day triggers a hard rate/quota block
  without billing. On Workers Paid plans, overages are billed per 1,000 Neurons;
  operators must therefore keep this provider disabled unless running on a free
  plan with conservative `AI_CLOUDFLARE_DAILY_REQUEST_LIMIT` caps.
- Only explicitly allowlisted `@cf/...` models may be invoked.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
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

CLOUDFLARE_API_BASE_URL = "https://api.cloudflare.com/client/v4"
_ACCOUNT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

DEPRECATED_CLOUDFLARE_MODELS: frozenset[str] = frozenset(
    {
        "@cf/meta/llama-3.1-8b-instruct",
        "@cf/meta/llama-3.1-8b-instruct-fp8",
    }
)

DEFAULT_CLOUDFLARE_APPROVED_MODELS: frozenset[str] = frozenset(
    {
        "@cf/meta/llama-3.1-8b-instruct-fast",
    }
)


class CloudflareWorkersAIAdapter(AIProviderAdapter):
    """Cloudflare Workers AI REST adapter for explicitly allowlisted free-tier models."""

    provider_id = AIProviderId.CLOUDFLARE_WORKERS_AI
    is_mock = False
    is_external = True

    def __init__(
        self,
        *,
        account_id: str | None,
        api_token: str | None,
        base_url: str = CLOUDFLARE_API_BASE_URL,
        allowed_models: frozenset[str] | set[str] | list[str] | None = None,
    ) -> None:
        self._account_id = (account_id or "").strip() or None
        self._api_token = (api_token or "").strip() or None
        self._base_url = base_url.rstrip("/")
        self._allowed_models: frozenset[str] = (
            frozenset(m.strip() for m in allowed_models if str(m).strip())
            if allowed_models
            else DEFAULT_CLOUDFLARE_APPROVED_MODELS
        )

    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        if not self._account_id or not self._api_token:
            raise AIConfigurationError(
                "Cloudflare Workers AI account ID or API token is not configured.",
                error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if not _ACCOUNT_ID_RE.match(self._account_id):
            raise AIConfigurationError(
                "Cloudflare Workers AI account ID format is invalid.",
                error_category=AIErrorCategory.PROVIDER_NOT_CONFIGURED,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if (request.model_id or "").strip() in DEPRECATED_CLOUDFLARE_MODELS:
            raise AIConfigurationError(
                f"Cloudflare Workers AI model '{request.model_id}' is deprecated and blocked by policy.",
                error_category=AIErrorCategory.NO_ELIGIBLE_MODEL,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if (
            not request.model_id.startswith("@cf/")
            or request.model_id not in self._allowed_models
        ):
            raise AIBillingPolicyError(
                f"Model '{request.model_id}' is not in Cloudflare Workers AI free-tier allowlist.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        url = f"{self._base_url}/accounts/{self._account_id}/ai/run/{request.model_id}"

        if request.task.requires_embeddings:
            text_val = str(request.minimized_payload.get("text") or "").strip()
            body: dict[str, Any] = {"text": [text_val]}
        else:
            body = {
                "messages": [
                    {"role": "system", "content": build_system_prompt(request)},
                    {
                        "role": "user",
                        "content": json.dumps(
                            request.minimized_payload, ensure_ascii=False
                        ),
                    },
                ],
                "max_tokens": request.max_output_tokens,
                "temperature": 0.1,
            }
            if request.task.requires_structured_json:
                body["response_format"] = {"type": "json_object"}

        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_token}",
        }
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
            retry_after = parse_retry_after(exc.headers)
            body_lower = read_error_body_safely(exc).lower()
            if exc.code == 402 or (
                exc.code == 429
                and any(kw in body_lower for kw in ("neuron", "quota", "daily limit"))
            ):
                raise AIQuotaExceededError(
                    f"Cloudflare Workers AI daily free neuron quota reached (HTTP {exc.code}).",
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            if exc.code == 429:
                raise AIRateLimitError(
                    "Cloudflare Workers AI returned HTTP 429 rate limit.",
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            if exc.code in (401, 403):
                raise AIProviderExecutionError(
                    f"Cloudflare Workers AI authentication/authorization failed (HTTP {exc.code}).",
                    error_category=AIErrorCategory.PERMANENT_ERROR,
                    retryable=False,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            if exc.code >= 500 or exc.code == 408:
                raise AIProviderExecutionError(
                    f"Cloudflare Workers AI transient HTTP {exc.code}.",
                    error_category=AIErrorCategory.TRANSIENT_ERROR,
                    retryable=True,
                    retry_after_seconds=retry_after,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            raise AIProviderExecutionError(
                f"Cloudflare Workers AI returned HTTP {exc.code}.",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except TimeoutError as exc:
            raise AITimeoutError(
                "Cloudflare Workers AI request timed out.",
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AITimeoutError(
                    "Cloudflare Workers AI request timed out.",
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                ) from exc
            raise AIProviderExecutionError(
                "Cloudflare Workers AI network transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc
        except OSError as exc:
            raise AIProviderExecutionError(
                "Cloudflare Workers AI transport error.",
                error_category=AIErrorCategory.TRANSIENT_ERROR,
                retryable=True,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise AIValidationError(
                "Cloudflare Workers AI returned malformed JSON.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            ) from exc

        if not isinstance(data, dict):
            raise AIValidationError(
                "Cloudflare Workers AI returned non-object response.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        if data.get("success") is False:
            errors = data.get("errors") or []
            err_text = " ".join(
                str(e.get("message") or "") for e in errors if isinstance(e, dict)
            ).lower()
            if any(kw in err_text for kw in ("neuron", "quota", "limit")):
                raise AIQuotaExceededError(
                    "Cloudflare Workers AI reported free-tier neuron/quota limit exceeded.",
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                )
            raise AIProviderExecutionError(
                "Cloudflare Workers AI returned unsuccessful response envelope.",
                error_category=AIErrorCategory.PERMANENT_ERROR,
                retryable=False,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        result = data.get("result")
        if not isinstance(result, dict):
            raise AIValidationError(
                "Cloudflare Workers AI response missing result object.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
        in_tokens = max(0, int(usage.get("prompt_tokens") or 0))
        out_tokens = max(0, int(usage.get("completion_tokens") or 0))

        if request.task.requires_embeddings:
            emb_data = result.get("data")
            if (
                not isinstance(emb_data, list)
                or not emb_data
                or not isinstance(emb_data[0], list)
            ):
                raise AIValidationError(
                    "Cloudflare Workers AI embedding response missing numeric vector.",
                    error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                    provider_id=self.provider_id.value,
                    model_id=request.model_id,
                )
            vector = [float(v) for v in emb_data[0]]
            return ProviderCallResult(
                structured_output={"dimensions": len(vector), "vector": vector},
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                raw_model_id=request.model_id,
            )

        raw_response = result.get("response")
        if isinstance(raw_response, dict):
            return ProviderCallResult(
                output_text=json.dumps(raw_response, ensure_ascii=False),
                structured_output=raw_response,
                input_tokens=in_tokens,
                output_tokens=out_tokens,
                raw_model_id=request.model_id,
            )

        text_out = str(raw_response or "").strip()
        if request.task.requires_structured_json:
            text_out = strip_json_code_fence(text_out)
        if not text_out:
            raise AIValidationError(
                "Cloudflare Workers AI returned empty response text.",
                error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
                provider_id=self.provider_id.value,
                model_id=request.model_id,
            )

        return ProviderCallResult(
            output_text=text_out,
            structured_output=None,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            raw_model_id=request.model_id,
        )
