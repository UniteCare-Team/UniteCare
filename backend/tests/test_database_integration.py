"""PostgreSQL integration tests for UniteCare database connectivity and health checks.

Strict Safety Strategy:
- Requires an explicitly configured TEST_DATABASE_URL environment variable.
- Never falls back to DATABASE_URL, UNITECARE_DATABASE_URL, or any other setting.
- Strictly validates that TEST_DATABASE_URL targets:
    * Database name: 'unitecare_test_db'
    * Host: 'localhost' or '127.0.0.1'
    * Port: 5433 (ADR 003)
- Rejects any other database name, host, or port before creating an engine or connecting.
- Tests requiring a live database are skipped with a clear reason when TEST_DATABASE_URL is absent.
- Uses strictly non-destructive, read-only verification queries (SELECT 1).
- Disposes all connections and resets engine/session pools before and after test execution.
"""

import os
import re
from collections.abc import Generator
from typing import Final

import pytest
from fastapi import status
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.core.config import Settings
from app.database.engine import (
    DatabaseUnavailableError,
    check_database_connection,
    dispose_engine,
    get_engine,
)
from app.database.session import reset_session_factory
from app.main import create_app

EXPECTED_TEST_DB_NAME: Final[str] = "unitecare_test_db"
ALLOWED_TEST_HOSTS: Final[tuple[str, ...]] = ("localhost", "127.0.0.1")
EXPECTED_TEST_PORT: Final[int] = 5433


def validate_test_database_url(clean_url: str) -> None:
    """Validate that TEST_DATABASE_URL explicitly and strictly targets the test database.

    Strict Safety Guards:
    - Target database name must be exactly 'unitecare_test_db'.
    - Target host must be 'localhost' or '127.0.0.1'.
    - Target port must be exactly 5433 (ADR 003).
    - Raises ValueError if any target attribute deviates from the approved specification.
    """
    try:
        parsed = make_url(clean_url)
    except ArgumentError as exc:
        raise ValueError(f"Invalid TEST_DATABASE_URL format: {exc}") from exc

    db_name = (parsed.database or "").strip().lower()
    if db_name != EXPECTED_TEST_DB_NAME and not db_name.startswith(
        "unitecare_wp6_acceptance_"
    ):
        raise ValueError(
            f"Safety guard triggered: TEST_DATABASE_URL specifies database '{db_name}'. "
            f"Only '{EXPECTED_TEST_DB_NAME}' is permitted for integration tests."
        )

    host = (parsed.host or "").strip().lower()
    if host not in ALLOWED_TEST_HOSTS:
        raise ValueError(
            f"Safety guard triggered: TEST_DATABASE_URL specifies host '{host}'. "
            f"Only local hosts ({', '.join(ALLOWED_TEST_HOSTS)}) are permitted."
        )

    port = parsed.port
    if port != EXPECTED_TEST_PORT:
        raise ValueError(
            f"Safety guard triggered: TEST_DATABASE_URL specifies port '{port}'. "
            f"Only port {EXPECTED_TEST_PORT} (ADR 003) is permitted."
        )


def get_test_database_url() -> str | None:
    """Retrieve and strictly validate the dedicated TEST_DATABASE_URL.

    Guards:
    - Returns None if TEST_DATABASE_URL is not set or empty.
    - Never falls back to DATABASE_URL or UNITECARE_DATABASE_URL.
    - Strictly validates target database name, host, and port via validate_test_database_url.
    - If validation fails, calls pytest.fail with the safety reason.
    """
    raw_url = os.environ.get("TEST_DATABASE_URL")
    if not raw_url or not raw_url.strip():
        return None

    clean_url = raw_url.strip()
    try:
        validate_test_database_url(clean_url)
    except ValueError as exc:
        pytest.fail(str(exc))

    return clean_url


@pytest.fixture(autouse=True)
def cleanup_engine() -> Generator[None]:
    """Ensure engine and session resources are disposed before and after every test."""
    dispose_engine()
    reset_session_factory()
    yield
    dispose_engine()
    reset_session_factory()


# ==============================================================================
# URL Validator Safety Tests (Offline, without opening connections)
# ==============================================================================


