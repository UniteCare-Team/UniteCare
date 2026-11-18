"""Durable background scheduler for periodic lifecycle evaluations and maintenance.

Executes autonomous background tasks independent of HTTP requests or user sessions:
1. Automatic operational resumption of expired standbys.
2. Inactivity evaluation, reminder claiming, and day-180 inactivity state transitions.
3. Transactional session lifecycle management and operational logging.
4. Robust error handling so failures are captured without crashing the process.
"""

import logging
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.session import get_session_factory
from app.lifecycle.domain.closure import ClosureReadinessEvaluator
from app.lifecycle.domain.inactivity import InactivityEvaluation
from app.lifecycle.service import LifecycleService
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

logger = logging.getLogger("unitecare.lifecycle.scheduler")
_scheduler_execution_lock = threading.Lock()

# Deterministic 64-bit integer advisory lock key for UniteCare lifecycle processing
LIFECYCLE_SCHEDULER_LOCK_ID = 849204820


class AdvisoryLockAcquisitionError(Exception):
    """Raised when an unexpected database error prevents evaluating the PostgreSQL advisory lock."""


def _try_acquire_advisory_lock(session: Session) -> bool:
    """Attempt to acquire a PostgreSQL session-level advisory lock.

    Returns:
        True if the lock was successfully acquired, or if the database dialect
        does not support PostgreSQL advisory locks (e.g. SQLite in unit tests).
        False if another session currently holds the lock.

    Raises:
        AdvisoryLockAcquisitionError: If a database error occurs while attempting
        to query the advisory lock (fails closed).
    """
    try:
        bind = session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            res = session.execute(
                text("SELECT pg_try_advisory_lock(:lock_id)"),
                {"lock_id": LIFECYCLE_SCHEDULER_LOCK_ID},
            ).scalar()
            return bool(res)
        return True  # Non-PostgreSQL dialect bypass (e.g. SQLite in unit tests)
    except SQLAlchemyError as exc:
        logger.error("Could not evaluate PostgreSQL advisory lock: %s", exc)
        raise AdvisoryLockAcquisitionError(
            f"Advisory lock query failed: {exc}"
        ) from exc


def _release_advisory_lock(session: Session) -> bool:
    """Release the PostgreSQL advisory lock.

    Returns:
        True if the lock was successfully released or dialect is non-PostgreSQL.
        False if release failed or lock was not held.
    """
    try:
        bind = session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            res = session.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"),
                {"lock_id": LIFECYCLE_SCHEDULER_LOCK_ID},
            ).scalar()
            return bool(res)
        return True
    except SQLAlchemyError as exc:
        logger.warning("Could not release PostgreSQL advisory lock: %s", exc)
        return False


@dataclass
class SchedulerExecutionResult:
    """Summary of operations performed during a scheduler cycle."""

    started_at: datetime
    finished_at: datetime | None = None
    resumed_standbys: int = 0
    inactivity_evaluations: list[InactivityEvaluation] = field(default_factory=list)
    transitions_to_inactive: int = 0
    reminders_claimed: int = 0
    outbox_published: int = 0
    errors: list[dict[str, Any]] = field(default_factory=list)

    @property
    def is_success(self) -> bool:
        return len(self.errors) == 0


