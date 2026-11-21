"""Unit and integration tests for centralized exception handling in UniteCare."""

import io
import json
import logging

import pytest
from fastapi import FastAPI, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.testclient import TestClient
from pydantic import BaseModel, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import (
    _mask_phone_in_text,
    _sanitize_validation_errors,
    register_exception_handlers,
)
from app.core.logging import configure_logging

# Compatibility with newer Starlette/Python versions (HTTP 422)
HTTP_422_STATUS = getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422)


class LoginRequest(BaseModel):
    """Test schema for validation testing."""

    username: str
    password: int  # Intentionally require int to trigger validation on string password


class OTPValidationRequest(BaseModel):
    """Test schema for OTP validation testing."""

    phone: str
    otp_code: int  # Intentionally require int to trigger validation on string OTP code


class SensitiveCustomValidatorRequest(BaseModel):
    """Test schema with field validators raising exceptions embedding sensitive data."""

    phone: str
    otp_code: str
    password: str
    secret_note: str

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        if "bad" in v:
            raise ValueError(f"Password '{v}' is rejected due to security policy")
        return v

    @field_validator("otp_code")
    @classmethod
    def check_otp(cls, v: str) -> str:
        if v != "999999":
            raise ValueError(
                f"Validation failed for OTP {v}: internal secret_key=super_secret_key_123"
            )
        return v

    @field_validator("phone")
    @classmethod
    def check_phone(cls, v: str) -> str:
        if "+91" in v:
            raise ValueError(
                f"Phone dispatch failed for number {v}: contact support at +1-415-555-2671"
            )
        return v

    @field_validator("secret_note")
    @classmethod
    def check_secret_note(cls, v: str) -> str:
        raise ValueError(
            "Service unavailable with Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9 and "
            "postgresql://unitecare_user:unitecare_password@localhost:5433/unitecare_db"
        )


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

    @app.post("/test/validation-otp")
    def validation_otp_endpoint(data: OTPValidationRequest) -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/test/validation-sensitive-custom")
    def validation_sensitive_custom_endpoint(
        data: SensitiveCustomValidatorRequest,
    ) -> dict[str, str]:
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


def test_request_validation_sanitizes_password_in_sibling_missing_field_dict_input(
    app_with_handlers: FastAPI,
) -> None:
    """When a sibling field is missing, sensitive keys inside dict input must be masked."""
    client = TestClient(app_with_handlers)
    secret_password = "sibling_secret_password_789"
    response = client.post(
        "/test/validation",
        json={"password": secret_password},
    )
    assert response.status_code == HTTP_422_STATUS
    assert secret_password not in response.text
    detail = response.json()["detail"]
    username_error = next(err for err in detail if "username" in err.get("loc", []))
    assert username_error["input"]["password"] == "***"


def test_request_validation_sanitizes_otp_field_input(
    app_with_handlers: FastAPI,
) -> None:
    """Submitted OTP values in invalid fields must be masked in 422 responses."""
    client = TestClient(app_with_handlers)
    secret_otp = "secret_plain_otp_987654"
    response = client.post(
        "/test/validation-otp",
        json={"phone": "+919876543210", "otp_code": secret_otp},
    )
    assert response.status_code == HTTP_422_STATUS
    assert secret_otp not in response.text

    detail = response.json()["detail"]
    otp_error = next(err for err in detail if "otp_code" in err.get("loc", []))
    assert otp_error["input"] == "***"


