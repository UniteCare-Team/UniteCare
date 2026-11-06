"""Health check endpoints for the UniteCare API.

Provides liveness and readiness probe endpoints for monitoring
and orchestrators.
"""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

try:
    from app.database.engine import (
        DatabaseUnavailableError,
        check_database_connection,
    )
except ModuleNotFoundError as err:
    if err.name not in ("app.database.engine", "app.database"):
        raise

    # WP3 database engine integration is pending
    class DatabaseUnavailableError(Exception):  # type: ignore[no-redef]
        """Placeholder exception until WP3 implements app.database.engine."""

    check_database_connection = None  # type: ignore[assignment]


router = APIRouter()


class LivenessResponse(BaseModel):
    """Response model for liveness check."""

    status: str = "alive"


class ReadinessResponse(BaseModel):
    """Response model for readiness check."""

    status: str
    database: str


@router.get(
    "/live",
    response_model=LivenessResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness probe",
    description="Indicates whether the application process is running. Does not depend on external services.",
)
def liveness_check() -> dict[str, str]:
    """Liveness probe.

    Returns HTTP 200 OK if the application process is running.
    Does not connect to PostgreSQL or any external services.
    """
    return {"status": "alive"}


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {
            "model": ReadinessResponse,
            "description": "Application and database are ready to serve traffic",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "Database or required dependency is unavailable",
        },
    },
    summary="Readiness probe",
    description="Indicates whether the application and its database are ready to accept traffic.",
)
def readiness_check() -> JSONResponse:
    """Readiness probe.

    Verifies the PostgreSQL database connection via the WP3 interface.
    Returns HTTP 200 OK when the database connection succeeds.
    Returns HTTP 503 Service Unavailable when the database connection fails.
    """
    if check_database_connection is None:
        # WP3 database module is not yet implemented in the codebase
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "database": "disconnected"},
        )

    try:
        check_database_connection()
    except DatabaseUnavailableError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "not_ready", "database": "disconnected"},
        )

    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={"status": "ready", "database": "connected"},
    )
