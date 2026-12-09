"""Privacy boundary, data classification, and data-minimization hooks for the AI Gateway.

Guarantees:
- Never sends confidential beneficiary PII, identity documents, credentials,
  session tokens, or API keys to external AI providers by default.
- Enforces input byte limits and task-level privacy classifications before dispatch.
- Redacts incidental PII/secret patterns from minimized operational text.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from app.ai.enums import DataClassification
from app.ai.exceptions import AIPrivacyViolationError, AIValidationError
from app.core.logging import redact_sensitive_data

# Classifications that must NEVER leave the backend to external providers
_BLOCKED_EXTERNAL_CLASSIFICATIONS: frozenset[DataClassification] = frozenset(
    {
        DataClassification.CONFIDENTIAL_PII,
        DataClassification.RESTRICTED_IDENTITY,
    }
)

# Field names that must be stripped or blocked if accidentally supplied in payloads
_FORBIDDEN_PII_FIELD_NAMES: frozenset[str] = frozenset(
    {
        "beneficiary_contact_name",
        "beneficiary_contact_phone",
        "beneficiary_contact_email",
        "beneficiary_name",
        "beneficiary_phone",
        "beneficiary_email",
        "gov_id",
        "gov_id_number",
        "aadhaar",
        "aadhaar_number",
        "pan",
        "pan_number",
        "passport_number",
        "identity_document",
        "address_line",
        "exact_address",
        "street_address",
        "medical_record_number",
        "password",
        "session_token",
        "access_token",
        "refresh_token",
        "csrf_token",
        "api_key",
        "secret",
    }
)

_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s-]?)?\b[6-9]\d{9}\b")
_INTL_PHONE_RE = re.compile(r"\+[1-9](?:[\s.-]?\d){6,14}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_NATIONAL_ID_12_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
_API_KEY_PREFIX_RE = re.compile(
    r"\b(?:AIza[0-9A-Za-z\-_]{10,}|sk-[0-9A-Za-z\-_]{10,}|gsk_[0-9A-Za-z\-_]{10,}|nvapi-[0-9A-Za-z\-_]{10,})\b"
)
_WHITESPACE_RE = re.compile(r"\s+")


def redact_pii_and_secrets(text: str) -> tuple[str, list[str]]:
    """Scrub accidental PII (phones, emails, 12-digit IDs) and credentials from text."""
    if not text:
        return "", []
    redacted_kinds: list[str] = []
    cleaned = redact_sensitive_data(text)
    if cleaned != text:
        redacted_kinds.append("credentials")

    if _API_KEY_PREFIX_RE.search(cleaned):
        cleaned = _API_KEY_PREFIX_RE.sub("[REDACTED_KEY]", cleaned)
        redacted_kinds.append("api_key_token")

    if _EMAIL_RE.search(cleaned):
        cleaned = _EMAIL_RE.sub("[REDACTED_EMAIL]", cleaned)
        redacted_kinds.append("email")

    if _NATIONAL_ID_12_RE.search(cleaned):
        cleaned = _NATIONAL_ID_12_RE.sub("[REDACTED_ID]", cleaned)
        redacted_kinds.append("national_id")

    if _INTL_PHONE_RE.search(cleaned) or _PHONE_RE.search(cleaned):
        cleaned = _INTL_PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
        cleaned = _PHONE_RE.sub("[REDACTED_PHONE]", cleaned)
        redacted_kinds.append("phone")

    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip()
    return cleaned, sorted(set(redacted_kinds))


def _minimize_value(value: Any, path: str, redacted_fields: list[str]) -> Any:
    if isinstance(value, str):
        scrubbed, kinds = redact_pii_and_secrets(value)
        if kinds:
            redacted_fields.append(f"{path}:{','.join(kinds)}")
        return scrubbed
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for k, v in value.items():
            key_lower = str(k).strip().lower()
            child_path = f"{path}.{k}" if path else str(k)
            if key_lower in _FORBIDDEN_PII_FIELD_NAMES:
                redacted_fields.append(child_path)
                continue
            result[str(k)] = _minimize_value(v, child_path, redacted_fields)
        return result
    if isinstance(value, list):
        return [
            _minimize_value(item, f"{path}[{idx}]", redacted_fields)
            for idx, item in enumerate(value)
        ]
    return value


@dataclass(frozen=True, slots=True)
class PrivacyInspectionResult:
    """Sanitized payload and audit metadata produced by the privacy boundary."""

    classification: DataClassification
    minimized_payload: dict[str, Any]
    redacted_fields: tuple[str, ...] = field(default_factory=tuple)
    input_bytes: int = 0


class PrivacyPolicyEnforcer:
    """Enforces UniteCare data classification, size limits, and PII minimization."""

    def enforce_and_minimize(
        self,
        *,
        payload: dict[str, Any],
        classification: DataClassification,
        max_input_bytes: int,
        allow_external_provider: bool,
        target_is_external: bool,
        attachment_bytes_total: int = 0,
    ) -> PrivacyInspectionResult:
        """Validate data classification and minimize payload before provider dispatch."""
        if classification in _BLOCKED_EXTERNAL_CLASSIFICATIONS and target_is_external:
            raise AIPrivacyViolationError(
                f"Privacy policy blocks sending '{classification.value}' data to external AI providers."
            )
        if not allow_external_provider and target_is_external:
            raise AIPrivacyViolationError(
                "Task privacy policy forbids external AI provider processing."
            )

        serialized = json.dumps(payload, default=str, ensure_ascii=False)
        total_bytes = len(serialized.encode("utf-8")) + max(0, attachment_bytes_total)
        if total_bytes > max_input_bytes:
            raise AIValidationError(
                f"AI request input size ({total_bytes} bytes) exceeds task limit ({max_input_bytes} bytes)."
            )

        redacted: list[str] = []
        minimized = _minimize_value(payload, "", redacted)
        if not isinstance(minimized, dict):
            minimized = {}

        # If any explicit restricted identity/credential fields were supplied when targeting external,
        # record redaction; if classification is confidential/restricted it was already blocked above.
        return PrivacyInspectionResult(
            classification=classification,
            minimized_payload=minimized,
            redacted_fields=tuple(sorted(set(redacted))),
            input_bytes=total_bytes,
        )

    @staticmethod
    def model_allows_classification(
        *,
        model_allowed_classifications: tuple[DataClassification, ...],
        request_classification: DataClassification,
        target_is_external: bool,
    ) -> bool:
        if (
            target_is_external
            and request_classification in _BLOCKED_EXTERNAL_CLASSIFICATIONS
        ):
            return False
        return request_classification in model_allowed_classifications
