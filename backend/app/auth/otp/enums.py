"""Domain enumerations for WP5-C Mobile OTP Authentication."""

from enum import StrEnum


class OTPStatus(StrEnum):
    """Lifecycle status of an OTP challenge."""

    PENDING = "pending"
    VERIFIED = "verified"
    FAILED = "failed"
    LOCKED = "locked"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"


class OTPPurpose(StrEnum):
    """Supported business purposes for OTP issuance."""

    LOGIN = "login"
    REGISTRATION = "registration"
    PHONE_CHANGE = "phone_change"
    RECOVERY = "recovery"


class OTPDeliveryStatus(StrEnum):
    """Delivery status of an OTP transmission."""

    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"