def test_request_validation_sanitizes_exception_context_and_message_leakage(
    app_with_handlers: FastAPI,
) -> None:
    """Exception objects converted to strings in error context must not leak sensitive data."""
    client = TestClient(app_with_handlers)
    cleartext_password = "bad_password_cleartext_999"
    secret_otp = "123456"
    internal_key = "super_secret_key_123"
    jwt_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    db_password = "unitecare_password"
    phone_1 = "+919876543210"
    phone_2 = "+1-415-555-2671"

    response = client.post(
        "/test/validation-sensitive-custom",
        json={
            "phone": phone_1,
            "otp_code": secret_otp,
            "password": cleartext_password,
            "secret_note": "check_db",
        },
    )
    assert response.status_code == HTTP_422_STATUS
    body_text = response.text

    # None of the cleartext sensitive secrets or full phone numbers may appear in the response
    assert cleartext_password not in body_text
    assert secret_otp not in body_text
    assert internal_key not in body_text
    assert jwt_token not in body_text
    assert db_password not in body_text
    assert phone_1 not in body_text
    assert phone_2 not in body_text

    detail = response.json()["detail"]

    # Password error checks
    pwd_err = next(err for err in detail if "password" in err.get("loc", []))
    assert pwd_err["input"] == "***"
    assert "Password '***' is rejected" in pwd_err["msg"]
    assert "Password '***' is rejected" in pwd_err["ctx"]["error"]

    # OTP error checks
    otp_err = next(err for err in detail if "otp_code" in err.get("loc", []))
    assert otp_err["input"] == "***"
    assert "Validation failed for OTP ***: internal secret_key=***" in otp_err["msg"]
    assert (
        "Validation failed for OTP ***: internal secret_key=***"
        in otp_err["ctx"]["error"]
    )

    # Phone error checks
    phone_err = next(err for err in detail if "phone" in err.get("loc", []))
    assert "+91***3210" in phone_err["msg"]
    assert "+1***2671" in phone_err["msg"]
    assert "+91***3210" in phone_err["ctx"]["error"]
    assert "+1***2671" in phone_err["ctx"]["error"]

    # Secret note error checks (Bearer and DB connection)
    note_err = next(err for err in detail if "secret_note" in err.get("loc", []))
    assert "Bearer ***" in note_err["msg"]
    assert "unitecare_user:***@localhost:5433" in note_err["msg"]
    assert "Bearer ***" in note_err["ctx"]["error"]
    assert "unitecare_user:***@localhost:5433" in note_err["ctx"]["error"]


def test_request_validation_masks_phone_numbers_in_exception_messages(
    app_with_handlers: FastAPI,
) -> None:
    """International phone numbers in exception messages and contexts must be masked."""
    raw_errors = [
        {
            "loc": ("body", "phone"),
            "msg": "Value error, Cannot deliver SMS to +919876543210",
            "type": "value_error",
            "ctx": {"error": ValueError("Cannot deliver SMS to +919876543210")},
        },
        {
            "loc": ("body", "contact"),
            "msg": "Value error, Alternate +1-415-555-2671 and UK +44 7911 123456 failed",
            "type": "value_error",
            "ctx": {
                "error": ValueError(
                    "Alternate +1-415-555-2671 and UK +44 7911 123456 failed"
                )
            },
        },
    ]

    sanitized = _sanitize_validation_errors(raw_errors)

    # First error
    assert "+919876543210" not in sanitized[0]["msg"]
    assert "+91***3210" in sanitized[0]["msg"]
    assert "+91***3210" in sanitized[0]["ctx"]["error"]

    # Second error
    assert "+1-415-555-2671" not in sanitized[1]["msg"]
    assert "+44 7911 123456" not in sanitized[1]["msg"]
    assert "+1***2671" in sanitized[1]["msg"]
    assert "+44***3456" in sanitized[1]["msg"]
    assert "+1***2671" in sanitized[1]["ctx"]["error"]
    assert "+44***3456" in sanitized[1]["ctx"]["error"]