class LifecycleScheduler:
    """Production background worker for lifecycle maintenance."""

    def __init__(
        self,
        session_factory: Any | None = None,
        closure_evaluator: ClosureReadinessEvaluator | None = None,
    ) -> None:
        self._session_factory = session_factory or get_session_factory()
        self._closure_evaluator = closure_evaluator or ClosureReadinessEvaluator()

    def run_once(self, as_of: datetime | None = None) -> SchedulerExecutionResult:
        """Execute one complete lifecycle maintenance cycle across all entities."""
        cycle_time = as_of or datetime.now(UTC)
        result = SchedulerExecutionResult(started_at=cycle_time)
        logger.info(
            "Starting lifecycle maintenance cycle at %s", cycle_time.isoformat()
        )

        with _scheduler_execution_lock:
            session: Session = self._session_factory()
            lock_acquired = False
            try:
                try:
                    has_lock = _try_acquire_advisory_lock(session)
                    if not has_lock:
                        logger.warning(
                            "Another scheduler run is currently in progress (advisory lock held). Skipping duplicate run."
                        )
                        result.finished_at = datetime.now(UTC)
                        return result
                    lock_acquired = True
                except AdvisoryLockAcquisitionError as lock_err:
                    logger.error(
                        "Advisory lock check failed with database error; failing closed: %s",
                        lock_err,
                    )
                    result.errors.append(
                        {"stage": "advisory_lock_acquisition", "error": str(lock_err)}
                    )
                    result.finished_at = datetime.now(UTC)
                    return result

                try:
                    repo = SqlAlchemyLifecycleRepository(session)
                    service = LifecycleService(
                        repository=repo,
                        closure_evaluator=self._closure_evaluator,
                    )

                    # Step 1: Process expired standbys
                    try:
                        resumed = service.process_expired_standbys(as_of=cycle_time)
                        result.resumed_standbys = resumed
                        session.commit()
                        logger.info(
                            "Automatically resumed %d expired standbys", resumed
                        )
                    except Exception as exc:
                        session.rollback()
                        logger.exception("Error processing expired standbys")
                        result.errors.append(
                            {"stage": "expired_standbys", "error": str(exc)}
                        )

                    # Step 2: Process 180-day inactivity cycle and reminders
                    try:
                        evaluations = service.process_inactivity_cycle(as_of=cycle_time)
                        result.inactivity_evaluations = evaluations
                        for ev in evaluations:
                            if ev.due_milestone is not None:
                                result.reminders_claimed += 1
                            if ev.eligible_for_inactive_transition:
                                result.transitions_to_inactive += 1
                        session.commit()
                        logger.info(
                            "Processed inactivity cycle for %d entities (%d reminders, %d inactive)",
                            len(evaluations),
                            result.reminders_claimed,
                            result.transitions_to_inactive,
                        )
                    except Exception as cycle_exc:
                        session.rollback()
                        logger.exception("Error processing inactivity cycle")
                        result.errors.append(
                            {"stage": "inactivity_cycle", "error": str(cycle_exc)}
                        )

                    # Step 3: Process pending outbox messages
                    try:
                        from app.lifecycle.notifications import (
                            UnifiedLifecycleNotificationDispatcher,
                        )
                        from app.lifecycle.outbox import LifecycleOutboxService

                        outbox_svc = LifecycleOutboxService(session)
                        dispatcher = UnifiedLifecycleNotificationDispatcher()
                        published = outbox_svc.process_outbox(dispatcher=dispatcher)
                        result.outbox_published = published
                        session.commit()
                        if published > 0:
                            logger.info(
                                "Processed and published %d outbox messages", published
                            )
                    except Exception as outbox_exc:
                        session.rollback()
                        logger.exception("Error processing lifecycle outbox")
                        result.errors.append(
                            {"stage": "outbox_processing", "error": str(outbox_exc)}
                        )
                finally:
                    if lock_acquired:
                        _release_advisory_lock(session)

            finally:
                session.close()

        result.finished_at = datetime.now(UTC)
        logger.info(
            "Lifecycle maintenance cycle completed. Resumed: %d, Inactive: %d, Reminders: %d, Errors: %d",
            result.resumed_standbys,
            result.transitions_to_inactive,
            result.reminders_claimed,
            len(result.errors),
        )
        return result


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO)
    scheduler = LifecycleScheduler()
    res = scheduler.run_once()
    duration = (
        (res.finished_at - res.started_at).total_seconds() if res.finished_at else 0.0
    )
    print(f"Cycle finished in {duration:.2f}s, errors={len(res.errors)}")
    if not res.is_success:
        sys.exit(1)
