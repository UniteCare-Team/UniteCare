"""FastAPI v1 endpoints for the UniteCare Unified AI Gateway (Phase 2)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_gateway, resolve_user_ai_assist_enabled
from app.ai.enums import AIProviderId
from app.ai.gateway import UnifiedAIGateway
from app.ai.schemas import AIGatewayStatusResponse
from app.ai.smoke_test import (
    SmokeTestRequest,
    SmokeTestResult,
    run_controlled_provider_smoke_test,
)
from app.auth.contracts import SecurityAuditLogger
from app.auth.dependencies import get_audit_logger
from app.core.config import get_settings
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.onboarding.dependencies import require_platform_admin
from app.sessions.dependencies import get_current_principal

router = APIRouter()

STAGING_SMOKE_TEST_ALLOWLIST: dict[AIProviderId, str] = {
    AIProviderId.GROQ: "llama-3.3-70b-versatile",
    AIProviderId.GEMINI: "gemini-2.5-flash",
    AIProviderId.OPENROUTER: "meta-llama/llama-3.3-70b-instruct:free",
    AIProviderId.NVIDIA_NIM: "meta/llama-3.1-8b-instruct",
    AIProviderId.CLOUDFLARE_WORKERS_AI: "@cf/meta/llama-3.1-8b-instruct",
}
STAGING_SMOKE_TEST_PROMPT = "Respond with exactly: OK"


class StagingAISmokeTestRequest(BaseModel):
    provider_id: AIProviderId
    model_id: str = Field(..., min_length=1, max_length=128)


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
    user_ai_assist_enabled = resolve_user_ai_assist_enabled(db, principal.user_id)
    return gateway.get_status(user_ai_assist_enabled=user_ai_assist_enabled)


@router.post(
    "/smoke-test",
    response_model=SmokeTestResult,
    summary="Temporary staging-only AI provider smoke test",
    description="Platform Admin with AAL2 MFA only; fixed synthetic prompt; staging only.",
)
def run_ai_smoke_test(
    payload: StagingAISmokeTestRequest,
    principal: Annotated[AuthenticatedPrincipal, Depends(require_platform_admin)],
    gateway: Annotated[UnifiedAIGateway, Depends(get_ai_gateway)],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
) -> SmokeTestResult:
    settings = get_settings()
    if not settings.is_staging:
        if audit_logger is not None:
            audit_logger.log_auth_event(
                "ai.smoke_test",
                user_id=principal.user_id,
                details={
                    "provider_id": payload.provider_id.value,
                    "model_id": payload.model_id,
                    "outcome": "rejected",
                    "error_category": "environment_policy",
                    "environment": settings.environment,
                },
            )
        raise HTTPException(
            status_code=403, detail="AI smoke test is only available in staging."
        )

    expected_model = STAGING_SMOKE_TEST_ALLOWLIST.get(payload.provider_id)
    if expected_model is None or payload.model_id != expected_model:
        if audit_logger is not None:
            audit_logger.log_auth_event(
                "ai.smoke_test",
                user_id=principal.user_id,
                details={
                    "provider_id": payload.provider_id.value,
                    "model_id": payload.model_id,
                    "outcome": "rejected",
                    "error_category": "allowlist_policy",
                    "environment": settings.environment,
                },
            )
        raise HTTPException(
            status_code=400, detail="Provider/model pair is not allowlisted."
        )

    result = run_controlled_provider_smoke_test(
        SmokeTestRequest(
            provider=payload.provider_id.value,
            model=payload.model_id,
            synthetic_prompt=STAGING_SMOKE_TEST_PROMPT,
            timeout_seconds=8.0,
            max_output_tokens=16,
            synthetic_data_confirmed=True,
        ),
        settings=settings,
        gateway=gateway,
    )
    if audit_logger is not None:
        audit_logger.log_auth_event(
            "ai.smoke_test",
            user_id=principal.user_id,
            details={
                "provider_id": result.provider_id,
                "model_id": result.model_id,
                "outcome": "ok" if result.success else "failed",
                "error_category": result.error_category.value
                if result.error_category
                else None,
                "environment": settings.environment,
            },
        )
    return result
