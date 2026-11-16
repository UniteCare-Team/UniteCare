"""Centralized logging configuration for UniteCare.

Provides structured, readable logging using the standard Python logging library,
with idempotency guarantees and automatic redaction of sensitive credentials,
tokens, passwords, and database connection strings.
"""

import logging
import re
import sys
from typing import Final

# Regular expression patterns for sensitive data redaction
_SENSITIVE_PATTERNS: Final[list[tuple[re.Pattern[str], str]]] = [
    # Database and network connection URLs with embedded credentials:
    # e.g., postgresql://user:password@localhost:5433/db -> postgresql://user:***@localhost:5433/db
    (
        re.compile(
            r"(?i)\b([a-zA-Z][a-zA-Z0-9+.-]*://)([^:\s/@]*):([^@\s/]+)@",
        ),
        r"\1\2:***@",
    ),
    # Authorization header Bearer tokens:
    # e.g., Bearer eyJhbGciOi... -> Bearer ***
    (
        re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9_\-\.=~+/]+"),
        r"\1***",
    ),
    # Quoted key-value pairs in JSON or config (passwords, secrets, tokens, API keys):
    # e.g., {"password": "secret", "token": "xyz"} -> {"password": "***", "token": "***"}
    (
        re.compile(
            r'(?i)(["\']?(?:password|passwd|pwd|secret|token|api[_-]?key|'
            r'access[_-]?token|auth[_-]?token|private[_-]?key)["\']?\s*[:=]\s*)'
            r'(["\'])(?:(?!\2).)*\2',
        ),
        r"\1\2***\2",
    ),
    # Unquoted key-value pairs (passwords, secrets, tokens, API keys):
    # e.g., password=supersecret, api_key=key456 -> password=***, api_key=***
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|"
            r"access[_-]?token|auth[_-]?token|private[_-]?key)(\s*[:=]\s*)"
            r"([^\s,;}{\x22\x27\]\[]+)",
        ),
        r"\1\2***",
    ),
]

# Unique identifier for the UniteCare console handler to guarantee idempotency
UNITECARE_HANDLER_NAME: Final[str] = "unitecare_console_handler"
DEFAULT_LOG_FORMAT: Final[str] = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
DEFAULT_DATE_FORMAT: Final[str] = "%Y-%m-%d %H:%M:%S"


def redact_sensitive_data(text: str) -> str:
    """Mask sensitive tokens, passwords, credentials and connection strings.

    Applies redaction patterns to prevent accidental exposure of sensitive
    information in log output and error messages.
    """
    if not isinstance(text, str):
        return text

    sanitized = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


class SensitiveDataFormatter(logging.Formatter):
    """Logging formatter that redacts sensitive information from formatted records."""

    def format(self, record: logging.LogRecord) -> str:
        """Format the log record and redact sensitive data from the final output."""
        formatted_message = super().format(record)
        return redact_sensitive_data(formatted_message)


class SensitiveDataFilter(logging.Filter):
    """Logging filter that redacts sensitive data from log record messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Redact sensitive data from the record message if it is a string."""
        if isinstance(record.msg, str):
            if record.args:
                try:
                    record.msg = record.msg % record.args
                    record.args = ()
                except Exception:  # noqa: BLE001, S110
                    pass
            record.msg = redact_sensitive_data(record.msg)
        return True


def configure_logging(log_level: str = "INFO") -> None:
    """Configure centralized application logging.

    Features:
    - Configures Python standard logging with a clean, readable format.
    - Sets the specified log level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    - Idempotent: safe to invoke repeatedly without adding duplicate handlers
      or destroying unrelated third-party handlers.
    - Automatically redacts passwords, tokens, API keys, and connection strings.

    Args:
        log_level: Desired log level string (case-insensitive).
    """
    normalized_level = log_level.strip().upper()
    numeric_level = getattr(logging, normalized_level, logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Search for an existing UniteCare handler to maintain idempotency
    existing_handler: logging.Handler | None = None
    for handler in root_logger.handlers:
        if getattr(handler, "name", None) == UNITECARE_HANDLER_NAME:
            existing_handler = handler
            break

    formatter = SensitiveDataFormatter(
        fmt=DEFAULT_LOG_FORMAT,
        datefmt=DEFAULT_DATE_FORMAT,
    )

    if existing_handler is not None:
        # Handler already present: update level, stream, and formatter idempotently
        existing_handler.setLevel(numeric_level)
        existing_handler.setFormatter(formatter)
        if isinstance(existing_handler, logging.StreamHandler):
            existing_handler.setStream(sys.stdout)
        if not any(
            isinstance(f, SensitiveDataFilter) for f in existing_handler.filters
        ):
            existing_handler.addFilter(SensitiveDataFilter())
    else:
        # Create and attach the designated UniteCare console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.name = UNITECARE_HANDLER_NAME
        console_handler.setLevel(numeric_level)
        console_handler.setFormatter(formatter)
        console_handler.addFilter(SensitiveDataFilter())
        root_logger.addHandler(console_handler)
