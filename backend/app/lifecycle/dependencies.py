"""FastAPI dependency injection providers for the lifecycle service."""

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.auth.contracts import SecurityAuditLogger
from app.auth.dependencies import get_audit_logger
from app.database.session import get_db
from app.lifecycle.contracts import LifecycleRepository
from app.lifecycle.domain.closure import ClosureReadinessEvaluator
from app.lifecycle.service import LifecycleService
from app.lifecycle.sql_repository import SqlAlchemyLifecycleRepository

_default_closure_evaluator = ClosureReadinessEvaluator()


def get_lifecycle_repository(
    session: Annotated[Session, Depends(get_db)],
) -> Generator[LifecycleRepository]:
    """Provide request-scoped SqlAlchemyLifecycleRepository instance."""
    repo = SqlAlchemyLifecycleRepository(session)
    try:
        yield repo
        session.commit()
    except Exception:
        session.rollback()
        raise


def get_closure_evaluator() -> ClosureReadinessEvaluator:
    """Provide ClosureReadinessEvaluator instance."""
    return _default_closure_evaluator


def get_lifecycle_service(
    repository: Annotated[LifecycleRepository, Depends(get_lifecycle_repository)],
    closure_evaluator: Annotated[
        ClosureReadinessEvaluator, Depends(get_closure_evaluator)
    ],
    audit_logger: Annotated[SecurityAuditLogger | None, Depends(get_audit_logger)],
) -> LifecycleService:
    """Provide configured LifecycleService."""
    return LifecycleService(
        repository=repository,
        closure_evaluator=closure_evaluator,
        audit_logger=audit_logger,
    )
