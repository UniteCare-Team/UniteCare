"""Centralized exception handling for UniteCare.

Provides application-wide exception handlers for FastAPI that preserve standard
HTTPException behavior, sanitize validation errors, log unexpected server errors,
and ensure sensitive information and stack traces are never leaked to clients.
"""

import logging
import re
from typing import Any

import phonenumbers
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from phonenumbers import NumberParseException
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import redact_sensitive_data
from app.onboarding.document_validation import DocumentValidationError
from app.onboarding.supabase_storage import StorageProviderError

logger = logging.getLogger("unitecare.exceptions")

# Compatibility with newer Starlette/Python versions (HTTP 422)
HTTP_422_STATUS = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)

_SENSITIVE_FIELD_NAMES: tuple[str, ...] = (
    "password",
    "passwd",
    "pwd",
    "token",
    "secret",
    "api_key",
    "key",
    "auth",
    "credential",
    "otp",
    "pin",
    "passcode",
)

# Pattern matching international E.164 phone numbers with mandatory '+' prefix
_PHONE_PATTERN: re.Pattern[str] = re.compile(r"\+[1-9](?:[\s.-]?\d){6,14}\b")

# Patterns for credentials, secrets, OTPs and tokens in validation error messages
_CREDENTIAL_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Quoted key-value pairs (passwords, secrets, tokens, API keys, OTPs, PINs)
    (
        re.compile(
            r'(?i)(["\']?(?:password|passwd|pwd|secret(?:[_-]?key)?|token|api[_-]?key|'
            r'access[_-]?token|auth[_-]?token|private[_-]?key|otp(?:[_-]?code)?|pin)["\']?\s*[:=]\s*)'
            r'(["\'])(?:(?!\2).)*\2'
        ),
        r"\1\2***\2",
    ),
    # Unquoted key-value pairs (passwords, secrets, tokens, API keys, OTPs, PINs)
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret(?:[_-]?key)?|token|api[_-]?key|"
            r"access[_-]?token|auth[_-]?token|private[_-]?key|otp(?:[_-]?code)?|pin)(\s*[:=]\s*)"
            r"([^\s,;}{\x22\x27\]\[]+)"
        ),
        r"\1\2***",
    ),
    # Mention of OTP code with digits (e.g. "OTP 123456", "OTP code 123456", "otp: 123456")
    (
        re.compile(r"(?i)\b(otp(?:\s+code)?\s*[:#-]?\s*)(\d{4,10})\b"),
        r"\1***",
    ),
]


def _extract_country_calling_code(digits: list[str]) -> str | None:
    """Identify an ITU-T E.164 country calling code from leading digits.

    Returns the identified country calling code (e.g. '+1', '+7', '+44', '+351')
    if it matches a valid, safely recognized code in libphonenumber metadata;
    otherwise returns None to signal unidentifiable calling code.
    """
    if not digits or digits[0] not in "123456789":
        return None

    d_str = "".join(digits)

    # 1-digit ITU country calling codes: +1 (NANP) and +7 (Russia / Kazakhstan)
    if digits[0] in ("1", "7"):
        return f"+{digits[0]}"

    # 3-digit ITU country calling codes (e.g., +351 Portugal, +880 Bangladesh, +977 Nepal)
    if len(d_str) >= 3 and int(d_str[:3]) in phonenumbers.COUNTRY_CODE_TO_REGION_CODE:
        return f"+{d_str[:3]}"

    # 2-digit ITU country calling codes (e.g., +44 UK, +49 Germany, +91 India)
    if len(d_str) >= 2 and int(d_str[:2]) in phonenumbers.COUNTRY_CODE_TO_REGION_CODE:
        return f"+{d_str[:2]}"

    return None


def _mask_phone_match(match: re.Match[str]) -> str:
    """Mask subscriber digits in an international phone number while retaining country code."""
    raw = match.group(0)
    try:
        parsed = phonenumbers.parse(raw.strip(), None)
        if phonenumbers.is_valid_number(parsed):
            country_code = parsed.country_code
            national_str = str(parsed.national_number)
            suffix = national_str[-4:] if len(national_str) >= 4 else national_str
            return f"+{country_code}***{suffix}"
    except NumberParseException:
        logger.debug(
            "Failed to parse phone candidate with libphonenumber; falling back to generic masking"
        )

    # Fallback masking if libphonenumber parsing fails or number is invalid
    digits = [c for c in raw if c.isdigit()]
    if len(digits) < 7:
        return raw

    suffix = "".join(digits[-4:])
    country_code = _extract_country_calling_code(digits)
    if country_code:
        return f"{country_code}***{suffix}"
    return f"+***{suffix}"


def _mask_phone_in_text(text: str) -> str:
    """Find and mask all international phone numbers in text."""
    return _PHONE_PATTERN.sub(_mask_phone_match, text)


def _sanitize_text(
    text: str,
    raw_input: Any = None,
    is_sensitive: bool = False,
) -> str:
    """Sanitize text to redact credentials, secrets, OTPs, phone numbers, and sensitive input."""
    if not isinstance(text, str):
        return text

    sanitized = text

    # If the error originated from a sensitive field, redact the raw submitted value if echoed
    if is_sensitive and raw_input is not None:
        raw_str = str(raw_input).strip()
        if len(raw_str) >= 2:
            sanitized = sanitized.replace(raw_str, "***")
        elif len(raw_str) == 1:
            sanitized = re.sub(rf"\b{re.escape(raw_str)}\b", "***", sanitized)

    # Redact connection URLs, Bearer tokens, and credential key-value pairs using WP4 utility
    sanitized = redact_sensitive_data(sanitized)

    # Redact credentials, secrets, and OTP patterns
    for pattern, replacement in _CREDENTIAL_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)

    # Mask international phone numbers
    sanitized = _mask_phone_in_text(sanitized)

    return sanitized


