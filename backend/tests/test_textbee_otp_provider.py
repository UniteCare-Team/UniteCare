"""Unit and configuration tests for the TextBee SMS OTP delivery provider.

All HTTP requests are mocked; no real SMS messages are ever transmitted.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import urllib.error
from typing import Any, Self

import pytest

from app.auth.otp.delivery import (
    AWSSNSSMSDeliveryProvider,
    Fast2SMSSMSDeliveryProvider,
    MockSMSDeliveryProvider,
    MSG91SMSDeliveryProvider,
    TextBeeSMSDeliveryProvider,
    TwilioSMSDeliveryProvider,
    UnavailableSMSDeliveryProvider,
    build_delivery_provider_from_settings,
)
from app.auth.otp.exceptions import SMSDeliveryError
from app.core.config import Settings

FAKE_API_KEY = "tb-test-secret-api-key-do-not-log-999"
FAKE_DEVICE_ID = "tb-device-id-001"
TEST_PHONE = "+919876543210"
TEST_OTP = "482913"


class _FakeHTTPResponse:
    def __init__(self, body: str, status: int = 200) -> None:
        self._body = body.encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> bool:
        return False


def _valid_production_settings_kwargs(**overrides: Any) -> dict[str, Any]:
    mfa_key = base64.b64encode(b"0" * 32).decode("ascii")
    base: dict[str, Any] = {
        "environment": "production",
        "otp_hmac_secret": "a" * 40,
        "csrf_secret_key": "b" * 40,
        "csrf_trusted_origins": ["https://ngo.unitecare.org"],
        "rate_limit_hmac_secret": "c" * 40,
        "mfa_encryption_keys": {"v1": mfa_key},
        "mfa_current_key_version": "v1",
        "email_backend": "smtp",
        "otp_delivery_provider": "textbee",
        "textbee_api_key": FAKE_API_KEY,
    }
    base.update(overrides)
    return base


def test_textbee_selected_by_settings_and_aliases(monkeypatch: pytest.MonkeyPatch):
    """OTP_DELIVERY_PROVIDER=textbee and TEXTBEE_* env aliases resolve TextBeeSMSDeliveryProvider."""
    monkeypatch.setenv("OTP_DELIVERY_PROVIDER", "textbee")
    monkeypatch.setenv("TEXTBEE_API_KEY", FAKE_API_KEY)
    monkeypatch.setenv("TEXTBEE_DEVICE_ID", FAKE_DEVICE_ID)

    settings = Settings(environment="test")
    assert settings.otp_delivery_provider == "textbee"
    assert settings.textbee_api_key == FAKE_API_KEY
    assert settings.textbee_device_id == FAKE_DEVICE_ID
    # Ensure secret is excluded from repr and serialization
    assert FAKE_API_KEY not in repr(settings)
    assert "textbee_api_key" not in settings.model_dump()

    provider = build_delivery_provider_from_settings(settings)
    assert isinstance(provider, TextBeeSMSDeliveryProvider)


def test_textbee_missing_api_key_fails_closed():
    """Missing or whitespace TEXTBEE_API_KEY must raise SMSDeliveryError and never fall back."""
    settings = Settings(
        environment="test",
        otp_delivery_provider="textbee",
        textbee_api_key=None,
    )
    with pytest.raises(SMSDeliveryError, match="TEXTBEE_API_KEY"):
        build_delivery_provider_from_settings(settings)

    with pytest.raises(SMSDeliveryError, match="TEXTBEE_API_KEY"):
        TextBeeSMSDeliveryProvider(api_key="   ")


def test_textbee_request_endpoint_headers_and_optional_device_id(
    monkeypatch: pytest.MonkeyPatch,
):
    """Verify exact endpoint, x-api-key header, JSON payload, and optional deviceId behavior."""
    captured: list[tuple[Any, float]] = []

    def fake_urlopen(req: Any, timeout: float = 0.0) -> _FakeHTTPResponse:
        captured.append((req, timeout))
        return _FakeHTTPResponse(json.dumps({"success": True, "id": "msg-123"}), 201)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    # 1. Without deviceId: key must be omitted from JSON body
    provider_no_device = TextBeeSMSDeliveryProvider(
        api_key=FAKE_API_KEY,
        device_id=None,
        timeout_seconds=7.5,
    )
    assert (
        provider_no_device.send_otp(TEST_PHONE, TEST_OTP, "login", locale="en") is True
    )

    req1, timeout1 = captured[0]
    assert req1.full_url == "https://api.textbee.dev/api/v1/gateway/send-sms"
    assert req1.get_method() == "POST"
    assert timeout1 == 7.5
    headers1 = {k.lower(): v for k, v in req1.header_items()}
    assert headers1["x-api-key"] == FAKE_API_KEY
    assert headers1["content-type"] == "application/json"

    body1 = json.loads(req1.data.decode("utf-8"))
    assert body1["recipients"] == [TEST_PHONE]
    assert TEST_OTP in body1["message"]
    assert "deviceId" not in body1

    # 2. With deviceId configured: included in JSON body
    provider_with_device = TextBeeSMSDeliveryProvider(
        api_key=FAKE_API_KEY,
        device_id=FAKE_DEVICE_ID,
        timeout_seconds=5.0,
    )
    assert (
        provider_with_device.send_otp(TEST_PHONE, TEST_OTP, "registration", locale="hi")
        is True
    )

    req2, _ = captured[1]
    body2 = json.loads(req2.data.decode("utf-8"))
    assert body2["deviceId"] == FAKE_DEVICE_ID
    assert body2["recipients"] == [TEST_PHONE]
    assert TEST_OTP in body2["message"]


def test_textbee_handles_http_errors_timeouts_and_malformed_responses(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """HTTP errors, timeouts, transport failures, malformed JSON, and API errors fail safely without leaking secrets."""
    provider = TextBeeSMSDeliveryProvider(api_key=FAKE_API_KEY, timeout_seconds=3.0)
    caplog.set_level(logging.DEBUG)

    # 1. HTTP 401/500 error
    def raise_http_error(*_args: Any, **_kwargs: Any) -> Any:
        raise urllib.error.HTTPError(
            url=TextBeeSMSDeliveryProvider.ENDPOINT,
            code=401,
            msg="Unauthorized",
            hdrs=None,  # type: ignore[arg-type]
            fp=io.BytesIO(b'{"error": "invalid api key"}'),
        )

    monkeypatch.setattr("urllib.request.urlopen", raise_http_error)
    with pytest.raises(SMSDeliveryError) as exc_http:
        provider.send_otp(TEST_PHONE, TEST_OTP, "login")
    assert FAKE_API_KEY not in str(exc_http.value)
    assert TEST_OTP not in str(exc_http.value)

    # 2. TimeoutError
    def raise_timeout(*_args: Any, **_kwargs: Any) -> Any:
        raise TimeoutError("timed out")

    monkeypatch.setattr("urllib.request.urlopen", raise_timeout)
    with pytest.raises(SMSDeliveryError, match="timed out") as exc_timeout:
        provider.send_otp(TEST_PHONE, TEST_OTP, "login")
    assert FAKE_API_KEY not in str(exc_timeout.value)
    assert TEST_OTP not in str(exc_timeout.value)

    # 3. URLError
    def raise_url_error(*_args: Any, **_kwargs: Any) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", raise_url_error)
    with pytest.raises(SMSDeliveryError, match="failed to deliver") as exc_url:
        provider.send_otp(TEST_PHONE, TEST_OTP, "login")
    assert FAKE_API_KEY not in str(exc_url.value)
    assert TEST_OTP not in str(exc_url.value)

    # 4. Malformed non-JSON response
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_a, **_k: _FakeHTTPResponse("<html>bad gateway</html>", 200),
    )
    with pytest.raises(SMSDeliveryError, match="invalid response"):
        provider.send_otp(TEST_PHONE, TEST_OTP, "login")

    # 5. JSON API error payload (success: false)
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_a, **_k: _FakeHTTPResponse(
            json.dumps({"success": False, "message": "device offline"}), 200
        ),
    )
    with pytest.raises(SMSDeliveryError, match="returned an error"):
        provider.send_otp(TEST_PHONE, TEST_OTP, "login")

    # Confirm zero secret, OTP, or full phone leakage across all logs
    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert FAKE_API_KEY not in combined_logs
    assert TEST_OTP not in combined_logs
    assert TEST_PHONE not in combined_logs


def test_textbee_success_logs_redact_sensitive_values(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
):
    """Successful dispatch must never log API key, OTP code, full phone, or full SMS body."""
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_a, **_k: _FakeHTTPResponse(json.dumps({"success": True}), 200),
    )
    caplog.set_level(logging.DEBUG)

    provider = TextBeeSMSDeliveryProvider(api_key=FAKE_API_KEY)
    assert provider.send_otp(TEST_PHONE, TEST_OTP, "login") is True

    combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert FAKE_API_KEY not in combined_logs
    assert TEST_OTP not in combined_logs
    assert TEST_PHONE not in combined_logs
    assert "+91***3210" in combined_logs


def test_existing_providers_remain_intact():
    """All pre-existing OTP providers continue to resolve cleanly via settings."""
    assert isinstance(
        build_delivery_provider_from_settings(
            Settings(environment="test", otp_delivery_provider="unavailable")
        ),
        UnavailableSMSDeliveryProvider,
    )
    assert isinstance(
        build_delivery_provider_from_settings(
            Settings(environment="test", otp_delivery_provider="mock")
        ),
        MockSMSDeliveryProvider,
    )
    assert isinstance(
        build_delivery_provider_from_settings(
            Settings(
                environment="test",
                otp_delivery_provider="msg91",
                msg91_auth_key="k",
                msg91_template_id="t",
            )
        ),
        MSG91SMSDeliveryProvider,
    )
    assert isinstance(
        build_delivery_provider_from_settings(
            Settings(
                environment="test",
                otp_delivery_provider="fast2sms",
                fast2sms_api_key="k",
            )
        ),
        Fast2SMSSMSDeliveryProvider,
    )
    assert isinstance(
        build_delivery_provider_from_settings(
            Settings(
                environment="test",
                otp_delivery_provider="twilio",
                twilio_account_sid="AC123",
                twilio_auth_token="tok",
                twilio_from_number="+15550001111",
            )
        ),
        TwilioSMSDeliveryProvider,
    )
    assert isinstance(
        build_delivery_provider_from_settings(
            Settings(environment="test", otp_delivery_provider="aws_sns")
        ),
        AWSSNSSMSDeliveryProvider,
    )


def test_production_validation_rejects_mock_unavailable_and_unconfigured_textbee():
    """Production validation continues rejecting mock/unavailable and requires TEXTBEE_API_KEY when textbee is selected."""
    with pytest.raises(ValueError, match="Real OTP delivery provider required"):
        Settings(**_valid_production_settings_kwargs(otp_delivery_provider="mock"))

    with pytest.raises(ValueError, match="Real OTP delivery provider required"):
        Settings(
            **_valid_production_settings_kwargs(otp_delivery_provider="unavailable")
        )

    with pytest.raises(ValueError, match="TEXTBEE_API_KEY"):
        Settings(
            **_valid_production_settings_kwargs(
                otp_delivery_provider="textbee", textbee_api_key=None
            )
        )

    # Valid production config with TextBee API key succeeds
    prod_settings = Settings(**_valid_production_settings_kwargs())
    assert prod_settings.otp_delivery_provider == "textbee"
    assert isinstance(
        build_delivery_provider_from_settings(prod_settings),
        TextBeeSMSDeliveryProvider,
    )
