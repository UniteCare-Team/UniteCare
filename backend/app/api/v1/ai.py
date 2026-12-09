"""FastAPI v1 endpoints for the UniteCare Unified AI Gateway (Phase 1)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.dependencies import get_ai_gateway
from app.ai.gateway import UnifiedAIGateway
from app.ai.schemas import AIGatewayStatusResponse
from app.database.session import get_db
from app.identity.contracts import AuthenticatedPrincipal
from app.members.models import WorkerProfile
from app.sessions.dependencies import get_current_principal

router = APIRouter()


@router.get(
    "/status",
    response_model=AIGatewayStatusResponse,
    summary="Unified AI Gateway status and task availability",
    description=(
        "Returns non-secret operational AI gateway status, zero-billing enforcement flags, "
        "canonical user AI preference state, and registered task-specific AI cluster metadata."
    ),
)
def get_ai_gateway_status(
    principal: Annotated[AuthenticatedPrincipal, Depends(get_current_principal)],
    gateway: Annotated[UnifiedAIGateway, Depends(get_ai_gateway)],
    db: Annotated[Session, Depends(get_db)],
) -> AIGatewayStatusResponse:
    """Backend source of truth for AI availability and task capabilities."""
    pref = db.scalar(
        select(WorkerProfile.ai_assist_enabled).where(
            WorkerProfile.user_id == principal.user_id
        )
    )
    user_ai_assist_enabled = True if pref is None else bool(pref)
    return gateway.get_status(user_ai_assist_enabled=user_ai_assist_enabled)
