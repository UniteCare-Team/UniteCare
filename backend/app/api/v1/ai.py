"""FastAPI v1 endpoints for the UniteCare Unified AI Gateway (Phase 2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_gateway, resolve_user_ai_assist_enabled
from app.ai.gateway import UnifiedAIGateway
from app.ai.schemas import (
    AIGatewayStatusResponse,
    AISmokeTestRequest,
    AISmokeTestResponse,
)
from app.ai.smoke_test import SmokeTestRejectedError, run_provider_smoke_test
from app.auth.contracts import SecurityAuditLogger
from app.auth.dependencies import get_audit_logger
from app.core.config import get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.onboarding.dependencies import require_platform_admin
from app.sessions.dependencies import get_current_principal

router = APIRouter()


@router.get(
    "/status",
    response_model=AIGatewayStatusResponse,
    summary="Unified AI Gateway status and task availability",
    description=(
        "Returns non-secret operational AI gateway status, zero-billing enforcement flags, "
        "canonical user AI preference state, persistent quota/cooldown status, and registered "
        "task-specific AI cluster availability without triggering live external probes."
    ),
)
def get_ai_gateway_status(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    gateway: Annotated[UnifiedAIGateway, Depends(get_ai_gateway)],
    db: Annotated[Session, Depends(get_db)],
) -> AIGatewayStatusResponse:
    """Backend source of truth for AI availability and task capabilities."""
    user_ai_assist_enabled = resolve_user_ai_assist_enabled(db, principal.user_id)
    return gateway.get_status(user_ai_assist_enabled=user_ai_assist_enabled)


@router.post(
    "/smoke-test",
    response_model=AISmokeTestResponse,
    summary="Temporary staging-only AI provider smoke test",
    description=(
        "Platform Admin-only, non-production endpoint to test a single allowlisted "
        "provider/model pair with a fixed synthetic non-PII prompt without enabling AI_ENABLED."
    ),
)
def run_ai_smoke_test(
    payload: AISmokeTestRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    gateway: Annotated[UnifiedAIGateway, Depends(get_ai_gateway)],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
) -> AISmokeTestResponse:
    """Execute a single bounded staging-only smoke test for one AI provider."""
    settings = get_settings()
    try:
        result = run_provider_smoke_test(
            provider_id=payload.provider_id,
            model_id=payload.model_id,
            settings=settings,
            provider_registry=gateway.providers,
        )
    except SmokeTestRejectedError as exc:
        if audit_logger is not None:
            audit_logger.log_auth_event(
                "ai.smoke_test",
                user_id=principal.user_id,
                details={
                    "provider_id": payload.provider_id.value,
                    "model_id": payload.model_id,
                    "outcome": "rejected",
                    "error_category": "policy_rejected",
                    "environment": settings.environment,
                },
            )
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    if audit_logger is not None:
        audit_logger.log_auth_event(
            "ai.smoke_test",
            user_id=principal.user_id,
            details={
                "provider_id": result.provider_id.value,
                "model_id": result.model_id,
                "outcome": result.status,
                "timestamp": result.timestamp,
                "error_category": result.error_category.value if result.error_category else None,
                "environment": result.environment,
            },
        )
    return result
