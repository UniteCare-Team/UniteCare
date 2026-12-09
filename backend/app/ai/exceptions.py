"""Structured, sanitized exceptions for the UniteCare Unified AI Gateway."""

from __future__ import annotations

from app.ai.enums import AIErrorCategory
from app.core.logging import redact_sensitive_data


def sanitize_ai_error_message(message: str) -> str:
    """Ensure error messages never expose API keys, tokens, or credentials."""
    cleaned = redact_sensitive_data(str(message or "")).strip()
    if len(cleaned) > 300:
        cleaned = cleaned[:297] + "..."
    return cleaned or "AI service is temporarily unavailable."


class AIGatewayError(Exception):
    """Base exception for controlled AI gateway errors."""

    def __init__(
        self,
        message: str,
        *,
        error_category: AIErrorCategory,
        retryable: bool = False,
        retry_after_seconds: float | None = None,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        self.safe_message = sanitize_ai_error_message(message)
        self.error_category = error_category
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.provider_id = provider_id
        self.model_id = model_id
        super().__init__(self.safe_message)


class AIConfigurationError(AIGatewayError):
    """Raised when AI or a requested provider/task is disabled or misconfigured."""

    def __init__(
        self,
        message: str,
        *,
        error_category: AIErrorCategory = AIErrorCategory.PROVIDER_NOT_CONFIGURED,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=error_category,
            retryable=False,
            provider_id=provider_id,
            model_id=model_id,
        )


class AIValidationError(AIGatewayError):
    """Raised on invalid task input or malformed/unparseable model output."""

    def __init__(
        self,
        message: str,
        *,
        error_category: AIErrorCategory = AIErrorCategory.INPUT_VALIDATION_ERROR,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=error_category,
            retryable=False,
            provider_id=provider_id,
            model_id=model_id,
        )


class AIPrivacyViolationError(AIGatewayError):
    """Raised when privacy policy blocks sending classified data to a provider."""

    def __init__(
        self,
        message: str,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.PRIVACY_POLICY_BLOCKED,
            retryable=False,
            provider_id=provider_id,
            model_id=model_id,
        )


class AIBillingPolicyError(AIGatewayError):
    """Raised when strict zero-billing / free-tier policy rejects a model or action."""

    def __init__(
        self,
        message: str,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.BILLING_POLICY_BLOCKED,
            retryable=False,
            provider_id=provider_id,
            model_id=model_id,
        )


class AICapabilityMismatchError(AIGatewayError):
    """Raised when a model does not support the task's required modalities/features."""

    def __init__(
        self,
        message: str,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.CAPABILITY_MISMATCH,
            retryable=False,
            provider_id=provider_id,
            model_id=model_id,
        )


class AIProviderExecutionError(AIGatewayError):
    """Raised when a provider invocation fails during execution."""


class AIRateLimitError(AIProviderExecutionError):
    """Raised when an upstream provider signals rate limiting (e.g., HTTP 429)."""

    def __init__(
        self,
        message: str,
        *,
        retry_after_seconds: float | None = None,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.RATE_LIMITED,
            retryable=True,
            retry_after_seconds=retry_after_seconds,
            provider_id=provider_id,
            model_id=model_id,
        )


class AITimeoutError(AIProviderExecutionError):
    """Raised when a provider call exceeds the task's configured timeout."""

    def __init__(
        self,
        message: str,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.TIMEOUT,
            retryable=True,
            provider_id=provider_id,
            model_id=model_id,
        )


class AIQuotaExceededError(AIGatewayError):
    """Raised when local free-tier quota limits are reached."""

    def __init__(
        self,
        message: str,
        *,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.QUOTA_EXHAUSTED,
            retryable=False,
            provider_id=provider_id,
            model_id=model_id,
        )


class AICooldownActiveError(AIGatewayError):
    """Raised when a provider/model circuit breaker is open in cooldown."""

    def __init__(
        self,
        message: str,
        *,
        retry_after_seconds: float | None = None,
        provider_id: str | None = None,
        model_id: str | None = None,
    ) -> None:
        super().__init__(
            message,
            error_category=AIErrorCategory.PROVIDER_IN_COOLDOWN,
            retryable=False,
            retry_after_seconds=retry_after_seconds,
            provider_id=provider_id,
            model_id=model_id,
        )
