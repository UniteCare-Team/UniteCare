"""Centralized exception handling for UniteCare.

Provides application-wide exception handlers for FastAPI that preserve standard
HTTPException behavior, sanitize validation errors, log unexpected server errors,
and ensure sensitive information and stack traces are never leaked to clients.
"""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import redact_sensitive_data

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
)


def _sanitize_validation_errors(
    errors: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Sanitize validation errors to avoid leaking sensitive submitted values.

    Masks input values for fields whose names match sensitive keywords and
    redacts embedded credentials from string error inputs.
    """
    sanitized: list[dict[str, Any]] = []
    for error in errors:
        error_copy = dict(error)
        loc = error_copy.get("loc", ())
        is_sensitive = any(
            isinstance(part, str)
            and any(keyword in part.lower() for keyword in _SENSITIVE_FIELD_NAMES)
            for part in loc
        )

        if is_sensitive and "input" in error_copy:
            error_copy["input"] = "***"
        elif "input" in error_copy and isinstance(error_copy["input"], str):
            error_copy["input"] = redact_sensitive_data(error_copy["input"])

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


def register_exception_handlers(app: FastAPI) -> None:
    """Register centralized exception handlers on the FastAPI application.

    Handlers:
    - StarletteHTTPException & FastAPI HTTPException: Preserves status, headers, and detail.
    - RequestValidationError: Preserves HTTP 422 structure while protecting sensitive input.
    - Exception: Catches all unexpected internal errors, logs them safely server-side,
      and returns a safe HTTP 500 response.
    """
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
