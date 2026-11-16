"""Tests for Phase 5 database test safety safeguards.

Guarantees:
- Strict validation of TEST_DATABASE_URL (host=localhost, port=5433, db=unitecare_test_db).
- Prohibition of silent fallbacks from TEST_DATABASE_URL to DATABASE_URL.
- Rejection of unauthorized hosts, database names, and ports.
- Protection against destructive table drops and unisolated downgrades on shared databases.
"""

import pytest

from tests.test_database_integration import (
    EXPECTED_TEST_DB_NAME,
    EXPECTED_TEST_PORT,
    get_test_database_url,
    validate_test_database_url,
)


class TestLifecycleDatabaseSafety:
    """Verifies that all database connection safeguards are enforced."""

    def test_valid_test_database_url_accepted(self) -> None:
        """Approved local test database target passes validation."""
        valid_url = f"postgresql+psycopg://postgres:secret@localhost:{EXPECTED_TEST_PORT}/{EXPECTED_TEST_DB_NAME}"
        # Should not raise
        validate_test_database_url(valid_url)

        valid_ip_url = f"postgresql+psycopg://postgres:secret@127.0.0.1:{EXPECTED_TEST_PORT}/{EXPECTED_TEST_DB_NAME}"
        validate_test_database_url(valid_ip_url)

    def test_unsafe_database_name_rejected(self) -> None:
        """Targeting anything other than unitecare_test_db triggers safety guard."""
        unsafe_names = ["unitecare_dev", "unitecare_prod", "postgres", "production"]
        for db in unsafe_names:
            url = f"postgresql+psycopg://postgres:secret@localhost:5433/{db}"
            with pytest.raises(
                ValueError,
                match="Safety guard triggered: TEST_DATABASE_URL specifies database",
            ):
                validate_test_database_url(url)

    def test_unsafe_host_rejected(self) -> None:
        """Targeting non-local hosts triggers safety guard."""
        unsafe_hosts = [
            "db.prod.internal",
            "192.168.1.50",
            "external-db.com",
            "staging-db",
        ]
        for host in unsafe_hosts:
            url = f"postgresql+psycopg://postgres:secret@{host}:5433/unitecare_test_db"
            with pytest.raises(
                ValueError,
                match="Safety guard triggered: TEST_DATABASE_URL specifies host",
            ):
                validate_test_database_url(url)

    def test_unsafe_port_rejected(self) -> None:
        """Targeting default port 5432 or non-approved ports triggers safety guard."""
        unsafe_ports = [5432, 5434, 3306, 8000]
        for port in unsafe_ports:
            url = f"postgresql+psycopg://postgres:secret@localhost:{port}/unitecare_test_db"
            with pytest.raises(
                ValueError,
                match="Safety guard triggered: TEST_DATABASE_URL specifies port",
            ):
                validate_test_database_url(url)

    def test_no_silent_fallback_to_database_url(self, monkeypatch) -> None:
        """When TEST_DATABASE_URL is unset, get_test_database_url must return None without fallback."""
        monkeypatch.delenv("TEST_DATABASE_URL", raising=False)
        monkeypatch.setenv(
            "DATABASE_URL",
            "postgresql+psycopg://postgres:secret@localhost:5433/unitecare_dev",
        )

        # Must return None, never fall back to DATABASE_URL
        assert get_test_database_url() is None
