"""Enumerations for UniteCare session lifecycle management."""

from enum import StrEnum


class ClientType(StrEnum):
    """Client runtime transport profile."""

    WEB = "web"
    ANDROID = "android"
    API = "api"


class SessionRevocationReason(StrEnum):
    """Audit reason codes for session termination."""

    USER_LOGOUT = "user_logout"
    USER_LOGOUT_ALL = "user_logout_all"
    PASSWORD_CHANGED = "password_changed"
    PASSWORD_RESET = "password_reset"
    ACCOUNT_RESTRICTED = "account_restricted"
    ACCOUNT_BLOCKED = "account_blocked"
    ADMIN_REVOCATION = "admin_revocation"
    SECURITY_ROTATION = "security_rotation"
    SESSION_EXPIRED = "session_expired"
    IDENTIFIER_UNVERIFIED = "identifier_unverified"
    IDENTIFIER_DELETED = "identifier_deleted"
    IDENTIFIER_MISMATCH = "identifier_mismatch"
    CREDENTIAL_RECOVERED = "credential_recovered"
