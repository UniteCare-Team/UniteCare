"""UniteCare FastAPI application entry point.

Initializes the FastAPI application instance using an application factory pattern,
integrating centralized configuration, logging, exception handlers, and routing.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings

logger = logging.getLogger("unitecare.app")

try:
    from app.core.logging import configure_logging
except ModuleNotFoundError as err:
    if err.name not in ("app.core.logging", "app.core"):
        raise
    configure_logging = None  # WP4 integration pending

try:
    from app.core.exceptions import register_exception_handlers
except ModuleNotFoundError as err:
    if err.name not in ("app.core.exceptions", "app.core"):
        raise
    register_exception_handlers = None  # WP4 integration pending


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance.

    Uses centralized settings to configure documentation URLs and API routing.
    Integrates with WP4 logging and exception handling when available.
    In non-development environments, missing WP4 integrations prevent startup.
    """
    if settings is None:
        settings = get_settings()

    # In non-development environments, missing WP4 integrations must prevent startup
    if not settings.is_development:
        if configure_logging is None:
            raise RuntimeError(
                "WP4 logging integration (app.core.logging) is required in non-development environments."
            )
        if register_exception_handlers is None:
            raise RuntimeError(
                "WP4 exception-handling integration (app.core.exceptions) is required in non-development environments."
            )

    # Configure centralized logging via WP4 interface
    if configure_logging is not None:
        configure_logging(settings.log_level)

    @asynccontextmanager
    async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
        reconcile_task: asyncio.Task[None] | None = None
        if not settings.is_test and settings.database_url:

            async def _reconcile_loop() -> None:
                from app.database.session import get_session_factory
                from app.needs_officer.matching_worker import (
                    reconcile_stale_matching_jobs,
                )

                interval = max(15, settings.similarity_background_reconcile_seconds)
                while True:
                    await asyncio.sleep(interval)

                    def _run_once() -> None:
                        db = get_session_factory()()
                        try:
                            reconcile_stale_matching_jobs(
                                db, settings=settings, use_advisory_lock=True
                            )
                            db.commit()
                        except Exception:
                            db.rollback()
                            logger.exception(
                                "Periodic in-process similarity reconciliation failed"
                            )
                        finally:
                            db.close()

                    await asyncio.to_thread(_run_once)

            reconcile_task = asyncio.create_task(_reconcile_loop())
        try:
            yield
        finally:
            if reconcile_task is not None:
                reconcile_task.cancel()
                try:
                    await reconcile_task
                except asyncio.CancelledError:
                    pass

    # Initialize FastAPI application with environment-dependent documentation
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        docs_url=settings.docs_url,
        redoc_url=settings.redoc_url,
        openapi_url=settings.openapi_url,
        lifespan=_lifespan,
    )

    # Ensure injected dependencies use this app instance's settings.
    app.dependency_overrides[get_settings] = lambda: settings

    # Configure CORS middleware with strict allowed origins and credentialed request support
    raw_origins = list(settings.cors_allowed_origins)
    if not raw_origins and settings.csrf_trusted_origins:
        raw_origins = list(settings.csrf_trusted_origins)
    if not raw_origins and (settings.is_development or settings.is_test):
        raw_origins = [
            "http://localhost:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:3001",
        ]
    allowed_origins = list(
        dict.fromkeys(
            origin.strip().rstrip("/")
            for origin in raw_origins
            if isinstance(origin, str) and origin.strip()
        )
    )

    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["*"],
            expose_headers=["Content-Disposition", "X-CSRF-Token"],
        )

    # Register centralized exception handlers via WP4 interface
    if register_exception_handlers is not None:
        register_exception_handlers(app)

    # Register centralized API v1 router
    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    return app


# Application entrypoint for ASGI servers (e.g. Uvicorn)
app = create_app()
