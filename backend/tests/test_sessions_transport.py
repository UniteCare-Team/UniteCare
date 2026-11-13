"""Unit tests for staged transport sinks separating secrets from DTOs."""

import pytest
from fastapi import Response

from app.sessions.transport import (
    MobileMemoryTokenSink,
    TestingTokenSink,
    WebCookieTransportSink,
)


def test_staged_token_sink_lifecycle_publish_after_commit() -> None:
    """Verify staged token sink enforces two-stage staging and commit-gated publishing."""
    sink = TestingTokenSink()
    assert sink.published_token is None

    # Publishing before staging fails
    with pytest.raises(RuntimeError, match="sink was discarded or never staged"):
        sink.publish_after_commit()

    raw_secret = "test-opaque-session-token-12345"
    sink.stage(raw_secret)

    # Re-staging fails
    with pytest.raises(RuntimeError, match="cannot be re-staged"):
        sink.stage("second-token")

    # Publishing strictly after commit succeeds
    sink.publish_after_commit()
    assert sink.published_token == raw_secret


def test_staged_token_sink_discard_on_rollback() -> None:
    """Verify discard() zeroes out staged token references on transaction rollback."""
    sink = TestingTokenSink()
    sink.stage("secret-token-to-rollback")
    sink.discard()

    # Once discarded, publishing fails closed
    with pytest.raises(RuntimeError, match="sink was discarded"):
        sink.publish_after_commit()
    assert sink.published_token is None


def test_mobile_memory_token_sink_single_use_extraction() -> None:
    """Verify MobileMemoryTokenSink permits exactly one token extraction for response assembly."""
    sink = MobileMemoryTokenSink()
    raw_token = "android-device-secret-token"
    sink.stage(raw_token)

    # Extraction before publishing fails
    with pytest.raises(RuntimeError, match="Token is not published"):
        sink.extract_token_for_response()

    sink.publish_after_commit()

    # First extraction succeeds
    extracted = sink.extract_token_for_response()
    assert extracted == raw_token

    # Second extraction fails (single-use consumption)
    with pytest.raises(RuntimeError, match="Token is not published"):
        sink.extract_token_for_response()

    # Masked string representation
    assert raw_token not in repr(sink)
    assert "[WRITE-ONLY SINK]" in repr(sink)


def test_web_cookie_transport_sink_cookie_headers() -> None:
    """Verify WebCookieTransportSink writes HttpOnly, Secure, SameSite=Lax cookie on Response."""
    response = Response()
    sink = WebCookieTransportSink(response, max_age_seconds=86400)
    raw_token = "web-browser-cookie-token"

    sink.stage(raw_token)
    sink.publish_after_commit()

    cookie_header = response.headers.get("set-cookie")
    assert cookie_header is not None
    assert f"uc_session={raw_token}" in cookie_header
    assert "HttpOnly" in cookie_header or "httponly" in cookie_header.lower()
    assert "Secure" in cookie_header or "secure" in cookie_header.lower()
    assert "SameSite=lax" in cookie_header or "samesite=lax" in cookie_header.lower()
    assert "Path=/" in cookie_header or "path=/" in cookie_header.lower()
