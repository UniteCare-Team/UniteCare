"""Normalization and validation helpers for identity identifiers and scopes."""

import re
from typing import Final
from uuid import UUID

import phonenumbers
from phonenumbers import NumberParseException

from app.identity.enums import (
    ROLE_ALLOWED_SCOPES,
    IdentifierType,
    RoleCode,
    ScopeType,
)
from app.identity.exceptions import InvalidIdentifierError, InvalidRoleGrantError

# Conservative RFC-aligned email pattern prohibiting whitespace/control chars
# and requiring a non-empty local part and domain with a TLD label.
_EMAIL_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)
_MAX_EMAIL_LENGTH: Final[int] = 254

# Strict international E.164 pattern: '+' followed by country code (non-zero) and
# subscriber digits, totaling 7 to 15 digits.
_E164_PATTERN: Final[re.Pattern[str]] = re.compile(r"^\+[1-9][0-9]{6,14}$")
_PHONE_SEPARATORS: Final[re.Pattern[str]] = re.compile(r"[\s\-().]+")

# Canonical jurisdiction code pattern (e.g., IN, IN-WB, IN-WB-KOL)
_JURISDICTION_PATTERN: Final[re.Pattern[str]] = re.compile(
    r"^[A-Z0-9]{2,16}(?:-[A-Z0-9]{1,16}){0,4}$"
)


def normalize_email(raw_email: str) -> str:
    """Normalize and validate an email address for canonical lookup/storage.

    Rules:
    - Trims surrounding whitespace.
    - Lowercases the full address so lookup is case-insensitive.
    - Enforces maximum length (254 chars) and standard email syntax.
    """
    if not isinstance(raw_email, str):
        raise InvalidIdentifierError("Email identifier must be a string.")

    cleaned = raw_email.strip().lower()
    if not cleaned or len(cleaned) > _MAX_EMAIL_LENGTH:
        raise InvalidIdentifierError("Invalid email identifier format.")

    local_part, _, _ = cleaned.partition("@")
    if not local_part or len(local_part) > 64 or ".." in cleaned:
        raise InvalidIdentifierError("Invalid email identifier format.")

    if not _EMAIL_PATTERN.match(cleaned):
        raise InvalidIdentifierError("Invalid email identifier format.")

    return cleaned


def normalize_phone(raw_phone: str) -> str:
    """Normalize and validate an international phone number.

    Validation is performed using Google's libphonenumber (via the `phonenumbers` library)
    to verify both assigned international country calling codes and national numbering-plan
    validity.

    Rules:
    - Requires an explicit leading '+' country calling code (local numbers without '+'
      are strictly rejected; never silently assumes +91 or any default country).
    - Validates assigned country calling codes and numbering-plan rules.
    - Formats canonical output in standardized E.164 format (e.g. +919876543210).
    """
    if not isinstance(raw_phone, str):
        raise InvalidIdentifierError("Phone identifier must be a string.")

    trimmed = raw_phone.strip()
    if not trimmed.startswith("+"):
        raise InvalidIdentifierError(
            "Phone number must use international E.164 format starting with '+'."
        )

    try:
        parsed = phonenumbers.parse(trimmed, None)
    except NumberParseException as exc:
        raise InvalidIdentifierError(
            "Phone number must be a valid international phone number."
        ) from exc

    if not phonenumbers.is_valid_number(parsed):
        raise InvalidIdentifierError(
            "Phone number must be a valid international phone number."
        )

    return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)


def normalize_identifier(
    identifier_type: IdentifierType | str,
    raw_value: str,
) -> str:
    """Normalize a login identifier according to its IdentifierType."""
    try:
        resolved_type = IdentifierType(identifier_type)
    except ValueError as exc:
        raise InvalidIdentifierError("Unsupported identifier type.") from exc

    if resolved_type == IdentifierType.EMAIL:
        return normalize_email(raw_value)
    return normalize_phone(raw_value)


def normalize_jurisdiction_code(raw_code: str) -> str:
    """Normalize and validate a government jurisdiction code."""
    if not isinstance(raw_code, str):
        raise InvalidRoleGrantError("Jurisdiction code must be a string.")

    cleaned = raw_code.strip().upper().replace("_", "-")
    if not _JURISDICTION_PATTERN.match(cleaned):
        raise InvalidRoleGrantError(
            "Jurisdiction code must use uppercase alphanumeric segments separated by '-'."
        )
    return cleaned


def build_scope_key(
    scope_type: ScopeType | str,
    scope_id: UUID | None = None,
    jurisdiction_code: str | None = None,
) -> tuple[ScopeType, UUID | None, str | None, str]:
    """Validate scope attributes and compute the canonical non-null scope_key.

    Returns:
        Tuple of (scope_type, scope_id, normalized_jurisdiction_code, scope_key).
    """
    try:
        resolved_scope = ScopeType(scope_type)
    except ValueError as exc:
        raise InvalidRoleGrantError("Unsupported scope type.") from exc

    if resolved_scope == ScopeType.PLATFORM:
        if scope_id is not None or jurisdiction_code is not None:
            raise InvalidRoleGrantError(
                "Platform scope must not specify scope_id or jurisdiction_code."
            )
        return resolved_scope, None, None, "platform"

    if resolved_scope in (ScopeType.ORGANIZATION, ScopeType.BRANCH):
        if scope_id is None:
            raise InvalidRoleGrantError(
                f"Scope '{resolved_scope.value}' requires a scope_id."
            )
        if jurisdiction_code is not None:
            raise InvalidRoleGrantError(
                f"Scope '{resolved_scope.value}' must not specify jurisdiction_code."
            )
        prefix = "org" if resolved_scope == ScopeType.ORGANIZATION else "branch"
        return resolved_scope, scope_id, None, f"{prefix}:{scope_id}"

    # ScopeType.GOVERNMENT_JURISDICTION
    normalized_code = (
        normalize_jurisdiction_code(jurisdiction_code)
        if jurisdiction_code is not None
        else None
    )
    if scope_id is None and normalized_code is None:
        raise InvalidRoleGrantError(
            "Government jurisdiction scope requires scope_id and/or jurisdiction_code."
        )

    # When both jurisdiction_code and scope_id are supplied:
    # 1. The canonical scope_key is deterministic: it derives from the normalized jurisdiction_code
    #    ("gov:<CODE>") so that grants are consistently and unambiguously referenced across UniteCare.
    # 2. WP12 is responsible for verifying that scope_id (UUID) and jurisdiction_code refer to
    #    the same underlying government jurisdiction entity before granting the role.
    if normalized_code is not None:
        scope_key = f"gov:{normalized_code}"
    else:
        scope_key = f"gov:id:{scope_id}"

    return resolved_scope, scope_id, normalized_code, scope_key


def validate_role_scope(
    role_code: RoleCode | str,
    scope_type: ScopeType | str,
) -> tuple[RoleCode, ScopeType]:
    """Ensure the given role_code is permitted within the given scope_type."""
    try:
        resolved_role = RoleCode(role_code)
    except ValueError as exc:
        raise InvalidRoleGrantError("Unsupported role code.") from exc

    try:
        resolved_scope = ScopeType(scope_type)
    except ValueError as exc:
        raise InvalidRoleGrantError("Unsupported scope type.") from exc

    allowed_scopes = ROLE_ALLOWED_SCOPES[resolved_role]
    if resolved_scope not in allowed_scopes:
        raise InvalidRoleGrantError(
            f"Role '{resolved_role.value}' is not permitted in scope '{resolved_scope.value}'."
        )

    return resolved_role, resolved_scope
