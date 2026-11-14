"""Typed contracts and data transfer objects for session management."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.identity.contracts import AuthenticatedPrincipal, ScopeContext
from app.identity.enums import AuthAssuranceLevel, AuthMethod, IdentifierType
from app.sessions.enums import ClientType


@dataclass(frozen=True, slots=True)
class SessionMetadataDTO:
    """Internal, immutable representation of a session entity.

    Guaranteed to contain ZERO secret tokens or token digests.
    Safe to log, cache, and pass across domain services.
    """

    session_id: UUID
    user_id: UUID
    client_type: ClientType
    original_auth_method: AuthMethod
    assurance_level: AuthAssuranceLevel
    mfa_verified: bool
    verified_identifier_id: UUID
    verified_identifier_type: IdentifierType | None
    authenticated_at: datetime
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    absolute_expires_at: datetime
    revoked_at: datetime | None = None
    revocation_reason: str | None = None
    active_scope: ScopeContext | None = None
    ip_address: str | None = None
    user_agent: str | None = None


class ClientSessionResponse(BaseModel):
    """Safe, minimal session metadata returned to authenticated users on GET /auth/session."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID = Field(..., description="Unique session identifier.")
    user_id: UUID = Field(..., description="Canonical human user UUID.")
    client_type: ClientType = Field(..., description="Client transport type.")
    original_auth_method: str = Field(
        ..., description="Original authentication factor used."
    )
    assurance_level: str = Field(
        ..., description="Authentication assurance level achieved."
    )
    mfa_verified: bool = Field(
        ..., description="Whether multi-factor authentication was verified."
    )
    created_at: datetime = Field(..., description="UTC creation timestamp.")
    expires_at: datetime = Field(..., description="Current idle expiration timestamp.")


class AdminSessionViewDTO(BaseModel):
    """Privileged session inspection model available only to authorized administrators."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    user_id: UUID
    client_type: ClientType
    original_auth_method: str
    assurance_level: str
    mfa_verified: bool
    masked_ip: str | None = None
    device_summary: str | None = None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    absolute_expires_at: datetime
    is_revoked: bool
    revoked_at: datetime | None = None
    revocation_reason: str | None = None


@dataclass(frozen=True, slots=True)
class SessionHandoffResult:
    """Canonical secret-free session metadata returned to external auth modules."""

    session_id: UUID
    user_id: UUID
    auth_method: str
    original_auth_method: str
    assurance_level: str
    mfa_verified: bool


@dataclass(frozen=True, slots=True)
class CurrentSessionContext:
    """Current authenticated session context injected via FastAPI dependency."""

    principal: AuthenticatedPrincipal
    session_id: UUID
    client_type: ClientType
