"""Unit and integration tests for centralized exception handling in UniteCare."""

import io

import pytest
from fastapi import FastAPI, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging

# Compatibility with newer Starlette/Python versions (HTTP 422)
HTTP_422_STATUS = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)


class LoginRequest(BaseModel):
    """Test schema for validation testing."""

    username: str
    password: int  # Intentionally require int to trigger validation on string password


@pytest.fixture
def app_with_handlers() -> FastAPI:
    """Create a FastAPI app with centralized exception handlers registered."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/test/http-exception")
    def raise_http_exception(
        code: int = 404, detail: str = "Resource not found"
    ) -> None:
        headers = {"X-Custom-Header": "UniteCareHeader"}
        if code == status.HTTP_401_UNAUTHORIZED:
            headers["WWW-Authenticate"] = "Bearer"
        raise HTTPException(status_code=code, detail=detail, headers=headers)

    @app.get("/test/starlette-http-exception")
    def raise_starlette_http_exception() -> None:
        raise StarletteHTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden Starlette access",
            headers={"X-Access-Policy": "Deny"},
        )

    @app.post("/test/validation")
    def validation_endpoint(data: LoginRequest) -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/test/unexpected-crash")
    def unexpected_crash() -> None:
        raise RuntimeError(
            "Crash in database query: postgresql://unitecare_user:unitecare_password@localhost:5433/unitecare_db"
        )

    @app.get("/test/crash-with-token")
    def crash_with_token() -> None:
        raise ValueError(
            "Authentication failed with Bearer secret_jwt_token_987654321 and api_key=secret_api_key_456"
        )

    return app


def test_exception_handlers_registered(app_with_handlers: FastAPI) -> None:
    """Exception handlers must be properly registered on the FastAPI app."""
    handlers = app_with_handlers.exception_handlers
    assert StarletteHTTPException in handlers
    assert HTTPException in handlers
    assert RequestValidationError in handlers
    assert Exception in handlers


def test_http_exception_status_code_preservation(app_with_handlers: FastAPI) -> None:
    """HTTPException status codes must be preserved exactly."""
    client = TestClient(app_with_handlers)

    for code in (
        status.HTTP_400_BAD_REQUEST,
        status.HTTP_404_NOT_FOUND,
        status.HTTP_409_CONFLICT,
    ):
        response = client.get(f"/test/http-exception?code={code}&detail=Error_{code}")
        assert response.status_code == code


def test_http_exception_detail_preservation(app_with_handlers: FastAPI) -> None:
    """HTTPException client-facing details must be preserved."""
    client = TestClient(app_with_handlers)
    response = client.get("/test/http-exception?code=404&detail=CustomEntityNotFound")
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {"detail": "CustomEntityNotFound"}


def test_http_exception_headers_preservation(app_with_handlers: FastAPI) -> None:
    """HTTPException response headers must be preserved."""
    client = TestClient(app_with_handlers)
    response = client.get("/test/http-exception?code=401&detail=UnauthorizedAccess")
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.headers.get("x-custom-header") == "UniteCareHeader"
    assert response.headers.get("www-authenticate") == "Bearer"


def test_starlette_http_exception_handled(app_with_handlers: FastAPI) -> None:
    """Starlette HTTPException instances must be caught and formatted."""
    client = TestClient(app_with_handlers)
    response = client.get("/test/starlette-http-exception")
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.json() == {"detail": "Forbidden Starlette access"}
    assert response.headers.get("x-access-policy") == "Deny"


def test_request_validation_returns_422(app_with_handlers: FastAPI) -> None:
    """Validation errors must return HTTP 422 with structured detail."""
    client = TestClient(app_with_handlers)
    response = client.post(
        "/test/validation",
        json={"username": "alice", "password": "not_an_integer_password"},
    )
    assert response.status_code == HTTP_422_STATUS
    data = response.json()
    assert "detail" in data
    assert isinstance(data["detail"], list)


def test_request_validation_sanitizes_sensitive_inputs(
    app_with_handlers: FastAPI,
) -> None:
    """Submitted sensitive values in invalid fields must be masked in 422 responses."""
    client = TestClient(app_with_handlers)
    secret_password = "super_secret_cleartext_password_123"
    response = client.post(
        "/test/validation",
        json={"username": "alice", "password": secret_password},
    )
    assert response.status_code == HTTP_422_STATUS
    body_text = response.text
    assert secret_password not in body_text

    detail = response.json()["detail"]
    password_error = next(err for err in detail if "password" in err.get("loc", []))
    assert password_error["input"] == "***"


def test_unexpected_exception_returns_safe_500(app_with_handlers: FastAPI) -> None:
    """Unexpected server errors must return HTTP 500 with generic detail."""
    client = TestClient(app_with_handlers, raise_server_exceptions=False)
    response = client.get("/test/unexpected-crash")
    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.json() == {"detail": "Internal server error"}


def test_unexpected_exception_does_not_expose_stack_trace_or_message(
    app_with_handlers: FastAPI,
) -> None:
    """Client responses must never expose stack traces or internal exception messages."""
    client = TestClient(app_with_handlers, raise_server_exceptions=False)
    response = client.get("/test/unexpected-crash")
    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    text = response.text
    assert "Traceback" not in text
    assert "RuntimeError" not in text
    assert "Crash in database query" not in text


def test_unexpected_exception_does_not_expose_credentials(
    app_with_handlers: FastAPI,
) -> None:
    """Client responses must never expose database passwords, tokens or credentials."""
    client = TestClient(app_with_handlers, raise_server_exceptions=False)
    response_db = client.get("/test/unexpected-crash")
    assert "unitecare_password" not in response_db.text

    response_token = client.get("/test/crash-with-token")
    assert response_token.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert "secret_jwt_token_987654321" not in response_token.text
    assert "secret_api_key_456" not in response_token.text


def test_unexpected_exception_logs_safely_server_side(
    app_with_handlers: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Server-side logs must capture the exception with sensitive data redacted."""
    string_io = io.StringIO()
    monkeypatch.setattr("sys.stdout", string_io)
    configure_logging("INFO")

    client = TestClient(app_with_handlers, raise_server_exceptions=False)
    response = client.get("/test/unexpected-crash")
    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR

    logged_output = string_io.getvalue()
    # Confirm logging occurred
    assert "Unhandled exception processing GET /test/unexpected-crash" in logged_output
    # Confirm password was redacted in the log output
    assert "unitecare_password" not in logged_output
    assert "unitecare_user:***@localhost:5433" in logged_output
