"""AI provider adapters and registry package."""

from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
    ProviderCandidateDiagnostic,
    ProviderRegistry,
    ProviderRuntimeConfig,
)
from app.ai.providers.mock import MockAIProvider, MockBehavior, MockScenario
from app.ai.providers.openai_compatible import (
    OpenAICompatibleAdapter,
    StubExternalProviderAdapter,
)

__all__ = [
    "AIProviderAdapter",
    "MockAIProvider",
    "MockBehavior",
    "MockScenario",
    "OpenAICompatibleAdapter",
    "ProviderCallRequest",
    "ProviderCallResult",
    "ProviderCandidateDiagnostic",
    "ProviderRegistry",
    "ProviderRuntimeConfig",
    "StubExternalProviderAdapter",
]
