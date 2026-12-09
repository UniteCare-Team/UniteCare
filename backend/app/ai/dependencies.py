"""FastAPI dependency providers for the UniteCare Unified AI Gateway."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from app.ai.accounting import CooldownManager, UsageAccountant
from app.ai.gateway import UnifiedAIGateway, build_ai_gateway
from app.core.config import Settings, get_settings


@lru_cache(maxsize=1)
def get_shared_cooldown_manager() -> CooldownManager:
    """Process-local shared cooldown/circuit-breaker state."""
    return CooldownManager()


@lru_cache(maxsize=1)
def get_shared_usage_accountant() -> UsageAccountant:
    """Process-local shared lightweight usage accounting state."""
    return UsageAccountant()


def get_ai_gateway(
    settings: Annotated[Settings, Depends(get_settings)],
) -> UnifiedAIGateway:
    """Inject a configured UnifiedAIGateway instance sharing process cooldown & quota state."""
    return build_ai_gateway(
        settings=settings,
        cooldown_manager=get_shared_cooldown_manager(),
        accountant=get_shared_usage_accountant(),
    )
