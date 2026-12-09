"""UniteCare Unified AI Gateway (Phase 2: Persistent Reliability & Live Providers)."""

from app.ai.accounting import CooldownManager, UsageAccountant, UsageEvent
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    ContextVerificationStatus,
    CooldownState,
    DataClassification,
    EvidenceStrength,
    MatchEligibilityState,
    Modality,
    TaskIdentifier,
)
from app.ai.exceptions import (
    AIBillingPolicyError,
    AICapabilityMismatchError,
    AIConfigurationError,
    AICooldownActiveError,
    AIGatewayError,
    AIPrivacyViolationError,
    AIProviderExecutionError,
    AIQuotaExceededError,
    AIRateLimitError,
    AITimeoutError,
    AIValidationError,
)
from app.ai.gateway import UnifiedAIGateway, build_ai_gateway
from app.ai.models import AIProviderCooldown, AIQuotaCounter, AIUsageEvent
from app.ai.persistence import PersistentCooldownManager, PersistentUsageAccountant
from app.ai.privacy import PrivacyInspectionResult, PrivacyPolicyEnforcer
from app.ai.registry import (
    ModelRegistry,
    TaskRegistry,
    build_default_model_registry,
    build_default_task_registry,
)
from app.ai.schemas import (
    AIGatewayStatusResponse,
    AIRequest,
    AIResponse,
    CapabilityProfile,
    MatchingVerificationInput,
    MatchingVerificationOutput,
    ModelSpec,
    TaskConfig,
)

__all__ = [
    "AIBillingPolicyError",
    "AICapabilityMismatchError",
    "AIConfigurationError",
    "AICooldownActiveError",
    "AIErrorCategory",
    "AIGatewayError",
    "AIGatewayStatusResponse",
    "AIPrivacyViolationError",
    "AIProviderCooldown",
    "AIProviderExecutionError",
    "AIProviderId",
    "AIQuotaCounter",
    "AIQuotaExceededError",
    "AIRateLimitError",
    "AIRequest",
    "AIResponse",
    "AITimeoutError",
    "AIUsageEvent",
    "AIValidationError",
    "CapabilityProfile",
    "ContextVerificationStatus",
    "CooldownManager",
    "CooldownState",
    "DataClassification",
    "EvidenceStrength",
    "MatchEligibilityState",
    "MatchingVerificationInput",
    "MatchingVerificationOutput",
    "Modality",
    "ModelRegistry",
    "ModelSpec",
    "PersistentCooldownManager",
    "PersistentUsageAccountant",
    "PrivacyInspectionResult",
    "PrivacyPolicyEnforcer",
    "TaskConfig",
    "TaskIdentifier",
    "TaskRegistry",
    "UnifiedAIGateway",
    "UsageAccountant",
    "UsageEvent",
    "build_ai_gateway",
    "build_default_model_registry",
    "build_default_task_registry",
]
