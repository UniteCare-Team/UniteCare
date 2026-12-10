"""Provider abstraction, runtime configuration, and registry for UniteCare AI Gateway."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from app.ai.enums import AIProviderId, DataClassification
from app.ai.schemas import ModelSpec, MultimodalAttachment, TaskConfig


@dataclass(frozen=True, slots=True)
class ProviderCallRequest:
    """Normalized request passed from the gateway to a provider adapter."""

    request_id: str
    task: TaskConfig
    model_id: str
    minimized_payload: dict[str, Any]
    attachments: tuple[MultimodalAttachment, ...] = ()
    timeout_seconds: float = 8.0
    max_output_tokens: int = 1024
    prompt_template: str = ""
    model_spec: ModelSpec | None = None


@dataclass(frozen=True, slots=True)
class ProviderCallResult:
    """Normalized response returned by a provider adapter."""

    output_text: str | None = None
    structured_output: dict[str, Any] | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    raw_model_id: str | None = None
    has_reasoning: bool = False
    reasoning_tokens: int = 0


@dataclass(frozen=True, slots=True)
class ProviderRuntimeConfig:
    """Non-secret runtime configuration for a provider in the registry."""

    provider_id: AIProviderId
    enabled: bool = False
    api_key_configured: bool = False
    base_url: str | None = None
    default_model: str | None = None
    deployment_mode: str = "hosted"
    daily_request_limit: int = 200
    allowed_data_classifications: tuple[DataClassification, ...] = (
        DataClassification.PUBLIC,
        DataClassification.INTERNAL_OPERATIONAL,
        DataClassification.MINIMIZED_NON_PII,
    )
    notes: str = ""


class AIProviderAdapter(ABC):
    """Abstract interface that every UniteCare AI provider adapter must implement."""

    provider_id: AIProviderId
    is_mock: bool = False
    is_external: bool = True

    @abstractmethod
    def invoke(self, request: ProviderCallRequest) -> ProviderCallResult:
        """Execute a single bounded model invocation.

        Must raise structured `AIGatewayError` subclasses on failures.
        """

    def health_check(self) -> dict[str, Any]:
        """Return non-secret adapter health metadata."""
        return {
            "provider_id": self.provider_id.value,
            "is_mock": self.is_mock,
            "is_external": self.is_external,
        }


@dataclass
class _RegisteredProvider:
    adapter: AIProviderAdapter
    config: ProviderRuntimeConfig


class ProviderRegistry:
    """Registry mapping AIProviderId to its adapter and non-secret runtime config."""

    def __init__(self) -> None:
        self._providers: dict[AIProviderId, _RegisteredProvider] = {}

    def register(
        self,
        adapter: AIProviderAdapter,
        config: ProviderRuntimeConfig,
    ) -> None:
        self._providers[adapter.provider_id] = _RegisteredProvider(
            adapter=adapter,
            config=config,
        )

    def get_adapter(self, provider_id: AIProviderId) -> AIProviderAdapter | None:
        entry = self._providers.get(provider_id)
        return entry.adapter if entry else None

    def get_config(self, provider_id: AIProviderId) -> ProviderRuntimeConfig | None:
        entry = self._providers.get(provider_id)
        return entry.config if entry else None

    def list_configs(self) -> list[ProviderRuntimeConfig]:
        return [entry.config for entry in self._providers.values()]

    def is_available_for_dispatch(
        self,
        provider_id: AIProviderId,
        *,
        data_classification: DataClassification,
    ) -> tuple[bool, str | None]:
        entry = self._providers.get(provider_id)
        if entry is None:
            return False, f"Provider '{provider_id.value}' is not registered."
        cfg = entry.config
        if not cfg.enabled:
            return False, f"Provider '{provider_id.value}' is disabled."
        if entry.adapter.is_external and not cfg.api_key_configured:
            return (
                False,
                f"Provider '{provider_id.value}' credentials are not configured.",
            )
        if data_classification not in cfg.allowed_data_classifications:
            return (
                False,
                f"Provider '{provider_id.value}' is not eligible for '{data_classification.value}' data.",
            )
        return True, None


@dataclass
class ProviderCandidateDiagnostic:
    """Non-secret diagnostic record when evaluating candidate models."""

    model_id: str
    provider_id: AIProviderId
    eligible: bool
    reason: str = ""
    details: dict[str, Any] = field(default_factory=dict)
