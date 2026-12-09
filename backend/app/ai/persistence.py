"""PostgreSQL-backed persistent quota accounting and cooldown/circuit-breaker managers (Phase 2A).

Multi-worker & restart guarantees:
- Persists daily provider, task, and model quota counters in `ai_quota_counters`.
- Persists circuit-breaker and cooldown windows using UTC wall-clock timestamps in
  `ai_provider_cooldowns` so state survives restarts and coordinates across workers.
- Reserves quota atomically inside a short DB transaction with row-level locks
  (`SELECT ... FOR UPDATE`) before any external provider HTTP call runs, preventing
  concurrent workers from racing past configured free-tier daily caps.
- Records sanitized operational telemetry in `ai_usage_events` (zero prompts,
  request payloads, beneficiary PII, or API secrets).
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, desc, select, tuple_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.ai.accounting import CooldownManager, UsageAccountant, UsageEvent, _utcnow
from app.ai.enums import AIErrorCategory, AIProviderId, CooldownState
from app.ai.models import AIProviderCooldown, AIQuotaCounter, AIUsageEvent


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _is_postgresql(session: Session) -> bool:
    bind = session.get_bind()
    return bind is not None and bind.dialect.name == "postgresql"


# SQLite does not support SELECT ... FOR UPDATE; serialize SQLite fallback transactions
# while PostgreSQL relies strictly on database-level row locks across workers/processes.
_SQLITE_TX_LOCK = threading.Lock()


def _make_session_scope(
    *,
    session_factory: sessionmaker[Session] | Callable[[], Session] | None,
    session: Session | None,
) -> Callable[[], Iterator[Session]]:
    """Build a short transaction context manager.

    When `session_factory` is provided, each persistence operation runs in its own
    short-lived committed transaction so quota reservations and cooldown opens are
    immediately visible across workers and unaffected by outer business rollbacks.
    When an explicit `session` is injected (e.g. single-session unit test), it flushes
    without forcibly closing the caller's session.
    """
    if session_factory is None and session is None:
        raise ValueError(
            "Either session_factory or session must be provided for persistent AI accounting."
        )

    @contextmanager
    def _scope() -> Iterator[Session]:
        if session_factory is not None:
            db = session_factory()
            use_sqlite_lock = not _is_postgresql(db)
            if use_sqlite_lock:
                _SQLITE_TX_LOCK.acquire()
            try:
                yield db
                db.commit()
            except Exception:
                db.rollback()
                raise
            finally:
                db.close()
                if use_sqlite_lock:
                    _SQLITE_TX_LOCK.release()
        else:
            assert session is not None
            use_sqlite_lock = not _is_postgresql(session)
            if use_sqlite_lock:
                _SQLITE_TX_LOCK.acquire()
            try:
                yield session
                session.flush()
            finally:
                if use_sqlite_lock:
                    _SQLITE_TX_LOCK.release()

    return _scope


class PersistentCooldownManager(CooldownManager):
    """Database-backed cross-worker circuit breaker and cooldown manager."""

    is_persistent: bool = True

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session] | Callable[[], Session] | None = None,
        session: Session | None = None,
        failure_threshold: int = 3,
        default_cooldown_seconds: int = 120,
    ) -> None:
        super().__init__(
            failure_threshold=failure_threshold,
            default_cooldown_seconds=default_cooldown_seconds,
        )
        self._scope = _make_session_scope(
            session_factory=session_factory, session=session
        )

    def _ensure_cooldown_row(
        self,
        db: Session,
        *,
        cooldown_key: str,
        provider_id: AIProviderId,
        model_id: str | None,
        now: datetime,
    ) -> None:
        if _is_postgresql(db):
            stmt = (
                pg_insert(AIProviderCooldown)
                .values(
                    id=uuid4(),
                    cooldown_key=cooldown_key,
                    provider_id=provider_id.value,
                    model_id=model_id,
                    state=CooldownState.CLOSED.value,
                    consecutive_failures=0,
                    updated_at=now,
                )
                .on_conflict_do_nothing(index_elements=["cooldown_key"])
            )
            db.execute(stmt)
            return

        existing = db.execute(
            select(AIProviderCooldown.id).where(
                AIProviderCooldown.cooldown_key == cooldown_key
            )
        ).scalar_one_or_none()
        if existing is None:
            try:
                with db.begin_nested():
                    db.add(
                        AIProviderCooldown(
                            cooldown_key=cooldown_key,
                            provider_id=provider_id.value,
                            model_id=model_id,
                            state=CooldownState.CLOSED.value,
                            consecutive_failures=0,
                            updated_at=now,
                        )
                    )
                    db.flush()
            except IntegrityError:
                pass

    def check_state(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
        *,
        now_monotonic: float | None = None,
        now_utc: datetime | None = None,
    ) -> tuple[CooldownState, float]:
        """Return (CooldownState, remaining_seconds), transitioning expired OPEN -> HALF_OPEN."""
        del now_monotonic
        now = _ensure_utc(now_utc) or _utcnow()
        keys = [self._key(provider_id, model_id)]
        provider_wide_key = self._key(provider_id, None)
        if provider_wide_key not in keys:
            keys.append(provider_wide_key)

        with self._scope() as db:
            stmt = select(AIProviderCooldown).where(
                AIProviderCooldown.cooldown_key.in_(keys)
            )
            if _is_postgresql(db):
                stmt = stmt.order_by(AIProviderCooldown.cooldown_key).with_for_update()
            rows = {r.cooldown_key: r for r in db.execute(stmt).scalars().all()}

            half_open_found = False
            for key in keys:
                row = rows.get(key)
                if row is None:
                    continue
                if row.state == CooldownState.OPEN.value:
                    opened_until = _ensure_utc(row.opened_until)
                    if opened_until is not None and opened_until > now:
                        remaining = (opened_until - now).total_seconds()
                        return CooldownState.OPEN, round(remaining, 2)
                    row.state = CooldownState.HALF_OPEN.value
                    row.updated_at = now
                    half_open_found = True
                elif row.state == CooldownState.HALF_OPEN.value:
                    half_open_found = True

            if half_open_found:
                return CooldownState.HALF_OPEN, 0.0
            return CooldownState.CLOSED, 0.0

    def is_in_cooldown(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
        *,
        now_monotonic: float | None = None,
        now_utc: datetime | None = None,
    ) -> bool:
        state, _ = self.check_state(
            provider_id, model_id, now_monotonic=now_monotonic, now_utc=now_utc
        )
        return state == CooldownState.OPEN

    def record_success(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
        *,
        now_utc: datetime | None = None,
    ) -> None:
        now = _ensure_utc(now_utc) or _utcnow()
        keys = [self._key(provider_id, model_id)]
        provider_wide_key = self._key(provider_id, None)
        if provider_wide_key not in keys:
            keys.append(provider_wide_key)

        with self._scope() as db:
            stmt = select(AIProviderCooldown).where(
                AIProviderCooldown.cooldown_key.in_(keys)
            )
            if _is_postgresql(db):
                stmt = stmt.order_by(AIProviderCooldown.cooldown_key).with_for_update()
            rows = db.execute(stmt).scalars().all()
            for row in rows:
                row.state = CooldownState.CLOSED.value
                row.consecutive_failures = 0
                row.opened_until = None
                row.last_reason = None
                row.last_success_at = now
                row.updated_at = now

    def record_failure(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
        *,
        is_rate_limit: bool = False,
        cooldown_seconds: int | None = None,
        retry_after_seconds: float | None = None,
        reason: str | None = None,
        now_monotonic: float | None = None,
        now_utc: datetime | None = None,
    ) -> bool:
        """Persist a failure and return True if OPEN cooldown was triggered."""
        del now_monotonic
        now = _ensure_utc(now_utc) or _utcnow()
        base_cd = float(
            cooldown_seconds
            if cooldown_seconds is not None
            else self._default_cooldown_seconds
        )
        effective_cd = max(base_cd, float(retry_after_seconds or 0.0))
        key = self._key(provider_id, model_id)
        safe_reason = (reason or "")[:128] or None

        with self._scope() as db:
            self._ensure_cooldown_row(
                db,
                cooldown_key=key,
                provider_id=provider_id,
                model_id=model_id,
                now=now,
            )
            stmt = select(AIProviderCooldown).where(
                AIProviderCooldown.cooldown_key == key
            )
            if _is_postgresql(db):
                stmt = stmt.with_for_update()
            row = db.execute(stmt).scalar_one()

            # Transition expired OPEN -> HALF_OPEN before evaluating failure
            if row.state == CooldownState.OPEN.value:
                opened_until = _ensure_utc(row.opened_until)
                if opened_until is None or opened_until <= now:
                    row.state = CooldownState.HALF_OPEN.value

            row.consecutive_failures += 1
            row.last_reason = safe_reason
            row.last_failure_at = now
            row.updated_at = now

            should_open = (
                is_rate_limit
                or row.state == CooldownState.HALF_OPEN.value
                or row.consecutive_failures >= self._failure_threshold
            )
            if should_open:
                row.state = CooldownState.OPEN.value
                row.opened_until = now + timedelta(seconds=effective_cd)
                return True
            return False

    def get_provider_status(
        self,
        provider_id: AIProviderId,
        *,
        now_monotonic: float | None = None,
        now_utc: datetime | None = None,
    ) -> tuple[CooldownState, float, str | None]:
        """Return worst active cooldown state across provider & its models."""
        del now_monotonic
        now = _ensure_utc(now_utc) or _utcnow()
        best_state = CooldownState.CLOSED
        best_remaining = 0.0
        best_reason: str | None = None

        with self._scope() as db:
            rows = (
                db.execute(
                    select(AIProviderCooldown).where(
                        AIProviderCooldown.provider_id == provider_id.value
                    )
                )
                .scalars()
                .all()
            )
            for row in rows:
                if row.state == CooldownState.OPEN.value:
                    opened_until = _ensure_utc(row.opened_until)
                    if opened_until is not None and opened_until > now:
                        remaining = (opened_until - now).total_seconds()
                        if (
                            best_state != CooldownState.OPEN
                            or remaining > best_remaining
                        ):
                            best_state = CooldownState.OPEN
                            best_remaining = round(remaining, 2)
                            best_reason = row.last_reason
                        continue
                    row.state = CooldownState.HALF_OPEN.value
                    row.updated_at = now
                if (
                    row.state == CooldownState.HALF_OPEN.value
                    and best_state == CooldownState.CLOSED
                ):
                    best_state = CooldownState.HALF_OPEN
                    best_reason = row.last_reason

        return best_state, best_remaining, best_reason

    def reset(self) -> None:
        with self._scope() as db:
            db.execute(delete(AIProviderCooldown))


class PersistentUsageAccountant(UsageAccountant):
    """Database-backed concurrency-safe daily quota and sanitized telemetry tracker."""

    is_persistent: bool = True

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session] | Callable[[], Session] | None = None,
        session: Session | None = None,
        max_events: int = 500,
    ) -> None:
        super().__init__(max_events=max_events)
        self._scope = _make_session_scope(
            session_factory=session_factory, session=session
        )

    @staticmethod
    def _model_scope_key(provider_id: AIProviderId, model_id: str) -> str:
        return f"{provider_id.value}:{model_id}"[:160]

    def _ensure_counters(
        self,
        db: Session,
        scopes: list[tuple[str, str]],
        window_date: date,
        now: datetime,
    ) -> None:
        canonical = sorted(set(scopes))
        if not canonical:
            return
        if _is_postgresql(db):
            values = [
                {
                    "id": uuid4(),
                    "scope_type": stype,
                    "scope_key": skey,
                    "window_date": window_date,
                    "request_count": 0,
                    "success_count": 0,
                    "failure_count": 0,
                    "rate_limit_count": 0,
                    "cooldown_count": 0,
                    "fallback_count": 0,
                    "quota_exhausted_count": 0,
                    "input_tokens": 0,
                    "output_tokens": 0,
                    "total_latency_ms": 0.0,
                    "updated_at": now,
                }
                for stype, skey in canonical
            ]
            stmt = (
                pg_insert(AIQuotaCounter)
                .values(values)
                .on_conflict_do_nothing(
                    index_elements=["scope_type", "scope_key", "window_date"]
                )
            )
            db.execute(stmt)
            return

        for stype, skey in canonical:
            existing = db.execute(
                select(AIQuotaCounter.id).where(
                    AIQuotaCounter.scope_type == stype,
                    AIQuotaCounter.scope_key == skey,
                    AIQuotaCounter.window_date == window_date,
                )
            ).scalar_one_or_none()
            if existing is None:
                try:
                    with db.begin_nested():
                        db.add(
                            AIQuotaCounter(
                                scope_type=stype,
                                scope_key=skey,
                                window_date=window_date,
                                updated_at=now,
                            )
                        )
                        db.flush()
                except IntegrityError:
                    pass

    def _load_counters_for_update(
        self,
        db: Session,
        scopes: list[tuple[str, str]],
        window_date: date,
    ) -> dict[tuple[str, str], AIQuotaCounter]:
        canonical = sorted(set(scopes))
        stmt = (
            select(AIQuotaCounter)
            .where(
                AIQuotaCounter.window_date == window_date,
                tuple_(AIQuotaCounter.scope_type, AIQuotaCounter.scope_key).in_(
                    canonical
                ),
            )
            .order_by(AIQuotaCounter.scope_type, AIQuotaCounter.scope_key)
        )
        if _is_postgresql(db):
            stmt = stmt.with_for_update()
        rows = db.execute(stmt).scalars().all()
        return {(r.scope_type, r.scope_key): r for r in rows}

    def check_quota(
        self,
        *,
        provider_id: AIProviderId,
        task_id: str,
        provider_daily_limit: int,
        task_daily_limit: int,
        model_id: str | None = None,
        model_daily_limit: int | None = None,
        window_date: date | None = None,
    ) -> tuple[bool, str | None]:
        today = window_date or _utcnow().date()
        scopes: list[tuple[str, str]] = [
            ("provider", provider_id.value),
            ("task", task_id),
        ]
        model_key = (
            self._model_scope_key(provider_id, model_id)
            if model_id and model_daily_limit is not None
            else None
        )
        if model_key:
            scopes.append(("model", model_key))

        with self._scope() as db:
            rows = (
                db.execute(
                    select(AIQuotaCounter).where(
                        AIQuotaCounter.window_date == today,
                        tuple_(AIQuotaCounter.scope_type, AIQuotaCounter.scope_key).in_(
                            scopes
                        ),
                    )
                )
                .scalars()
                .all()
            )
            by_scope = {(r.scope_type, r.scope_key): r.request_count for r in rows}

        if by_scope.get(("provider", provider_id.value), 0) >= provider_daily_limit:
            return (
                False,
                f"Provider '{provider_id.value}' daily free-tier request limit ({provider_daily_limit}) reached.",
            )
        if by_scope.get(("task", task_id), 0) >= task_daily_limit:
            return (
                False,
                f"Task '{task_id}' daily request limit ({task_daily_limit}) reached.",
            )
        if (
            model_key
            and model_daily_limit is not None
            and by_scope.get(("model", model_key), 0) >= model_daily_limit
        ):
            return (
                False,
                f"Model '{model_id}' daily free-tier request limit ({model_daily_limit}) reached.",
            )
        return True, None

    def reserve_quota(
        self,
        *,
        provider_id: AIProviderId,
        task_id: str,
        provider_daily_limit: int,
        task_daily_limit: int,
        model_id: str | None = None,
        model_daily_limit: int | None = None,
        request_id: str | None = None,
        window_date: date | None = None,
    ) -> tuple[bool, str | None]:
        """Atomically check and reserve 1 request slot under PostgreSQL row locks."""
        now = _utcnow()
        today = window_date or now.date()
        scopes: list[tuple[str, str]] = [
            ("provider", provider_id.value),
            ("task", task_id),
        ]
        model_key = self._model_scope_key(provider_id, model_id) if model_id else None
        if model_key:
            scopes.append(("model", model_key))

        with self._scope() as db:
            self._ensure_counters(db, scopes, today, now)
            locked = self._load_counters_for_update(db, scopes, today)
            pc = locked[("provider", provider_id.value)]
            tc = locked[("task", task_id)]
            mc = locked.get(("model", model_key)) if model_key else None

            exhausted_reason: str | None = None
            if pc.request_count >= provider_daily_limit:
                pc.quota_exhausted_count += 1
                pc.updated_at = now
                exhausted_reason = (
                    f"Provider '{provider_id.value}' daily free-tier request limit "
                    f"({provider_daily_limit}) reached."
                )
            elif tc.request_count >= task_daily_limit:
                tc.quota_exhausted_count += 1
                tc.updated_at = now
                exhausted_reason = f"Task '{task_id}' daily request limit ({task_daily_limit}) reached."
            elif (
                mc is not None
                and model_daily_limit is not None
                and mc.request_count >= model_daily_limit
            ):
                mc.quota_exhausted_count += 1
                mc.updated_at = now
                exhausted_reason = (
                    f"Model '{model_id}' daily free-tier request limit "
                    f"({model_daily_limit}) reached."
                )

            if exhausted_reason is not None:
                db.add(
                    AIUsageEvent(
                        request_id=(request_id or "quota-check")[:64],
                        task_id=task_id[:64],
                        provider_id=provider_id.value[:64],
                        model_id=model_id[:128] if model_id else None,
                        success=False,
                        latency_ms=0.0,
                        input_tokens=0,
                        output_tokens=0,
                        rate_limited=False,
                        cooldown_triggered=False,
                        fallback_used=False,
                        quota_exhausted=True,
                        error_category=AIErrorCategory.QUOTA_EXHAUSTED.value,
                        created_at=now,
                    )
                )
                return False, exhausted_reason

            pc.request_count += 1
            pc.updated_at = now
            tc.request_count += 1
            tc.updated_at = now
            if mc is not None:
                mc.request_count += 1
                mc.updated_at = now
            return True, None

    def record_event(
        self, event: UsageEvent, *, count_against_quota: bool = True
    ) -> None:
        now = _ensure_utc(event.timestamp) or _utcnow()
        today = now.date()
        scopes: list[tuple[str, str]] = [("task", event.task_id)]
        if event.provider_id is not None:
            scopes.append(("provider", event.provider_id.value))
            if event.model_id:
                scopes.append(
                    ("model", self._model_scope_key(event.provider_id, event.model_id))
                )

        in_tokens = max(0, int(event.input_tokens))
        out_tokens = max(0, int(event.output_tokens))
        latency = max(0.0, float(event.latency_ms))

        with self._scope() as db:
            self._ensure_counters(db, scopes, today, now)
            locked = self._load_counters_for_update(db, scopes, today)
            for row in locked.values():
                if count_against_quota:
                    row.request_count += 1
                if event.success:
                    row.success_count += 1
                else:
                    row.failure_count += 1
                if event.rate_limited:
                    row.rate_limit_count += 1
                if event.cooldown_triggered:
                    row.cooldown_count += 1
                if event.fallback_used:
                    row.fallback_count += 1
                if event.quota_exhausted:
                    row.quota_exhausted_count += 1
                row.input_tokens += in_tokens
                row.output_tokens += out_tokens
                row.total_latency_ms += latency
                row.updated_at = now

            db.add(
                AIUsageEvent(
                    request_id=event.request_id[:64],
                    task_id=event.task_id[:64],
                    provider_id=event.provider_id.value[:64]
                    if event.provider_id
                    else None,
                    model_id=event.model_id[:128] if event.model_id else None,
                    success=bool(event.success),
                    latency_ms=latency,
                    input_tokens=in_tokens,
                    output_tokens=out_tokens,
                    rate_limited=bool(event.rate_limited),
                    cooldown_triggered=bool(event.cooldown_triggered),
                    fallback_used=bool(event.fallback_used),
                    quota_exhausted=bool(event.quota_exhausted),
                    error_category=event.error_category.value[:64]
                    if event.error_category
                    else None,
                    created_at=now,
                )
            )

    def get_provider_requests_today(
        self, provider_id: AIProviderId, *, window_date: date | None = None
    ) -> int:
        today = window_date or _utcnow().date()
        with self._scope() as db:
            val = db.execute(
                select(AIQuotaCounter.request_count).where(
                    AIQuotaCounter.scope_type == "provider",
                    AIQuotaCounter.scope_key == provider_id.value,
                    AIQuotaCounter.window_date == today,
                )
            ).scalar_one_or_none()
            return int(val or 0)

    def get_task_requests_today(
        self, task_id: str, *, window_date: date | None = None
    ) -> int:
        today = window_date or _utcnow().date()
        with self._scope() as db:
            val = db.execute(
                select(AIQuotaCounter.request_count).where(
                    AIQuotaCounter.scope_type == "task",
                    AIQuotaCounter.scope_key == task_id,
                    AIQuotaCounter.window_date == today,
                )
            ).scalar_one_or_none()
            return int(val or 0)

    def get_model_requests_today(
        self,
        provider_id: AIProviderId,
        model_id: str,
        *,
        window_date: date | None = None,
    ) -> int:
        today = window_date or _utcnow().date()
        model_key = self._model_scope_key(provider_id, model_id)
        with self._scope() as db:
            val = db.execute(
                select(AIQuotaCounter.request_count).where(
                    AIQuotaCounter.scope_type == "model",
                    AIQuotaCounter.scope_key == model_key,
                    AIQuotaCounter.window_date == today,
                )
            ).scalar_one_or_none()
            return int(val or 0)

    def get_recent_events(self, limit: int = 50) -> list[UsageEvent]:
        capped = max(1, min(limit, 500))
        with self._scope() as db:
            rows = (
                db.execute(
                    select(AIUsageEvent)
                    .order_by(desc(AIUsageEvent.created_at))
                    .limit(capped)
                )
                .scalars()
                .all()
            )
        events: list[UsageEvent] = []
        for r in reversed(rows):
            prov = AIProviderId(r.provider_id) if r.provider_id else None
            err = AIErrorCategory(r.error_category) if r.error_category else None
            events.append(
                UsageEvent(
                    timestamp=_ensure_utc(r.created_at) or _utcnow(),
                    request_id=r.request_id,
                    task_id=r.task_id,
                    provider_id=prov,
                    model_id=r.model_id,
                    success=r.success,
                    latency_ms=r.latency_ms,
                    input_tokens=r.input_tokens,
                    output_tokens=r.output_tokens,
                    rate_limited=r.rate_limited,
                    cooldown_triggered=r.cooldown_triggered,
                    fallback_used=r.fallback_used,
                    quota_exhausted=r.quota_exhausted,
                    error_category=err,
                )
            )
        return events

    def snapshot_summary(
        self, *, window_date: date | None = None
    ) -> dict[str, dict[str, Any]]:
        today = window_date or _utcnow().date()
        with self._scope() as db:
            rows = (
                db.execute(
                    select(AIQuotaCounter).where(AIQuotaCounter.window_date == today)
                )
                .scalars()
                .all()
            )
        result: dict[str, dict[str, Any]] = {
            "providers": {},
            "tasks": {},
            "models": {},
        }
        bucket_map = {"provider": "providers", "task": "tasks", "model": "models"}
        for r in rows:
            target = bucket_map.get(r.scope_type)
            if target is None:
                continue
            result[target][r.scope_key] = {
                "requests": r.request_count,
                "successes": r.success_count,
                "tokens": r.input_tokens + r.output_tokens,
                "input_tokens": r.input_tokens,
                "output_tokens": r.output_tokens,
                "failures": r.failure_count,
                "rate_limits": r.rate_limit_count,
                "cooldowns": r.cooldown_count,
                "fallbacks": r.fallback_count,
                "quota_exhausted": r.quota_exhausted_count,
                "total_latency_ms": round(r.total_latency_ms, 2),
            }
        return result

    def prune_old_records(self, *, retention_days: int = 30) -> int:
        """Delete operational AI telemetry/counters older than retention_days."""
        cutoff_dt = _utcnow() - timedelta(days=max(1, retention_days))
        cutoff_date = cutoff_dt.date()
        with self._scope() as db:
            ev_res = db.execute(
                delete(AIUsageEvent).where(AIUsageEvent.created_at < cutoff_dt)
            )
            cnt_res = db.execute(
                delete(AIQuotaCounter).where(AIQuotaCounter.window_date < cutoff_date)
            )
            return int((ev_res.rowcount or 0) + (cnt_res.rowcount or 0))
