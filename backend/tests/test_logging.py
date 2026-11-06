"""Unit tests for centralized logging in UniteCare."""

import io
import logging
from collections.abc import Generator

import pytest

from app.core.logging import (
    UNITECARE_HANDLER_NAME,
    SensitiveDataFilter,
    SensitiveDataFormatter,
    configure_logging,
    redact_sensitive_data,
)


@pytest.fixture(autouse=True)
def reset_logging_handlers() -> Generator[None]:
    """Clean up logging handlers created during test runs."""
    yield
    root_logger = logging.getLogger()
    root_logger.handlers = [
        h
        for h in root_logger.handlers
        if getattr(h, "name", None) != UNITECARE_HANDLER_NAME
    ]


def test_redact_sensitive_connection_strings() -> None:
    """Connection string passwords must be masked."""
    raw = "Connecting to postgresql://unitecare_user:super_secret_pw@localhost:5433/unitecare_db"
    redacted = redact_sensitive_data(raw)
    assert "super_secret_pw" not in redacted
    assert "unitecare_user:***@localhost:5433" in redacted


def test_redact_bearer_tokens() -> None:
    """Authorization header Bearer tokens must be masked."""
    raw = (
        "Request header Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.xyz"
    )
    redacted = redact_sensitive_data(raw)
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in redacted
    assert "Bearer ***" in redacted


def test_redact_json_credentials() -> None:
    """JSON formatted passwords, API keys, and secrets must be masked."""
    raw = '{"username": "admin", "password": "mypassword123", "api_key": "key_abc987"}'
    redacted = redact_sensitive_data(raw)
    assert "mypassword123" not in redacted
    assert "key_abc987" not in redacted
    assert '"password": "***"' in redacted
    assert '"api_key": "***"' in redacted


def test_redact_key_value_credentials() -> None:
    """Key-value formatted credentials must be masked."""
    raw = "Configuration: password=supersecret, api_key=secretkey123, token=token456"
    redacted = redact_sensitive_data(raw)
    assert "supersecret" not in redacted
    assert "secretkey123" not in redacted
    assert "token456" not in redacted
    assert "password=***" in redacted
    assert "api_key=***" in redacted
    assert "token=***" in redacted


def test_redact_preserves_non_sensitive_text() -> None:
    """Non-sensitive text must remain unchanged."""
    raw = "Application initialized successfully with worker count 4 on port 8000."
    redacted = redact_sensitive_data(raw)
    assert redacted == raw


@pytest.mark.parametrize(
    ("level_str", "expected_level"),
    [
        ("DEBUG", logging.DEBUG),
        ("info", logging.INFO),
        ("Warning", logging.WARNING),
        ("ERROR", logging.ERROR),
        ("critical", logging.CRITICAL),
        ("UNKNOWN_LEVEL", logging.INFO),
    ],
)
def test_configure_logging_levels(level_str: str, expected_level: int) -> None:
    """configure_logging sets correct logging levels."""
    configure_logging(level_str)
    root_logger = logging.getLogger()
    assert root_logger.level == expected_level

    unitecare_handlers = [
        h
        for h in root_logger.handlers
        if getattr(h, "name", None) == UNITECARE_HANDLER_NAME
    ]
    assert len(unitecare_handlers) == 1
    assert unitecare_handlers[0].level == expected_level


def test_configure_logging_idempotency() -> None:
    """Repeated calls to configure_logging must not add duplicate handlers."""
    configure_logging("INFO")
    configure_logging("DEBUG")
    configure_logging("WARNING")

    root_logger = logging.getLogger()
    unitecare_handlers = [
        h
        for h in root_logger.handlers
        if getattr(h, "name", None) == UNITECARE_HANDLER_NAME
    ]
    assert len(unitecare_handlers) == 1
    assert root_logger.level == logging.WARNING
    assert unitecare_handlers[0].level == logging.WARNING


def test_configure_logging_preserves_unrelated_handlers() -> None:
    """Third-party or unrelated application handlers must not be removed."""
    custom_handler = logging.NullHandler()
    custom_handler.name = "third_party_handler"
    root_logger = logging.getLogger()
    root_logger.addHandler(custom_handler)

    try:
        configure_logging("INFO")
        assert custom_handler in root_logger.handlers
    finally:
        root_logger.removeHandler(custom_handler)


def test_sensitive_formatter_redacts_formatted_records() -> None:
    """SensitiveDataFormatter redacts formatted messages."""
    formatter = SensitiveDataFormatter(fmt="%(levelname)s: %(message)s")
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="Database url: postgresql://postgres:mypassword@localhost:5433/db",
        args=(),
        exc_info=None,
    )
    formatted = formatter.format(record)
    assert "mypassword" not in formatted
    assert "postgresql://postgres:***@localhost:5433/db" in formatted


def test_sensitive_filter_redacts_record_msg() -> None:
    """SensitiveDataFilter modifies record.msg directly."""
    log_filter = SensitiveDataFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg="Bearer token_secret_999 logged",
        args=(),
        exc_info=None,
    )
    result = log_filter.filter(record)
    assert result is True
    assert "token_secret_999" not in str(record.msg)
    assert "Bearer ***" in str(record.msg)


def test_logging_end_to_end_redaction(monkeypatch: pytest.MonkeyPatch) -> None:
    """End-to-end logging output to stdout must not contain sensitive info."""
    string_io = io.StringIO()
    monkeypatch.setattr("sys.stdout", string_io)

    configure_logging("INFO")
    logger = logging.getLogger("unitecare.test")
    logger.info("Connecting with password=secret_password_123")

    output = string_io.getvalue()
    assert "secret_password_123" not in output
    assert "password=***" in output