def _sanitize_ctx_value(
    val: Any,
    raw_input: Any = None,
    is_sensitive: bool = False,
) -> Any:
    """Ensure context value is JSON-serializable and sanitized against information leakage."""
    if isinstance(val, Exception):
        return _sanitize_text(str(val), raw_input=raw_input, is_sensitive=is_sensitive)
    if isinstance(val, str):
        return _sanitize_text(val, raw_input=raw_input, is_sensitive=is_sensitive)
    if isinstance(val, (int, float, bool)) or val is None:
        return val
    if isinstance(val, dict):
        return {
            k: _sanitize_ctx_value(
                sub_val, raw_input=raw_input, is_sensitive=is_sensitive
            )
            for k, sub_val in val.items()
        }
    if isinstance(val, (list, tuple, set)):
        return [
            _sanitize_ctx_value(item, raw_input=raw_input, is_sensitive=is_sensitive)
            for item in val
        ]
    return _sanitize_text(str(val), raw_input=raw_input, is_sensitive=is_sensitive)


def _is_sensitive_key(name: Any) -> bool:
    """Return True if a field/key name matches any sensitive credential keyword."""
    return isinstance(name, str) and any(
        keyword in name.lower() for keyword in _SENSITIVE_FIELD_NAMES
    )


def _sanitize_input_value(val: Any) -> Any:
    """Recursively redact sensitive keys and values inside validation error input payloads."""
    if isinstance(val, str):
        return _sanitize_text(val)
    if isinstance(val, dict):
        return {
            k: "***" if _is_sensitive_key(k) else _sanitize_input_value(v)
            for k, v in val.items()
        }
    if isinstance(val, list):
        return [_sanitize_input_value(item) for item in val]
    return val


def _sanitize_validation_errors(
    errors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Sanitize validation errors to avoid leaking sensitive submitted values.

    Masks input values for fields whose names match sensitive keywords and
    redacts embedded credentials, OTPs, phone numbers, and secrets from error
    messages and context objects while guaranteeing JSON serializability.
    """
    sanitized: list[dict[str, Any]] = []
    for error in errors:
        error_copy = dict(error)
        loc = error_copy.get("loc", ())
        is_sensitive = any(_is_sensitive_key(part) for part in loc)

        raw_input = error.get("input")

        if is_sensitive and "input" in error_copy:
            error_copy["input"] = "***"
        elif "input" in error_copy:
            error_copy["input"] = _sanitize_input_value(error_copy["input"])

        if "msg" in error_copy and isinstance(error_copy["msg"], str):
            error_copy["msg"] = _sanitize_text(
                error_copy["msg"],
                raw_input=raw_input,
                is_sensitive=is_sensitive,
            )

        if "ctx" in error_copy and isinstance(error_copy["ctx"], dict):
            ctx_copy = dict(error_copy["ctx"])
            for k, v in ctx_copy.items():
                ctx_copy[k] = _sanitize_ctx_value(
                    v, raw_input=raw_input, is_sensitive=is_sensitive
                )
            error_copy["ctx"] = ctx_copy

        sanitized.append(error_copy)
    return sanitized


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException | HTTPException,
) -> JSONResponse:
    """Handle standard HTTPExceptions.

    Preserves the HTTP status code, response headers, and client-facing detail
    message without exposing internal implementation details.
    """
    headers = getattr(exc, "headers", None)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=headers,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Handle request validation errors.

    Returns HTTP 422 Unprocessable Entity with standard detail payload while
    sanitizing sensitive field values from client responses.
    """
    sanitized_errors = _sanitize_validation_errors(exc.errors())
    return JSONResponse(
        status_code=HTTP_422_STATUS,
        content={"detail": sanitized_errors},
    )


async def unhandled_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Handle unexpected server-side exceptions safely.

    Logs the full exception and traceback on the server side using the WP4
    logging implementation, while returning a generic, safe HTTP 500 error
    response to the client without exposing internal details or stack traces.
    """
    logger.exception(
        "Unhandled exception processing %s %s: %s",
        request.method,
        request.url.path,
        redact_sensitive_data(str(exc)),
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error"},
    )


async def storage_provider_exception_handler(
    request: Request,
    exc: StorageProviderError,
) -> JSONResponse:
    """Return a structured, secret-free response for storage provider/config errors."""
    logger.error(
        "Storage provider error on %s %s: code=%s diagnostic=%s",
        request.method,
        request.url.path,
        exc.error_code,
        exc.diagnostic_reason,
    )
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "detail": exc.user_message,
            "error_code": exc.error_code,
        },
        headers={"X-UniteCare-Error-Code": exc.error_code},
    )


async def document_validation_exception_handler(
    request: Request,
    exc: DocumentValidationError,
) -> JSONResponse:
    """Return a structured, user-safe response for document format/size/signature errors."""
    logger.warning(
        "Document validation failed on %s %s: code=%s diagnostic=%s",
        request.method,
        request.url.path,
        exc.error_code,
        exc.diagnostic_reason,
    )
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "detail": exc.user_message,
            "error_code": exc.error_code,
        },
        headers={"X-UniteCare-Error-Code": exc.error_code},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application.

    Handlers:
    - StarletteHTTPException & FastAPI HTTPException: Preserves status, headers, and detail.
    - RequestValidationError: Preserves HTTP 422 structure while protecting sensitive input.
    - StorageProviderError: Preserves structured storage error codes (including DI errors).
    - Exception: Catches all unexpected internal errors, logs them safely server-side,
      and returns a safe HTTP 500 response.
    """
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(
        DocumentValidationError, document_validation_exception_handler
    )
    app.add_exception_handler(StorageProviderError, storage_provider_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
