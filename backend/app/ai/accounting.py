"""Lightweight usage accounting, quota limits, and cooldown/circuit-breaker foundation.

Multi-instance note:
- Phase 1 stores quota counters and cooldown records in process-local memory
  protected by a `threading.Lock`.
- When running multiple backend processes or replicas (e.g. multiple Gunicorn/Uvicorn
  workers or Render instances), cooldown and daily quota counters are **per-process**
  and are NOT globally shared across instances.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from app.ai.enums import AIErrorCategory, AIProviderId, CooldownState


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class UsageEvent:
    """Sanitized operational telemetry for a single AI gateway attempt/request.

    Strictly excludes prompts, beneficiary data, API keys, and raw outputs.
    """

    timestamp: datetime
    request_id: str
    task_id: str
    provider_id: AIProviderId | None
    model_id: str | None
    success: bool
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    rate_limited: bool = False
    cooldown_triggered: bool = False
    fallback_used: bool = False
    quota_exhausted: bool = False
    error_category: AIErrorCategory | None = None


@dataclass
class _CooldownEntry:
    state: CooldownState = CooldownState.CLOSED
    consecutive_failures: int = 0
    opened_until_monotonic: float = 0.0
    last_reason: str | None = None


class CooldownManager:
    """Thread-safe per-process circuit breaker and cooldown manager."""

    is_persistent: bool = False

    def __init__(
        self,
        *,
        failure_threshold: int = 3,
        default_cooldown_seconds: int = 120,
    ) -> None:
        self._failure_threshold = max(1, failure_threshold)
        self._default_cooldown_seconds = max(1, default_cooldown_seconds)
        self._entries: dict[str, _CooldownEntry] = {}
        self._lock = threading.Lock()

    @staticmethod
    def _key(provider_id: AIProviderId, model_id: str | None = None) -> str:
        return f"{provider_id.value}:{model_id or '*'}"

    def _get_entry(self, key: str) -> _CooldownEntry:
        entry = self._entries.get(key)
        if entry is None:
            entry = _CooldownEntry()
            self._entries[key] = entry
        return entry

    def check_state(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
        *,
        now_monotonic: float | None = None,
    ) -> tuple[CooldownState, float]:
        """Return (CooldownState, remaining_seconds) and transition expired OPEN -> HALF_OPEN."""
        now = time.monotonic() if now_monotonic is None else now_monotonic
        with self._lock:
            for key in (
                self._key(provider_id, model_id),
                self._key(provider_id, None),
            ):
                entry = self._entries.get(key)
                if entry is None:
                    continue
                if entry.state == CooldownState.OPEN:
                    remaining = entry.opened_until_monotonic - now
                    if remaining > 0:
                        return CooldownState.OPEN, round(remaining, 2)
                    entry.state = CooldownState.HALF_OPEN
                    return CooldownState.HALF_OPEN, 0.0
                if entry.state == CooldownState.HALF_OPEN:
                    return CooldownState.HALF_OPEN, 0.0
            return CooldownState.CLOSED, 0.0

    def is_in_cooldown(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
        *,
        now_monotonic: float | None = None,
    ) -> bool:
        state, _ = self.check_state(provider_id, model_id, now_monotonic=now_monotonic)
        return state == CooldownState.OPEN

    def record_success(
        self,
        provider_id: AIProviderId,
        model_id: str | None = None,
    ) -> None:
        with self._lock:
            for key in (
                self._key(provider_id, model_id),
                self._key(provider_id, None),
            ):
                entry = self._entries.get(key)
                if entry is not None:
                    entry.state = CooldownState.CLOSED
                    entry.consecutive_failures = 0
                    entry.opened_until_monotonic = 0.0
                    entry.last_reason = None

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
    ) -> bool:
        """Record a failure and return True if cooldown (OPEN circuit) was triggered."""
        now = time.monotonic() if now_monotonic is None else now_monotonic
        base_cd = float(
            cooldown_seconds
            if cooldown_seconds is not None
            else self._default_cooldown_seconds
        )
        effective_cd = max(base_cd, float(retry_after_seconds or 0.0))

        with self._lock:
            key = self._key(provider_id, model_id)
            entry = self._get_entry(key)
            entry.consecutive_failures += 1
            entry.last_reason = reason

            # Rate limits or half-open probe failures open the circuit immediately
            should_open = (
                is_rate_limit
                or entry.state == CooldownState.HALF_OPEN
                or entry.consecutive_failures >= self._failure_threshold
            )
            if should_open:
                entry.state = CooldownState.OPEN
                entry.opened_until_monotonic = now + effective_cd
                return True
            return False

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()

    def get_provider_status(
        self,
        provider_id: AIProviderId,
        *,
        now_monotonic: float | None = None,
    ) -> tuple[CooldownState, float, str | None]:
        """Return worst active cooldown state across provider & its models for status reporting."""
        now = time.monotonic() if now_monotonic is None else now_monotonic
        prefix = f"{provider_id.value}:"
        best_state = CooldownState.CLOSED
        best_remaining = 0.0
        best_reason: str | None = None
        with self._lock:
            for key, entry in self._entries.items():
                if not key.startswith(prefix):
                    continue
                if entry.state == CooldownState.OPEN:
                    remaining = entry.opened_until_monotonic - now
                    if remaining > 0:
                        if (
                            best_state != CooldownState.OPEN
                            or remaining > best_remaining
                        ):
                            best_state = CooldownState.OPEN
                            best_remaining = round(remaining, 2)
                            best_reason = entry.last_reason
                        continue
                    entry.state = CooldownState.HALF_OPEN
                if (
                    entry.state == CooldownState.HALF_OPEN
                    and best_state == CooldownState.CLOSED
                ):
                    best_state = CooldownState.HALF_OPEN
                    best_reason = entry.last_reason
        return best_state, best_remaining, best_reason


@dataclass
class _DailyCounter:
    day: date = field(default_factory=lambda: _utcnow().date())
    requests: int = 0
    successes: int = 0
    tokens: int = 0
    rate_limits: int = 0
    cooldowns: int = 0
    failures: int = 0
    fallbacks: int = 0
    quota_exhausted: int = 0
    total_latency_ms: float = 0.0

    def roll_if_needed(self, current_day: date) -> None:
        if self.day != current_day:
            self.day = current_day
            self.requests = 0
            self.successes = 0
            self.tokens = 0
            self.rate_limits = 0
            self.cooldowns = 0
            self.failures = 0
            self.fallbacks = 0
            self.quota_exhausted = 0
            self.total_latency_ms = 0.0


class UsageAccountant:
    """Thread-safe per-process quota and telemetry tracker (zero sensitive data stored)."""

    is_persistent: bool = False

    def __init__(self, *, max_events: int = 500) -> None:
        self._lock = threading.Lock()
        self._provider_counters: dict[str, _DailyCounter] = {}
        self._task_counters: dict[str, _DailyCounter] = {}
        self._model_counters: dict[str, _DailyCounter] = {}
        self._events: deque[UsageEvent] = deque(maxlen=max(10, max_events))

    def _provider_counter(self, provider_id: AIProviderId) -> _DailyCounter:
        today = _utcnow().date()
        c = self._provider_counters.get(provider_id.value)
        if c is None:
            c = _DailyCounter(day=today)
            self._provider_counters[provider_id.value] = c
        c.roll_if_needed(today)
        return c

    def _task_counter(self, task_id: str) -> _DailyCounter:
        today = _utcnow().date()
        c = self._task_counters.get(task_id)
        if c is None:
            c = _DailyCounter(day=today)
            self._task_counters[task_id] = c
        c.roll_if_needed(today)
        return c

    def _model_counter(self, provider_id: AIProviderId, model_id: str) -> _DailyCounter:
        today = _utcnow().date()
        key = f"{provider_id.value}:{model_id}"
        c = self._model_counters.get(key)
        if c is None:
            c = _DailyCounter(day=today)
            self._model_counters[key] = c
        c.roll_if_needed(today)
        return c

    def check_quota(
        self,
        *,
        provider_id: AIProviderId,
        task_id: str,
        provider_daily_limit: int,
        task_daily_limit: int,
        model_id: str | None = None,
        model_daily_limit: int | None = None,
    ) -> tuple[bool, str | None]:
        with self._lock:
            pc = self._provider_counter(provider_id)
            if pc.requests >= provider_daily_limit:
                return (
                    False,
                    f"Provider '{provider_id.value}' daily free-tier request limit ({provider_daily_limit}) reached.",
                )
            tc = self._task_counter(task_id)
            if tc.requests >= task_daily_limit:
                return (
                    False,
                    f"Task '{task_id}' daily request limit ({task_daily_limit}) reached.",
                )
            if model_id and model_daily_limit is not None:
                mc = self._model_counter(provider_id, model_id)
                if mc.requests >= model_daily_limit:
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
    ) -> tuple[bool, str | None]:
        """Atomically check and reserve one request slot against daily quotas."""
        with self._lock:
            pc = self._provider_counter(provider_id)
            tc = self._task_counter(task_id)
            mc = self._model_counter(provider_id, model_id) if model_id else None
            if pc.requests >= provider_daily_limit:
                pc.quota_exhausted += 1
                self._events.append(
                    UsageEvent(
                        timestamp=_utcnow(),
                        request_id=request_id or "quota-check",
                        task_id=task_id,
                        provider_id=provider_id,
                        model_id=model_id,
                        success=False,
                        latency_ms=0.0,
                        quota_exhausted=True,
                        error_category=AIErrorCategory.QUOTA_EXHAUSTED,
                    )
                )
                return (
                    False,
                    f"Provider '{provider_id.value}' daily free-tier request limit ({provider_daily_limit}) reached.",
                )
            if tc.requests >= task_daily_limit:
                tc.quota_exhausted += 1
                self._events.append(
                    UsageEvent(
                        timestamp=_utcnow(),
                        request_id=request_id or "quota-check",
                        task_id=task_id,
                        provider_id=provider_id,
                        model_id=model_id,
                        success=False,
                        latency_ms=0.0,
                        quota_exhausted=True,
                        error_category=AIErrorCategory.QUOTA_EXHAUSTED,
                    )
                )
                return (
                    False,
                    f"Task '{task_id}' daily request limit ({task_daily_limit}) reached.",
                )
            if (
                mc is not None
                and model_daily_limit is not None
                and mc.requests >= model_daily_limit
            ):
                mc.quota_exhausted += 1
                return (
                    False,
                    f"Model '{model_id}' daily free-tier request limit ({model_daily_limit}) reached.",
                )

            pc.requests += 1
            tc.requests += 1
            if mc is not None:
                mc.requests += 1
            return True, None

    def record_event(
        self, event: UsageEvent, *, count_against_quota: bool = True
    ) -> None:
        with self._lock:
            self._events.append(event)
            total_tokens = max(0, event.input_tokens) + max(0, event.output_tokens)
            latency = max(0.0, float(event.latency_ms))
            targets: list[_DailyCounter] = []
            if event.provider_id is not None:
                targets.append(self._provider_counter(event.provider_id))
                if event.model_id:
                    targets.append(
                        self._model_counter(event.provider_id, event.model_id)
                    )
            targets.append(self._task_counter(event.task_id))

            for counter in targets:
                if count_against_quota:
                    counter.requests += 1
                counter.tokens += total_tokens
                counter.total_latency_ms += latency
                if event.success:
                    counter.successes += 1
                else:
                    counter.failures += 1
                if event.rate_limited:
                    counter.rate_limits += 1
                if event.cooldown_triggered:
                    counter.cooldowns += 1
                if event.fallback_used:
                    counter.fallbacks += 1
                if event.quota_exhausted:
                    counter.quota_exhausted += 1

    def get_provider_requests_today(self, provider_id: AIProviderId) -> int:
        with self._lock:
            return self._provider_counter(provider_id).requests

    def get_task_requests_today(self, task_id: str) -> int:
        with self._lock:
            return self._task_counter(task_id).requests

    def get_model_requests_today(self, provider_id: AIProviderId, model_id: str) -> int:
        with self._lock:
            return self._model_counter(provider_id, model_id).requests

    def get_recent_events(self, limit: int = 50) -> list[UsageEvent]:
        with self._lock:
            items = list(self._events)
            return items[-limit:]

    def snapshot_summary(self) -> dict[str, dict[str, int]]:
        with self._lock:
            today = _utcnow().date()
            providers = {}
            for k, v in self._provider_counters.items():
                v.roll_if_needed(today)
                providers[k] = {
                    "requests": v.requests,
                    "tokens": v.tokens,
                    "failures": v.failures,
                    "rate_limits": v.rate_limits,
                    "cooldowns": v.cooldowns,
                    "fallbacks": v.fallbacks,
                }
            tasks = {}
            for k, v in self._task_counters.items():
                v.roll_if_needed(today)
                tasks[k] = {
                    "requests": v.requests,
                    "tokens": v.tokens,
                    "failures": v.failures,
                    "rate_limits": v.rate_limits,
                    "cooldowns": v.cooldowns,
                    "fallbacks": v.fallbacks,
                }
            return {"providers": providers, "tasks": tasks}
