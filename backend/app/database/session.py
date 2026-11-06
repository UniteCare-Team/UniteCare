"""Database session management for the UniteCare application.

Provides a FastAPI dependency for obtaining synchronous SQLAlchemy database
sessions with per-request lifecycle management and predictable session teardown.
"""

from collections.abc import Generator

from sqlalchemy.orm import Session, sessionmaker

from app.database.engine import get_engine

_session_factory: sessionmaker[Session] | None = None
_session_factory_engine = None


def get_session_factory() -> sessionmaker[Session]:
    """Obtain or initialize the reusable sessionmaker bound to the current engine.

    Returns:
        SQLAlchemy sessionmaker configured for synchronous sessions.
    """
    global _session_factory, _session_factory_engine

    engine = get_engine()
    if _session_factory is None or _session_factory_engine is not engine:
        _session_factory = sessionmaker(
            bind=engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
        _session_factory_engine = engine

    return _session_factory


def reset_session_factory() -> None:
    """Reset the cached session factory instance (used for test isolation)."""
    global _session_factory, _session_factory_engine
    _session_factory = None
    _session_factory_engine = None


def get_db() -> Generator[Session]:
    """FastAPI dependency yielding a synchronous SQLAlchemy session per request.

    Lifecycle:
        1. Obtain a Session from the reusable sessionmaker.
        2. Yield the session to the requesting route or dependency.
        3. Always close the session in a finally block upon completion or failure.

    Transaction boundaries:
        This dependency never automatically commits or rolls back transactions.
        Transaction ownership belongs strictly to the application and service layer.
    """
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()
