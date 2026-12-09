"""SQLAlchemy persistence models for UniteCare Unified AI Gateway (Phase 2A).

Strict privacy invariant:
- These tables store ONLY operational counters, cooldown/circuit-breaker states,
  and sanitized telemetry metadata.
- Prompts, raw request payloads, beneficiary details, confidential outputs, and
  API keys must NEVER be stored in any column of these tables.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def _utcnow() -> datetime:
    """Return current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


class AIQuotaCounter(Base):
    """Concurrency-safe daily quota and operational counter per provider, task, or model."""

    __tablename__ = "ai_quota_counters"
    __table_args__ = (
        UniqueConstraint(
            "scope_type",
            "scope_key",
            "window_date",
            name="uq_ai_quota_counters_scope_window",
        ),
        CheckConstraint(
            "scope_type IN ('provider', 'task', 'model')",
            name="scope_type_valid",
        ),
        CheckConstraint(
            "request_count >= 0 AND success_count >= 0 AND failure_count >= 0 "
            "AND rate_limit_count >= 0 AND cooldown_count >= 0 "
            "AND fallback_count >= 0 AND quota_exhausted_count >= 0",
            name="counts_non_negative",
        ),
        Index("ix_ai_quota_counters_window_date", "window_date"),
        Index(
            "ix_ai_quota_counters_scope_lookup",
            "scope_type",
            "scope_key",
            "window_date",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    scope_type: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(160), nullable=False)
    window_date: Mapped[date] = mapped_column(Date, nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failure_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rate_limit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cooldown_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fallback_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quota_exhausted_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AIProviderCooldown(Base):
    """Cross-worker persistent circuit-breaker and cooldown state for providers/models."""

    __tablename__ = "ai_provider_cooldowns"
    __table_args__ = (
        CheckConstraint(
            "state IN ('closed', 'open', 'half_open')",
            name="state_valid",
        ),
        CheckConstraint(
            "consecutive_failures >= 0",
            name="consecutive_failures_non_negative",
        ),
        Index("ix_ai_provider_cooldowns_provider_id", "provider_id"),
        Index("ix_ai_provider_cooldowns_state_opened", "state", "opened_until"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    cooldown_key: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    state: Mapped[str] = mapped_column(String(16), nullable=False, default="closed")
    consecutive_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    opened_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_reason: Mapped[str | None] = mapped_column(String(128), nullable=True)
    last_failure_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_success_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class AIUsageEvent(Base):
    """Sanitized operational audit event for AI gateway executions (zero PII/prompts)."""

    __tablename__ = "ai_usage_events"
    __table_args__ = (
        CheckConstraint(
            "latency_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0",
            name="metrics_non_negative",
        ),
        Index("ix_ai_usage_events_created_at", "created_at"),
        Index("ix_ai_usage_events_provider_created", "provider_id", "created_at"),
        Index("ix_ai_usage_events_task_created", "task_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    task_id: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rate_limited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cooldown_triggered: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quota_exhausted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