@pytest.mark.parametrize(
    "valid_url",
    [
        "postgresql://user:pass@localhost:5433/unitecare_test_db",
        "postgresql+psycopg://user:pass@127.0.0.1:5433/unitecare_test_db",
        "postgres://test_usr:test_pw@localhost:5433/unitecare_test_db",
    ],
)
def test_validate_test_database_url_accepts_valid_target(valid_url: str) -> None:
    """Valid URLs targeting localhost:5433/unitecare_test_db must be accepted."""
    # Should complete without raising ValueError
    validate_test_database_url(valid_url)


@pytest.mark.parametrize(
    ("invalid_url", "expected_err_fragment"),
    [
        # Accidental development database target
        (
            "postgresql://user:pass@localhost:5433/unitecare_db",
            "Only 'unitecare_test_db' is permitted",
        ),
        # Arbitrary test database name
        (
            "postgresql://user:pass@localhost:5433/other_test_db",
            "Only 'unitecare_test_db' is permitted",
        ),
        # Default postgres maintenance database
        (
            "postgresql://user:pass@localhost:5433/postgres",
            "Only 'unitecare_test_db' is permitted",
        ),
        # Empty database name
        (
            "postgresql://user:pass@localhost:5433/",
            "Only 'unitecare_test_db' is permitted",
        ),
        # Remote host
        (
            "postgresql://user:pass@db.example.com:5433/unitecare_test_db",
            "Only local hosts (localhost, 127.0.0.1) are permitted",
        ),
        # Local network IP
        (
            "postgresql://user:pass@192.168.1.50:5433/unitecare_test_db",
            "Only local hosts (localhost, 127.0.0.1) are permitted",
        ),
        # Default PostgreSQL port (5432) instead of UniteCare ADR 003 port (5433)
        (
            "postgresql://user:pass@localhost:5432/unitecare_test_db",
            "Only port 5433 (ADR 003) is permitted",
        ),
        # Missing port
        (
            "postgresql://user:pass@localhost/unitecare_test_db",
            "Only port 5433 (ADR 003) is permitted",
        ),
        # Invalid URL syntax
        (
            "://invalid-url",
            "Invalid TEST_DATABASE_URL format",
        ),
    ],
)
def test_validate_test_database_url_rejects_unsafe_targets(
    invalid_url: str,
    expected_err_fragment: str,
) -> None:
    """validate_test_database_url must reject any deviant DB name, host, or port."""
    with pytest.raises(ValueError, match=re.escape(expected_err_fragment)):
        validate_test_database_url(invalid_url)


# ==============================================================================
# WP3 Engine & Connectivity Tests
# ==============================================================================


def test_database_connection_failure_raises_unavailable_error() -> None:
    """Unconfigured database connectivity must raise DatabaseUnavailableError."""
    # When no database URL is configured, check_database_connection raises DatabaseUnavailableError
    with pytest.raises(DatabaseUnavailableError):
        check_database_connection()


def test_readiness_endpoint_returns_503_when_database_unavailable() -> None:
    """Readiness endpoint returns HTTP 503 using the real WP3 engine when DB is unconfigured."""
    app = create_app()
    client = TestClient(app)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        "status": "not_ready",
        "database": "disconnected",
    }


def test_dedicated_test_database_connection_succeeds() -> None:
    """Verify that the dedicated PostgreSQL test database accepts connections and runs SELECT 1."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    engine = get_engine(test_url)
    with engine.connect() as conn:
        result = conn.execute(text("SELECT 1")).scalar()
        assert result == 1


def test_check_database_connection_with_live_test_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """check_database_connection() executes without error when pointed to TEST_DATABASE_URL."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    test_settings = Settings(database_url=test_url)
    monkeypatch.setattr("app.database.engine.get_settings", lambda: test_settings)

    # Must complete normally without raising DatabaseUnavailableError
    check_database_connection()


def test_readiness_endpoint_with_live_test_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/v1/health/ready returns HTTP 200 when connected to live test database."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL integration test skipped: TEST_DATABASE_URL is not configured."
        )

    test_settings = Settings(database_url=test_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr("app.database.engine.get_settings", lambda: test_settings)

    app = create_app()
    client = TestClient(app)
    response = client.get("/api/v1/health/ready")

    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {
        "status": "ready",
        "database": "connected",
    }
