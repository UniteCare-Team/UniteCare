"""Pydantic request and response schemas for WP5-B authentication endpoints.

Strict security rules:
- Never serialize ORM objects or raw AuthenticatedPrincipal directly.
- Never serialize password hashes, token hashes, or encryption keys.
- Generic failure responses to prevent user/email enumeration.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

# ==============================================================================
# Password Authentication Schemas
# ==============================================================================


class ScopeRequestSchema(BaseModel):
    """Optional requested active authorization scope."""

    model_config = ConfigDict(frozen=True)

    scope_type: str = Field(..., description="Scope type: 'platform' or 'ngo'")
    scope_id: UUID | None = Field(
        default=None, description="Target NGO UUID if scope_type is ngo"
    )
    jurisdiction_code: str | None = Field(
        default=None, description="Jurisdiction code if applicable"
    )


class PasswordLoginRequest(BaseModel):
    """Request payload for email and password authentication."""

    model_config = ConfigDict(frozen=True)

    email: str = Field(..., max_length=255, description="User's email identifier")
    password: str = Field(
        ..., min_length=1, max_length=128, description="User's raw password"
    )
    scope: ScopeRequestSchema | None = Field(
        default=None, description="Optional active scope context"
    )


class SessionResponseSchema(BaseModel):
    """Session representation returned upon successful authentication."""

    model_config = ConfigDict(frozen=True)

    session_id: str
    user_id: UUID
    assurance_level: str
    mfa_verified: bool


class PasswordLoginResponse(BaseModel):
    """Response payload for password login."""

    model_config = ConfigDict(frozen=True)

    status: str = "authenticated"
    mfa_required: bool = False
    session: SessionResponseSchema | None = None
    challenge_token: str | None = None
    enrollment_token: str | None = None
    totp_uri: str | None = None
    message: str = "Authentication successful."


# ==============================================================================
# MFA Schemas
# ==============================================================================


class MfaEnrollConfirmRequest(BaseModel):
    """Payload to confirm initial TOTP enrollment."""

    model_config = ConfigDict(frozen=True)

    enrollment_token: str = Field(..., description="Raw enrollment challenge token")
    totp_code: str = Field(
        ..., min_length=6, max_length=6, description="6-digit TOTP verification code"
    )


class MfaEnrollConfirmResponse(BaseModel):
    """Response returned upon successful MFA enrollment confirmation."""

    model_config = ConfigDict(frozen=True)

    success: bool = True
    session: SessionResponseSchema | None = None
    recovery_codes: list[str] = Field(
        ...,
        description="One-time display of 10 backup recovery codes. Save securely.",
    )
    message: str = "MFA enrollment confirmed successfully."


class MfaLoginVerifyRequest(BaseModel):
    """Payload to verify normal TOTP login challenge."""

    model_config = ConfigDict(frozen=True)

    challenge_token: str = Field(..., description="Raw login challenge token")
    totp_code: str = Field(
        ..., min_length=6, max_length=6, description="6-digit TOTP verification code"
    )


class MfaRecoveryVerifyRequest(BaseModel):
    """Payload to verify backup recovery code during MFA login."""

    model_config = ConfigDict(frozen=True)

    challenge_token: str = Field(..., description="Raw login challenge token")
    recovery_code: str = Field(..., description="Single-use backup recovery code")


class MfaVerifyResponse(BaseModel):
    """Response returned on MFA login verification attempt."""

    model_config = ConfigDict(frozen=True)

    success: bool
    session: SessionResponseSchema | None = None
    remaining_attempts: int | None = None
    is_exhausted: bool | None = None
    message: str


class MfaReauthContextSchema(BaseModel):
    """Re-authentication proof payload for sensitive factor lifecycle operations."""

    model_config = ConfigDict(frozen=True)

    password: str | None = None
    second_factor_code: str | None = None


class MfaRegenerateCodesResponse(BaseModel):
    """Response containing newly generated backup recovery codes."""

    model_config = ConfigDict(frozen=True)

    recovery_codes: list[str]
    message: str = "New recovery codes generated. All prior codes have been revoked."


# ==============================================================================
# Password Reset Schemas
# ==============================================================================


class PasswordResetRequestSchema(BaseModel):
    """Request payload to initiate a password reset."""

    model_config = ConfigDict(frozen=True)

    email: str = Field(..., max_length=255, description="Account email identifier")


class PasswordResetConfirmSchema(BaseModel):
    """Request payload to confirm password reset."""

    model_config = ConfigDict(frozen=True)

    token: str = Field(..., description="Raw password reset token")
    new_password: str = Field(
        ..., min_length=8, max_length=128, description="Replacement password"
    )


class PasswordResetGenericResponse(BaseModel):
    """Generic response for password reset operations."""

    model_config = ConfigDict(frozen=True)

    success: bool = True
    message: str


# ==============================================================================
# Password Change Schemas
# ==============================================================================


class PasswordChangeRequestSchema(BaseModel):
    """Request payload for authenticated password change."""

    model_config = ConfigDict(frozen=True)

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordChangeResponseSchema(BaseModel):
    """Response returned upon password change."""

    model_config = ConfigDict(frozen=True)

    success: bool = True
    message: str = "Password changed successfully."


# ==============================================================================
# NGO Administrator Invitation Schemas
# ==============================================================================


class InvitationSetupRequest(BaseModel):
    """Request payload to redeem NGO administrator invitation and initialize password."""

    model_config = ConfigDict(frozen=True)

    token: str = Field(..., description="Raw invitation token")
    password: str = Field(
        ..., min_length=8, max_length=128, description="Initial account password"
    )


class InvitationSetupResponse(BaseModel):
    """Response returned upon successful invitation redemption."""

    model_config = ConfigDict(frozen=True)

    success: bool = True
    user_id: UUID
    message: str = "Account password successfully initialized and email verified."


# ==============================================================================
# Platform Administrator Bootstrap Schemas
# ==============================================================================


class BootstrapStatusResponse(BaseModel):
    """Response indicating whether initial platform administrator bootstrap is available."""

    model_config = ConfigDict(frozen=True)

    bootstrap_available: bool
    reason: str | None = None


class BootstrapAdminRequest(BaseModel):
    """Request payload for first-time platform administrator setup."""

    model_config = ConfigDict(frozen=True)

    bootstrap_secret: str = Field(..., min_length=1, max_length=256)
    full_name: str = Field(..., min_length=2, max_length=255)
    email: str = Field(..., max_length=255)
    password: str = Field(..., min_length=8, max_length=128)


class BootstrapAdminResponse(BaseModel):
    """Response returned after successful first-time platform admin bootstrap."""

    model_config = ConfigDict(frozen=True)

    status: str = "bootstrap_completed"
    message: str = "Initial Platform Administrator established successfully."
    user_id: UUID
    email: str
    mfa_required: bool = True
    enrollment_token: str
    totp_uri: str
