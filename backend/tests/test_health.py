"""Contract tests for UniteCare health endpoints (/api/v1/health).

Verifies liveness and readiness probe contracts, database independence of liveness,
readiness probe handling of database connectivity states, and unexpected exception
safety in API endpoints.
"""

import io
import logging
from unittest.mock import MagicMock

import pytest
from fastapi import status
from fastapi.testclient import TestClient

import app.api.v1.health as health_module
from app.core.logging import SensitiveDataFormatter
from app.main import create_app


def test_liveness_endpoint_contract(test_client: TestClient) -> None:
    """GET /api/v1/health/live returns HTTP 200 and exact alive payload."""
    response = test_client.get("/api/v1/health/live")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "alive"}


def test_liveness_probe_database_independence(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Liveness probe must succeed regardless of database availability."""

    # Simulate database connection check failure
    def failing_db_check() -> None:
        raise health_module.DatabaseUnavailableError("Database unreachable")

    monkeypatch.setattr(
        health_module,
        "check_database_connection",
        failing_db_check,
    )

    response = test_client.get("/api/v1/health/live")
    assert response.status_code == status.HTTP_200_OK
    assert response.json() == {"status": "alive"}


def test_readiness_endpoint_success_when_database_connected(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/v1/health/ready returns HTTP 200 when database check succeeds."""
    mock_db_check = MagicMock(return_value=None)
    monkeypatch.setattr(
        health_module,
        "check_database_connection",
        mock_db_check,
    )

    response = test_client.get("/api/v1/health/ready")
    assert response.status_code == status.HTTP_200_OK
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"status": "ready", "database": "connected"}
    mock_db_check.assert_called_once()


def test_readiness_endpoint_failure_when_database_unavailable(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/v1/health/ready returns HTTP 503 when DatabaseUnavailableError is raised."""

    def failing_db_check() -> None:
        raise health_module.DatabaseUnavailableError("Connection pool exhausted")

    monkeypatch.setattr(
        health_module,
        "check_database_connection",
        failing_db_check,
    )

    response = test_client.get("/api/v1/health/ready")
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "status": "not_ready",
        "database": "disconnected",
    }


def test_readiness_endpoint_failure_when_wp3_unimplemented(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GET /api/v1/health/ready returns HTTP 503 when check_database_connection is None."""
    monkeypatch.setattr(health_module, "check_database_connection", None)

    response = test_client.get("/api/v1/health/ready")
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.json() == {
        "status": "not_ready",
        "database": "disconnected",
    }


def test_exact_health_response_contracts(
    test_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify exact JSON body schema and keys for both live and ready states."""
    # 1. Exact Liveness schema
    live_response = test_client.get("/api/v1/health/live")
    assert live_response.status_code == status.HTTP_200_OK
    live_data = live_response.json()
    assert set(live_data.keys()) == {"status"}
    assert live_data["status"] == "alive"

    # 2. Exact Readiness connected schema
    monkeypatch.setattr(
        health_module,
        "check_database_connection",
        lambda: None,
    )
    ready_ok_response = test_client.get("/api/v1/health/ready")
    assert ready_ok_response.status_code == status.HTTP_200_OK
    ready_ok_data = ready_ok_response.json()
    assert set(ready_ok_data.keys()) == {"status", "database"}
    assert ready_ok_data == {"status": "ready", "database": "connected"}

    # 3. Exact Readiness disconnected schema
    monkeypatch.setattr(
        health_module,
        "check_database_connection",
        None,
    )
    ready_fail_response = test_client.get("/api/v1/health/ready")
    assert ready_fail_response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    ready_fail_data = ready_fail_response.json()
    assert set(ready_fail_data.keys()) == {"status", "database"}
    assert ready_fail_data == {
        "status": "not_ready",
        "database": "disconnected",
    }


def test_health_unexpected_exception_safety(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Unexpected exception in health check must return safe 500 without leaking credentials."""
    string_io = io.StringIO()
    test_handler = logging.StreamHandler(string_io)
    test_handler.setFormatter(SensitiveDataFormatter())
    logging.getLogger().addHandler(test_handler)

    try:

        def crashing_check() -> None:
            raise RuntimeError(
                "Unexpected internal failure: postgresql://unitecare_user:db_secret_pass@localhost:5433/unitecare_db"
            )

        monkeypatch.setattr(
            health_module,
            "check_database_connection",
            crashing_check,
        )

        app = create_app()
        client = TestClient(app, raise_server_exceptions=False)
        with caplog.at_level(logging.ERROR):
            response = client.get("/api/v1/health/ready")

        assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        assert response.json() == {"detail": "Internal server error"}

        # Verify no leaks to client
        assert "db_secret_pass" not in response.text
        assert "postgresql://" not in response.text
        assert "Traceback" not in response.text

        # Verify server logging handled the exception and masked credentials
        logged = string_io.getvalue()
        assert "Unhandled exception processing GET /api/v1/health/ready" in logged
        assert "db_secret_pass" not in logged
        assert "unitecare_user:***@localhost:5433" in logged

        # Also confirm via caplog that the exception record was captured
        assert any(
            "Unhandled exception processing GET /api/v1/health/ready" in record.message
            for record in caplog.records
        )
    finally:
        logging.getLogger().removeHandler(test_handler)
