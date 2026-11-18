"""SQLAlchemy database engine management and connectivity checks.

Provides centralized engine lifecycle management, Psycopg 3 URL normalization,
and health-check verification for the UniteCare PostgreSQL database.
"""

import threading
from typing import Any

import psycopg
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

from app.core.config import get_settings


class DatabaseUnavailableError(Exception):
    """Database connectivity or configuration is unavailable."""


_engine: Engine | None = None
_engine_url_key: str | None = None
_engine_lock = threading.Lock()


def normalize_database_url(raw_url: str | URL | None) -> URL:
    """Validate and normalize a database URL to use the Psycopg 3 driver.

    Args:
        raw_url: Database connection URL string or URL object.

    Returns:
        SQLAlchemy URL object configured with 'postgresql+psycopg' driver.

    Raises:
        DatabaseUnavailableError: If the URL is missing, invalid, or specifies
            an unsupported scheme.
    """
    if raw_url is None:
        raise DatabaseUnavailableError("Database URL is not configured.")

    if isinstance(raw_url, str):
        cleaned_url = raw_url.strip()
        if not cleaned_url:
            raise DatabaseUnavailableError("Database URL is not configured.")
        try:
            url_obj = make_url(cleaned_url)
        except ArgumentError as exc:
            raise DatabaseUnavailableError("Invalid database URL format.") from exc
    elif isinstance(raw_url, URL):
        url_obj = raw_url
    else:
        raise DatabaseUnavailableError("Invalid database URL format.")

    driver = url_obj.drivername
    if driver in ("postgresql", "postgres"):
        return url_obj.set(drivername="postgresql+psycopg")
    elif driver == "postgresql+psycopg":
        return url_obj
    else:
        raise DatabaseUnavailableError(
            f"Unsupported database scheme: '{driver}'. Only PostgreSQL with Psycopg 3 is supported."
        )


def get_engine(
    url: str | URL | None = None,
    **engine_kwargs: Any,
) -> Engine:
    """Obtain or initialize the cached SQLAlchemy Engine.

    When no URL is provided, reads the database URL from centralized settings.
    Normalizes the database URL to use the Psycopg 3 driver.
    Reuses the cached engine if the configuration has not changed.

    Args:
        url: Optional database URL override (e.g. for testing).
        **engine_kwargs: Optional additional keyword arguments for create_engine.

    Returns:
        SQLAlchemy Engine instance.

    Raises:
        DatabaseUnavailableError: If the database URL is missing, invalid,
            or specifies an unsupported scheme.
    """
    global _engine, _engine_url_key

    if url is None:
        settings = get_settings()
        target_url = settings.database_url
    else:
        target_url = url

    normalized_url = normalize_database_url(target_url)
    url_key = normalized_url.render_as_string(hide_password=False)

    if _engine is not None and _engine_url_key == url_key and not engine_kwargs:
        return _engine

    with _engine_lock:
        if _engine is not None and _engine_url_key == url_key and not engine_kwargs:
            return _engine

        if _engine is not None:
            _engine.dispose()
            _engine = None
            _engine_url_key = None

        engine_options: dict[str, Any] = {
            "pool_pre_ping": True,
        }
        # Serverless scale-to-zero settings for PostgreSQL (e.g. Neon Free):
        # 1. pool_recycle=300 (5 min) recycles idle connections, allowing Neon compute to scale down.
        # 2. pool_size=3 and max_overflow=2 minimizes memory footprint on Render Free (512 MB) and prevents connection exhaustion.
        # 3. pool_timeout=30 gives Neon up to 30s to complete cold-start compute wakeups.
        if normalized_url.drivername.startswith("postgresql"):
            engine_options.update(
                {
                    "pool_recycle": 300,
                    "pool_size": 3,
                    "max_overflow": 2,
                    "pool_timeout": 30,
                }
            )
        engine_options.update(engine_kwargs)

        engine = create_engine(
            normalized_url,
            **engine_options,
        )
        _engine = engine
        _engine_url_key = url_key
        return engine


def dispose_engine() -> None:
    """Dispose and clear the cached engine instance."""
    global _engine, _engine_url_key
    with _engine_lock:
        if _engine is not None:
            _engine.dispose()
            _engine = None
            _engine_url_key = None


def check_database_connection() -> None:
    """Verify PostgreSQL connectivity by executing a SELECT 1 query.

    Raises:
        DatabaseUnavailableError: If the database is unreachable, unconfigured,
            or the connectivity query fails.
    """
    engine = get_engine()

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, psycopg.Error) as exc:
        raise DatabaseUnavailableError("Database connection failed.") from exc
