"""FastAPI dependency providers and persistent gateway builders for UniteCare AI Gateway (Phase 2)."""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session, sessionmaker

from app.ai.accounting import CooldownManager, UsageAccountant
from app.ai.gateway import UnifiedAIGateway, build_ai_gateway
from app.ai.persistence import PersistentCooldownManager, PersistentUsageAccountant
from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.members.models import WorkerProfile


def resolve_user_ai_assist_enabled(db: Session, user_id: UUID) -> bool:
    """Resolve authoritative user AI assistance preference from worker_profiles.

    Defaults to True when no WorkerProfile row exists yet, matching migration 0018.
    """
    pref = db.scalar(
        select(WorkerProfile.ai_assist_enabled).where(WorkerProfile.user_id == user_id)
    )
    return True if pref is None else bool(pref)


@lru_cache(maxsize=1)
def get_shared_cooldown_manager() -> CooldownManager:
    """Process-local fallback cooldown manager for isolated non-DB unit contexts."""
    return CooldownManager()


@lru_cache(maxsize=1)
def get_shared_usage_accountant() -> UsageAccountant:
    """Process-local fallback usage accountant for isolated non-DB unit contexts."""
    return UsageAccountant()


def _has_persistent_ai_tables(bind: Engine | Connection) -> bool:
    """Verify persistent AI accounting tables exist on the target bind."""
    try:
        inspector = sa_inspect(bind)
        return (
            inspector.has_table("ai_quota_counters")
            and inspector.has_table("ai_provider_cooldowns")
            and inspector.has_table("ai_usage_events")
        )
    except Exception:  # noqa: BLE001
        return False


def build_persistent_ai_gateway(
    settings: Settings,
    *,
    bind: Engine | Connection,
) -> UnifiedAIGateway:
    """Build a UnifiedAIGateway backed by PostgreSQL/SQLAlchemy persistent quota & cooldown tables."""
    factory = sessionmaker(
        bind=bind,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    cooldown_mgr = PersistentCooldownManager(
        session_factory=factory,
        failure_threshold=settings.ai_cooldown_failure_threshold,
        default_cooldown_seconds=settings.ai_cooldown_seconds,
    )
    accountant = PersistentUsageAccountant(session_factory=factory)
    return build_ai_gateway(
        settings=settings,
        cooldown_manager=cooldown_mgr,
        accountant=accountant,
    )


def resolve_ai_gateway(
    *,
    settings: Settings | None = None,
    db: Session | None = None,
    bind: Engine | Connection | None = None,
    gateway: UnifiedAIGateway | None = None,
) -> UnifiedAIGateway:
    """Resolve an AI gateway, preferring DB-backed persistent accounting whenever available."""
    if gateway is not None:
        return gateway
    cfg = settings or get_settings()
    target_bind = bind or (db.get_bind() if db is not None else None)
    if target_bind is not None and _has_persistent_ai_tables(target_bind):
        return build_persistent_ai_gateway(cfg, bind=target_bind)
    return build_ai_gateway(
        settings=cfg,
        cooldown_manager=get_shared_cooldown_manager(),
        accountant=get_shared_usage_accountant(),
    )


def get_ai_gateway(
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> UnifiedAIGateway:
    """Inject a configured UnifiedAIGateway backed by persistent DB quota & cooldown state."""
    return resolve_ai_gateway(settings=settings, db=db)
