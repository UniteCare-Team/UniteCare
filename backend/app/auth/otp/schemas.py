"""Pydantic schemas for WP5-C Mobile OTP Authentication API."""

import re
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.auth.otp.enums import OTPPurpose
from app.identity.enums import RoleCode, ScopeType


class OTPRequestPayload(BaseModel):
    """Payload to request an OTP code."""

    model_config = ConfigDict(extra="forbid")

    phone: str = Field(
        ...,
        description="International phone number with mandatory '+' prefix (E.164 format).",
        examples=["+919876543210"],
    )
    purpose: OTPPurpose = Field(
        default=OTPPurpose.LOGIN,
        description="Purpose of OTP issuance: login, registration, phone_change, recovery.",
    )
    request_source_fingerprint: str | None = Field(
        default=None,
        description="Optional client source/device fingerprint for rate-limiting.",
    )
    locale: str = Field(
        default="en",
        max_length=10,
        description="Preferred SMS template language: en, hi, or bn.",
    )

    @field_validator("phone")
    @classmethod
    def validate_phone_prefix(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed.startswith("+"):
            raise ValueError(
                "Phone number must start with an explicit international '+' prefix."
            )
        return trimmed


class OTPRequestResponse(BaseModel):
    """Generic response to mitigate account enumeration attacks."""

    status: str = "ok"
    message: str
    challenge_id: UUID | None = None
    resend_cooldown_seconds: int = 30
    expires_in_seconds: int = 300


class OTPVerifyPayload(BaseModel):
    """Payload to verify an OTP challenge."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: UUID = Field(
        ..., description="Challenge UUID received during OTP request."
    )
    otp_code: str = Field(
        ...,
        min_length=4,
        max_length=10,
        description="Numeric OTP code received via SMS.",
    )
    active_scope_type: ScopeType | None = Field(
        default=None,
        description="Optional active scope type to activate for this session.",
    )
    active_scope_id: UUID | None = Field(
        default=None,
        description="Optional organization or branch UUID for the active scope.",
    )
    active_jurisdiction_code: str | None = Field(
        default=None,
        description="Optional jurisdiction code for the active scope.",
    )
    client_type: Literal["android", "web"] = Field(
        default="android",
        description="Session transport target: 'android' (Bearer token) or 'web' (HttpOnly session + CSRF cookies).",
    )

    @field_validator("otp_code")
    @classmethod
    def validate_otp_digits(cls, value: str) -> str:
        trimmed = value.strip()
        if not re.fullmatch(r"\d+", trimmed):
            raise ValueError("OTP code must contain only numeric digits.")
        return trimmed


class OTPLoginResponse(BaseModel):
    """Response returned upon successful OTP login."""

    status: str = "ok"
    user_id: UUID
    auth_method: str = "otp"
    assurance_level: str = "aal1"
    mfa_verified: bool = False
    is_restricted: bool = False
    roles: list[str]
    member_code: str | None = None
    membership_status: str | None = None
    active_organization_id: UUID | None = None
    active_branch_id: UUID | None = None
    session: dict[str, Any] | None = None
    access_token: str | None = None


class OTPRegisterPayload(BaseModel):
    """Payload to complete registration with a verified OTP."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: UUID = Field(..., description="Challenge UUID.")
    otp_code: str = Field(
        ...,
        min_length=4,
        max_length=10,
        description="Numeric OTP code.",
    )
    role_code: RoleCode = Field(
        default=RoleCode.VOLUNTEER,
        description="Self-registration role: volunteer, field_reporter, donor, independent_social_worker.",
    )
    scope_type: ScopeType = Field(
        default=ScopeType.PLATFORM,
        description="Target scope type.",
    )
    scope_id: UUID | None = Field(
        default=None,
        description="Organization or branch UUID if applicable.",
    )
    jurisdiction_code: str | None = Field(
        default=None,
        description="Jurisdiction code if applicable.",
    )
    # Extended mobile registration details (Volunteer & Independent Worker — no email/password)
    full_name: str | None = Field(default=None, min_length=2, max_length=255)
    account_category: str | None = Field(
        default=None,
        description="Account category: 'volunteer' or 'independent_worker'.",
    )
    invite_code: str | None = Field(
        default=None,
        max_length=32,
        description="Optional NGO volunteer invitation code to redeem atomically.",
    )
    organization_id: UUID | None = Field(
        default=None,
        description="Optional target NGO UUID for a pending volunteer membership request.",
    )
    branch_id: UUID | None = Field(
        default=None,
        description="Optional target branch UUID.",
    )
    skills: list[str] | None = None
    languages: list[str] | None = None
    availability: str | None = Field(default=None, max_length=128)
    experience_summary: str | None = Field(default=None, max_length=2000)
    location_city: str | None = Field(default=None, max_length=128)
    location_state: str | None = Field(default=None, max_length=128)
    location_postal_code: str | None = Field(default=None, max_length=32)
    emergency_contact_name: str | None = Field(default=None, max_length=255)
    emergency_contact_phone: str | None = Field(default=None, max_length=32)

    @field_validator("otp_code")
    @classmethod
    def validate_otp_digits(cls, value: str) -> str:
        trimmed = value.strip()
        if not re.fullmatch(r"\d+", trimmed):
            raise ValueError("OTP code must contain only numeric digits.")
        return trimmed


class OTPRegisterResponse(BaseModel):
    """Response returned upon successful user registration."""

    status: str = "ok"
    user_id: UUID
    identifier_id: UUID
    phone: str
    role_code: str
    scope_type: str
    member_code: str | None = None
    membership_status: str | None = None
    organization_id: UUID | None = None
    branch_id: UUID | None = None
    session: dict[str, Any] | None = None
    access_token: str


class PhoneChangeRequestPayload(BaseModel):
    """Payload for an authenticated user to initiate phone change."""

    model_config = ConfigDict(extra="forbid")

    new_phone: str = Field(
        ...,
        description="New international phone number with '+' prefix.",
        examples=["+919876543211"],
    )

    @field_validator("new_phone")
    @classmethod
    def validate_phone_prefix(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed.startswith("+"):
            raise ValueError(
                "Phone number must start with an explicit international '+' prefix."
            )
        return trimmed


class PhoneChangeVerifyPayload(BaseModel):
    """Payload to verify and commit a phone change."""

    model_config = ConfigDict(extra="forbid")

    challenge_id: UUID = Field(..., description="Challenge UUID.")
    otp_code: str = Field(
        ...,
        min_length=4,
        max_length=10,
        description="Numeric OTP code.",
    )

    @field_validator("otp_code")
    @classmethod
    def validate_otp_digits(cls, value: str) -> str:
        trimmed = value.strip()
        if not re.fullmatch(r"\d+", trimmed):
            raise ValueError("OTP code must contain only numeric digits.")
        return trimmed


class PhoneChangeResponse(BaseModel):
    """Response returned upon successful phone change."""

    status: str = "ok"
    identifier_id: UUID
    phone: str
    is_primary: bool


class RecoveryRequestPayload(BaseModel):
    """Payload to initiate account recovery for a lost phone."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(
        ...,
        description="Canonical user ID of the account to recover.",
    )
    new_phone: str = Field(
        ...,
        description="New international phone number with '+' prefix.",
        examples=["+919876543212"],
    )
    recovery_token: str = Field(
        ...,
        description="Authorized recovery token issued by an approved recovery workflow.",
    )

    @field_validator("new_phone")
    @classmethod
    def validate_phone_prefix(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed.startswith("+"):
            raise ValueError(
                "Phone number must start with an explicit international '+' prefix."
            )
        return trimmed


class RecoveryVerifyPayload(BaseModel):
    """Payload to verify recovery OTP and rotate account phone."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(..., description="Canonical user ID.")
    challenge_id: UUID = Field(..., description="Challenge UUID.")
    otp_code: str = Field(
        ...,
        min_length=4,
        max_length=10,
        description="Numeric OTP code.",
    )
    recovery_token: str = Field(
        ...,
        description="Authorized recovery token.",
    )

    @field_validator("otp_code")
    @classmethod
    def validate_otp_digits(cls, value: str) -> str:
        trimmed = value.strip()
        if not re.fullmatch(r"\d+", trimmed):
            raise ValueError("OTP code must contain only numeric digits.")
        return trimmed
