"""SMS delivery abstraction and provider implementations for WP5-C Mobile OTP Authentication."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from app.auth.otp.exceptions import SMSDeliveryError


@dataclass(frozen=True, slots=True)
class SMSDeliveryRecord:
    """Recorded SMS transmission metadata."""

    phone: str
    purpose: str
    sent_at: datetime
    # Stored only in-memory for automated tests; never logged to application logs
    otp_code: str


class SMSDeliveryProvider(Protocol):
    """Protocol for SMS delivery providers."""

    def send_otp(self, phone: str, otp: str, purpose: str) -> bool:
        """Transmit the OTP to the specified phone number.

        Raises:
            SMSDeliveryError: If transmission fails, times out, or provider is unconfigured.
        """
        ...


class UnavailableSMSDeliveryProvider:
    """Safe fail-closed delivery provider for production when no SMS vendor is configured."""

    def send_otp(self, phone: str, otp: str, purpose: str) -> bool:
        """Fail closed to prevent fake delivery reporting."""
        raise SMSDeliveryError(
            "SMS delivery provider is not configured. Failing closed."
        )


class MockSMSDeliveryProvider:
    """In-memory mock SMS provider for testing and local development.

    Records delivered messages in memory without exposing them in production logs.
    """

    def __init__(
        self,
        *,
        simulate_failure: bool = False,
        simulate_timeout: bool = False,
    ) -> None:
        self.simulate_failure = simulate_failure
        self.simulate_timeout = simulate_timeout
        self.deliveries: list[SMSDeliveryRecord] = []

    def send_otp(self, phone: str, otp: str, purpose: str) -> bool:
        """Record the delivery in memory or simulate failure/timeout."""
        if self.simulate_timeout:
            raise SMSDeliveryError("SMS provider timed out while delivering OTP.")
        if self.simulate_failure:
            raise SMSDeliveryError("SMS provider failed to deliver OTP to destination.")

        record = SMSDeliveryRecord(
            phone=phone,
            purpose=purpose,
            sent_at=datetime.now(UTC),
            otp_code=otp,
        )
        self.deliveries.append(record)
        return True

    @property
    def last_otp(self) -> str | None:
        """Retrieve the last recorded OTP code (useful in automated tests)."""
        return self.deliveries[-1].otp_code if self.deliveries else None

    def clear(self) -> None:
        """Clear recorded deliveries."""
        self.deliveries.clear()


_default_delivery_provider: SMSDeliveryProvider = UnavailableSMSDeliveryProvider()


def get_delivery_provider() -> SMSDeliveryProvider:
    """Return the currently configured SMS delivery provider."""
    return _default_delivery_provider


def set_delivery_provider(provider: SMSDeliveryProvider) -> None:
    """Set the active SMS delivery provider (used in testing and bootstrapping)."""
    global _default_delivery_provider
    _default_delivery_provider = provider
