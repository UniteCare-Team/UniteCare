"""WP5-C Mobile OTP Authentication package."""

from app.auth.otp.enums import OTPDeliveryStatus, OTPPurpose, OTPStatus
from app.auth.otp.exceptions import (
    ChallengeAlreadyConsumedError,
    ChallengeExpiredError,
    ChallengeLockedError,
    ChallengeNotFoundError,
    InactiveNGOMembershipError,
    InvalidOTPError,
    InvalidPhoneError,
    InvalidRecoveryAuthorizationError,
    NGOMembershipUnavailableError,
    OTPError,
    PrivilegedRoleAssignmentForbiddenError,
    RateLimitExceededError,
    RecoveryAuthorizationUnavailableError,
    ResendCooldownActiveError,
    SessionServiceUnavailableError,
    SMSDeliveryError,
)
from app.auth.otp.models import OTPChallenge
from app.auth.otp.service import OTPService

__all__ = [
    "ChallengeAlreadyConsumedError",
    "ChallengeExpiredError",
    "ChallengeLockedError",
    "ChallengeNotFoundError",
    "InactiveNGOMembershipError",
    "InvalidOTPError",
    "InvalidPhoneError",
    "InvalidRecoveryAuthorizationError",
    "NGOMembershipUnavailableError",
    "OTPChallenge",
    "OTPDeliveryStatus",
    "OTPError",
    "OTPPurpose",
    "OTPService",
    "OTPStatus",
    "PrivilegedRoleAssignmentForbiddenError",
    "RateLimitExceededError",
    "RecoveryAuthorizationUnavailableError",
    "ResendCooldownActiveError",
    "SMSDeliveryError",
    "SessionServiceUnavailableError",
]