def test_unparseable_phone_candidate_never_logged_in_diagnostics(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Invalid or unparseable phone numbers must never leak into server-side diagnostic logs."""
    unparseable_numbers = [
        "+99912345678",  # Unknown country code 999
        "+99087654321",  # Unassigned country code 990
        "+1-000-000-1234",  # Invalid formatting triggering fallback
    ]

    with caplog.at_level(logging.DEBUG, logger="unitecare.exceptions"):
        for num in unparseable_numbers:
            raw_errors = [
                {
                    "loc": ("body", "phone"),
                    "msg": f"Value error, Invalid candidate {num}",
                    "type": "value_error",
                    "ctx": {"error": ValueError(f"Phone {num} parse failure")},
                }
            ]
            sanitized = _sanitize_validation_errors(raw_errors)
            # Ensure the phone number was masked in output
            assert num not in sanitized[0]["msg"]
            assert num not in sanitized[0]["ctx"]["error"]

    captured_log = caplog.text

    # Verify that none of the unparseable numbers appear anywhere in the logs
    for num in unparseable_numbers:
        assert num not in captured_log

    # Verify no raw exception traceback was logged with untrusted phone input
    assert "NumberParseException" not in captured_log
    assert "Traceback" not in captured_log

    # Verify that only generic diagnostic messages were logged
    assert (
        "Failed to parse phone candidate with libphonenumber; falling back to generic masking"
        in captured_log
    )


def test_phone_fallback_masking_country_calling_codes() -> None:
    """Fallback masking must safely handle 1-digit, 2-digit, 3-digit and unassigned country codes."""
    test_cases = [
        # 1-digit calling codes (+1 NANP, +7 RU/KZ)
        ("+1-000-000-1234", "+1***1234"),
        ("+7-000-000-5678", "+7***5678"),
        # 2-digit calling codes (+44 UK, +49 Germany, +91 India)
        ("+91-00000-01234", "+91***1234"),
        ("+44-0000-005678", "+44***5678"),
        ("+49-00000-09876", "+49***9876"),
        # 3-digit calling codes (+351 Portugal, +880 Bangladesh, +977 Nepal)
        ("+351-000-001234", "+351***1234"),
        ("+880-0000-05678", "+880***5678"),
        ("+977-0000-09876", "+977***9876"),
        # Unassigned / unidentifiable country codes (mask except final 4 digits)
        ("+999-123-45678", "+***5678"),
        ("+990-123-45678", "+***5678"),
    ]

    for raw_phone, expected_masked in test_cases:
        sanitized = _mask_phone_in_text(f"Phone error for {raw_phone}")
        assert expected_masked in sanitized, (
            f"Expected {expected_masked} in sanitized output, got: {sanitized}"
        )
        assert raw_phone not in sanitized


def test_validation_error_context_json_serializability() -> None:
    """Validation error contexts with non-serializable objects must be JSON serializable."""
    raw_errors = [
        {
            "loc": ("body", "custom"),
            "msg": "Validation failed with error",
            "type": "value_error",
            "ctx": {
                "error": ValueError("Failed validation with phone +919876543210"),
                "runtime_exc": RuntimeError("Runtime error with OTP code 654321"),
                "nested_dict": {
                    "inner_exc": ValueError("Inner token Bearer secret_token_xyz"),
                    "int_val": 42,
                    "bool_val": True,
                    "none_val": None,
                },
                "nested_list": [
                    ValueError("List error with password=my_cleartext_password"),
                    100,
                ],
                "custom_object": object(),
            },
        }
    ]

    sanitized = _sanitize_validation_errors(raw_errors)

    # Must serialize to JSON without throwing TypeError
    serialized_json = json.dumps(sanitized)
    deserialized = json.loads(serialized_json)
    ctx = deserialized[0]["ctx"]

    # Context values must be strings or primitives, with sensitive data redacted
    assert "+919876543210" not in ctx["error"]
    assert "+91***3210" in ctx["error"]

    assert "654321" not in ctx["runtime_exc"]
    assert "OTP code ***" in ctx["runtime_exc"]

    assert "secret_token_xyz" not in ctx["nested_dict"]["inner_exc"]
    assert "Bearer ***" in ctx["nested_dict"]["inner_exc"]
    assert ctx["nested_dict"]["int_val"] == 42
    assert ctx["nested_dict"]["bool_val"] is True
    assert ctx["nested_dict"]["none_val"] is None

    assert "my_cleartext_password" not in ctx["nested_list"][0]
    assert "password=***" in ctx["nested_list"][0]
    assert ctx["nested_list"][1] == 100

    assert isinstance(ctx["custom_object"], str)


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
