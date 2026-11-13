"""Tests for WP5-C Mobile OTP security, cryptographic digest, rate limits, and challenge lifecycle."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.auth.otp.delivery import MockSMSDeliveryProvider
from app.auth.otp.enums import OTPDeliveryStatus, OTPPurpose, OTPStatus
from app.auth.otp.exceptions import (
    ChallengeAlreadyConsumedError,
    ChallengeExpiredError,
    ChallengeLockedError,
    InvalidOTPError,
    RateLimitExceededError,
    ResendCooldownActiveError,
    SMSDeliveryError,
)
from app.auth.otp.models import OTPChallenge
from app.auth.otp.security import (
    compute_otp_digest,
    generate_otp,
    generate_salt,
    verify_otp_digest,
)
from app.auth.otp.service import OTPService
from app.core.config import Settings
from app.database.base import Base


@pytest.fixture
def test_db_session() -> Session:
    """In-memory SQLite session with all tables created."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def mock_delivery_provider() -> MockSMSDeliveryProvider:
    """Mock SMS delivery provider."""
    return MockSMSDeliveryProvider()


@pytest.fixture
def otp_service(
    test_db_session: Session,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> OTPService:
    """Configured OTPService using mock delivery provider."""
    settings = Settings(
        otp_length=6,
        otp_expiry_seconds=300,
        otp_max_attempts=5,
        otp_resend_cooldown_seconds=30,
        otp_rate_limit_per_phone_window=5,
        otp_rate_limit_window_minutes=15,
        otp_rate_limit_daily=10,
        otp_rate_limit_source_daily=30,
    )
    return OTPService(
        session=test_db_session,
        settings=settings,
        delivery_provider=mock_delivery_provider,
    )


def test_generate_otp_format_and_length() -> None:
    """OTP generation produces numeric strings of requested length."""
    for length in (4, 6, 8, 10):
        code = generate_otp(length)
        assert len(code) == length
        assert code.isdigit()

    with pytest.raises(ValueError):
        generate_otp(3)
    with pytest.raises(ValueError):
        generate_otp(11)


def test_hmac_digest_computation_and_constant_time_verification() -> None:
    """HMAC digest binds challenge ID and salt, and verifies in constant time."""
    cid = uuid4()
    otp = "123456"
    salt = generate_salt()
    secret = "test-secret-key-at-least-32-chars-long"

    digest = compute_otp_digest(cid, otp, salt, secret)
    assert isinstance(digest, str)
    assert len(digest) == 64  # SHA-256 hex string

    # Correct OTP matches
    assert verify_otp_digest(cid, otp, salt, digest, secret) is True

    # Incorrect OTP rejected
    assert verify_otp_digest(cid, "654321", salt, digest, secret) is False

    # Cross-challenge replay prevented (same OTP & salt with different challenge ID)
    other_cid = uuid4()
    assert verify_otp_digest(other_cid, otp, salt, digest, secret) is False

    # Wrong secret rejected
    assert verify_otp_digest(cid, otp, salt, digest, "different-secret-key") is False


def test_no_plaintext_otp_stored_and_masked_repr() -> None:
    """Challenge ORM model stores only HMAC digest and salt, and masks phone in repr."""
    cid = uuid4()
    challenge = OTPChallenge(
        id=cid,
        phone="+919876543210",
        purpose="login",
        otp_digest="dummy-digest",
        salt="dummy-salt",
        resend_cooldown_until=datetime.now(UTC),
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    # Confirm no plaintext otp attribute exists
    assert not hasattr(challenge, "otp")
    assert not hasattr(challenge, "otp_code")

    # Confirm repr masks the phone number
    repr_str = repr(challenge)
    assert "+919876543210" not in repr_str
    assert "+91***3210" in repr_str


def test_secret_exclusion_from_settings_serialization() -> None:
    """HMAC secret is excluded from settings serialization and repr."""
    settings = Settings(
        otp_hmac_secret="super-sensitive-secret-key-at-least-32-characters"
    )
    dumped = settings.model_dump()
    assert "otp_hmac_secret" not in dumped

    repr_str = repr(settings)
    assert "super-sensitive-secret-key" not in repr_str


def test_production_settings_rejects_insecure_secret() -> None:
    """Production mode rejects default or insecure HMAC secret."""
    with pytest.raises(ValueError, match="Insecure or missing OTP_HMAC_SECRET"):
        Settings(
            environment="production",
            otp_hmac_secret="unitecare-dev-otp-hmac-secret-change-in-prod-secure-key",
        )

    with pytest.raises(ValueError, match="Insecure or missing OTP_HMAC_SECRET"):
        Settings(
            environment="production",
            otp_hmac_secret="short",
        )


def test_otp_verification_wrong_attempts_and_lockout(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Challenge locks after maximum incorrect attempts."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    cid = challenge.id
    correct_otp = mock_delivery_provider.last_otp
    assert correct_otp is not None

    # 4 incorrect attempts
    for attempt in range(1, 5):
        with pytest.raises(InvalidOTPError) as exc_info:
            otp_service.verify_otp(cid, "000000")
        assert exc_info.value.attempts_remaining == 5 - attempt

    # 5th incorrect attempt locks the challenge
    with pytest.raises(ChallengeLockedError):
        otp_service.verify_otp(cid, "000000")

    # Subsequent verification with the CORRECT code is now rejected because locked
    with pytest.raises(ChallengeLockedError):
        otp_service.verify_otp(cid, correct_otp)


def test_otp_expiration(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """Expired challenge cannot be verified."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    correct_otp = mock_delivery_provider.last_otp
    assert correct_otp is not None

    # Artificially expire the challenge
    challenge.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    otp_service._session.commit()

    with pytest.raises(ChallengeExpiredError):
        otp_service.verify_otp(challenge.id, correct_otp)


def test_consumed_challenge_cannot_be_reused(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """A successfully verified challenge cannot be reused."""
    phone = "+919876543210"
    challenge, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    correct_otp = mock_delivery_provider.last_otp
    assert correct_otp is not None

    # First verification succeeds
    verified = otp_service.verify_otp(challenge.id, correct_otp)
    assert verified.status == OTPStatus.VERIFIED.value
    assert verified.consumed_at is not None
    otp_service._session.commit()

    # Second verification fails
    with pytest.raises(ChallengeAlreadyConsumedError):
        otp_service.verify_otp(challenge.id, correct_otp)


def test_resend_cooldown_enforcement(
    otp_service: OTPService,
) -> None:
    """Requesting OTP before cooldown elapses raises ResendCooldownActiveError."""
    phone = "+919876543210"
    otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()

    with pytest.raises(ResendCooldownActiveError) as exc_info:
        otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    assert exc_info.value.retry_after_seconds > 0


def test_challenge_supersession(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """New challenge supersedes earlier pending challenge for the same phone and purpose."""
    phone = "+919876543210"
    c1, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()
    otp1 = mock_delivery_provider.last_otp

    # Fast-forward cooldown to allow new request
    c1.resend_cooldown_until = datetime.now(UTC) - timedelta(seconds=1)
    otp_service._session.commit()

    c2, _ = otp_service.request_otp(phone, OTPPurpose.REGISTRATION)
    otp_service._session.commit()
    otp2 = mock_delivery_provider.last_otp

    # c1 is now superseded
    otp_service._session.refresh(c1)
    assert c1.status == OTPStatus.SUPERSEDED.value

    # Verifying c1 raises ChallengeAlreadyConsumedError
    with pytest.raises(ChallengeAlreadyConsumedError):
        otp_service.verify_otp(c1.id, otp1)

    # Verifying c2 succeeds
    verified = otp_service.verify_otp(c2.id, otp2)
    assert verified.status == OTPStatus.VERIFIED.value


def test_rate_limits_window_and_daily(
    otp_service: OTPService,
) -> None:
    """Rolling window and daily rate limits per phone are enforced."""
    phone = "+919876543210"

    # Simulate 5 challenges already issued in the last 10 minutes
    now = datetime.now(UTC)
    for _ in range(5):
        c = OTPChallenge(
            id=uuid4(),
            phone=phone,
            purpose=OTPPurpose.REGISTRATION.value,
            otp_digest="digest",
            salt="salt",
            status=OTPStatus.PENDING.value,
            resend_cooldown_until=now - timedelta(seconds=10),
            expires_at=now + timedelta(minutes=5),
            created_at=now - timedelta(minutes=5),
        )
        otp_service._session.add(c)
    otp_service._session.commit()

    # 6th request within 15-minute window exceeds rate limit
    with pytest.raises(RateLimitExceededError):
        otp_service.request_otp(phone, OTPPurpose.REGISTRATION)


def test_rate_limit_by_source_fingerprint(
    otp_service: OTPService,
) -> None:
    """Rate limit per request source fingerprint is enforced."""
    fingerprint = "client-fingerprint-abc-123"
    now = datetime.now(UTC)

    # Add 30 challenges under the same source fingerprint across different phone numbers
    for i in range(30):
        c = OTPChallenge(
            id=uuid4(),
            phone=f"+9198765432{i:02d}",
            purpose=OTPPurpose.REGISTRATION.value,
            otp_digest="digest",
            salt="salt",
            status=OTPStatus.PENDING.value,
            resend_cooldown_until=now - timedelta(seconds=10),
            expires_at=now + timedelta(minutes=5),
            request_source_fingerprint=fingerprint,
            created_at=now - timedelta(minutes=10),
        )
        otp_service._session.add(c)
    otp_service._session.commit()

    # 31st request from same source is blocked
    with pytest.raises(RateLimitExceededError, match="request source"):
        otp_service.request_otp(
            "+919876543299",
            OTPPurpose.REGISTRATION,
            request_source_fingerprint=fingerprint,
        )


def test_sms_delivery_failure_marks_challenge_failed(
    otp_service: OTPService,
    mock_delivery_provider: MockSMSDeliveryProvider,
) -> None:
    """When SMS delivery fails, the challenge status is marked FAILED and error raised."""
    mock_delivery_provider.simulate_failure = True
    phone = "+919876543210"

    with pytest.raises(SMSDeliveryError):
        otp_service.request_otp(phone, OTPPurpose.REGISTRATION)

    # Inspect the saved challenge in DB
    challenge = otp_service._session.query(OTPChallenge).filter_by(phone=phone).first()
    assert challenge is not None
    assert challenge.status == OTPStatus.FAILED.value
    assert challenge.delivery_status == OTPDeliveryStatus.FAILED.value
