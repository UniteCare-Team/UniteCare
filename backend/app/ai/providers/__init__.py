"""Provider adapters for the UniteCare Unified AI Gateway (Phase 2)."""

from app.ai.providers.base import (
    AIProviderAdapter,
    ProviderCallRequest,
    ProviderCallResult,
    ProviderCandidateDiagnostic,
    ProviderRegistry,
    ProviderRuntimeConfig,
)
from app.ai.providers.cloudflare import CloudflareWorkersAIAdapter
from app.ai.providers.gemini import GeminiProviderAdapter
from app.ai.providers.groq import GroqProviderAdapter
from app.ai.providers.mock import MockAIProvider, MockBehavior, MockScenario
from app.ai.providers.nvidia_nim import NvidiaNimProviderAdapter
from app.ai.providers.openai_compatible import (
    OpenAICompatibleAdapter,
    StubExternalProviderAdapter,
)
from app.ai.providers.openrouter import OpenRouterFreeProviderAdapter

__all__ = [
    "AIProviderAdapter",
    "CloudflareWorkersAIAdapter",
    "GeminiProviderAdapter",
    "GroqProviderAdapter",
    "MockAIProvider",
    "MockBehavior",
    "MockScenario",
    "NvidiaNimProviderAdapter",
    "OpenAICompatibleAdapter",
    "OpenRouterFreeProviderAdapter",
    "ProviderCallRequest",
    "ProviderCallResult",
    "ProviderCandidateDiagnostic",
    "ProviderRegistry",
    "ProviderRuntimeConfig",
    "StubExternalProviderAdapter",
]
