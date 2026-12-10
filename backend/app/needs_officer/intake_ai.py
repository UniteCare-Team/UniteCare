"""AI-Assisted NGO Need Intake extraction through UnifiedAIGateway.

Transforms an authorized officer's unstructured community requirement text into
a strictly validated, grounded Community Need draft suggestion while preserving
mandatory human review and explicit submission controls.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any
from uuid import UUID

from pydantic import ValidationError

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    TaskIdentifier,
)
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    NeedIntakeExtractionInput,
    NeedIntakeExtractionOutput,
)
from app.core.config import Settings, get_settings
from app.needs.enums import NeedCategory, NeedUrgency
from app.needs.schemas import ResourceRequirementSchema
from app.needs_officer.matching_verification import _PRIVACY_RESTRICTED_MARKERS_RE
from app.needs_officer.schemas import (
    NeedIntakeAiExtractResponse,
    validate_optional_pin_code,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

    from app.ai.gateway import UnifiedAIGateway

NEED_INTAKE_SCHEMA_VERSION = "intake_ai.v1"

_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_ISO_DATE_RE = re.compile(r"\b20\d{2}-\d{2}-\d{2}\b")
_WORD_NUMBERS: dict[str, float] = {
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "twelve": 12.0,
    "fifteen": 15.0,
    "twenty": 20.0,
    "thirty": 30.0,
    "forty": 40.0,
    "fifty": 50.0,
    "hundred": 100.0,
}

_ERROR_AVAILABILITY_MAP: dict[AIErrorCategory, tuple[str, str]] = {
    AIErrorCategory.AI_DISABLED: (
        "ai_disabled",
        "AI gateway is disabled (AI_ENABLED=false). You can continue entering fields manually.",
    ),
    AIErrorCategory.TASK_DISABLED: (
        "task_disabled",
        "AI Need Intake extraction is disabled in backend configuration.",
    ),
    AIErrorCategory.USER_PREFERENCE_DISABLED: (
        "user_preference_disabled",
        "Your account AI Assist preference is OFF. Toggle AI Assist ON or complete fields manually.",
    ),
    AIErrorCategory.PROVIDER_NOT_CONFIGURED: (
        "provider_not_configured",
        "No external zero-billing AI provider credentials are configured on the backend.",
    ),
    AIErrorCategory.QUOTA_EXHAUSTED: (
        "quota_exhausted",
        "Daily AI free-tier request quota is exhausted. Complete or edit the draft manually.",
    ),
    AIErrorCategory.PROVIDER_IN_COOLDOWN: (
        "cooldown_active",
        "AI provider is temporarily cooling down after rate/error limits. Please try again shortly.",
    ),
    AIErrorCategory.RATE_LIMITED: (
        "cooldown_active",
        "AI provider rate limit reached. Please retry in a few moments or edit manually.",
    ),
    AIErrorCategory.TIMEOUT: (
        "timeout",
        "AI provider request timed out before returning structured output.",
    ),
    AIErrorCategory.PRIVACY_POLICY_BLOCKED: (
        "privacy_blocked",
        "Input appears to contain restricted identity or confidential PII markers and was blocked from external AI.",
    ),
    AIErrorCategory.OUTPUT_VALIDATION_ERROR: (
        "output_validation_error",
        "AI provider returned malformed or ungrounded output. Please adjust your requirement text or enter fields manually.",
    ),
    AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION: (
        "ai_unavailable",
        "Mock AI output is prohibited in staging and production environments.",
    ),
}


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _collect_supported_numbers(text: str) -> set[float]:
    values = {float(m) for m in _NUMBER_RE.findall(text)}
    lower_tokens = set(re.findall(r"[a-z]+", text.lower()))
    for word, val in _WORD_NUMBERS.items():
        if word in lower_tokens:
            values.add(val)
    return values


def _collect_supported_tokens(text: str, extra: str | None = None) -> set[str]:
    combined = f"{text} {extra or ''}".lower()
    return {tok for tok in re.findall(r"[a-z0-9]+", combined) if len(tok) >= 2}


def _token_grounded(candidate: str | None, supported_tokens: set[str]) -> str | None:
    if not candidate or not candidate.strip():
        return None
    cleaned, _ = redact_pii_and_secrets(candidate.strip())
    if not cleaned:
        return None
    cand_tokens = [
        tok for tok in re.findall(r"[a-z0-9]+", cleaned.lower()) if len(tok) >= 2
    ]
    if cand_tokens and any(tok in supported_tokens for tok in cand_tokens):
        return cleaned
    return None


def _fail_result(
    *,
    availability_state: str,
    error_category: AIErrorCategory,
    error_message: str,
    redacted_fields: list[str] | None = None,
    gateway_request_id: str | None = None,
    provider_id: str | None = None,
    model_id: str | None = None,
) -> NeedIntakeAiExtractResponse:
    return NeedIntakeAiExtractResponse(
        success=False,
        ai_availability_state=availability_state,
        external_ai_used=False,
        human_review_required=True,
        provider_id=provider_id,
        model_id=model_id,
        gateway_request_id=gateway_request_id,
        error_category=error_category.value,
        error_message=error_message,
        redacted_fields=redacted_fields or [],
        validation_warnings=[error_message],
        ai_provenance={
            "task_id": TaskIdentifier.NEED_INTAKE_EXTRACTION.value,
            "schema_version": NEED_INTAKE_SCHEMA_VERSION,
            "mode": "gateway_ai_need_intake",
            "success": False,
            "external_ai_used": False,
            "ai_availability_state": availability_state,
            "error_category": error_category.value,
            "gateway_request_id": gateway_request_id,
            "provider_id": provider_id,
            "model_id": model_id,
            "requires_human_review": True,
            "auto_submitted": False,
            "generated_at": _utcnow().isoformat(),
        },
    )


def extract_need_intake_with_gateway(
    session: Session,
    *,
    requirement_text: str,
    organization_id: UUID,
    branch_name: str | None = None,
    language_hint: str = "auto",
    user_ai_assist_enabled: bool = True,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    correlation_id: str | None = None,
) -> NeedIntakeAiExtractResponse:
    """Run privacy-minimized, evidence-grounded Need Intake extraction through UnifiedAIGateway."""
    cfg = settings or get_settings()
    raw_text = (requirement_text or "").strip()
    if len(raw_text) < 10:
        return _fail_result(
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.INPUT_VALIDATION_ERROR,
            error_message="Enter at least 10 characters describing the community requirement.",
        )

    max_chars = max(200, cfg.ai_need_intake_max_chars)
    bounded_text = raw_text[:max_chars]

    # Reject restricted identity or confidential medical markers before any external dispatch
    if _PRIVACY_RESTRICTED_MARKERS_RE.search(bounded_text):
        return _fail_result(
            availability_state="privacy_blocked",
            error_category=AIErrorCategory.PRIVACY_POLICY_BLOCKED,
            error_message=_ERROR_AVAILABILITY_MAP[
                AIErrorCategory.PRIVACY_POLICY_BLOCKED
            ][1],
        )

    scrubbed_text, redacted_kinds = redact_pii_and_secrets(bounded_text)

    if not cfg.ai_enabled:
        return _fail_result(
            availability_state="ai_disabled",
            error_category=AIErrorCategory.AI_DISABLED,
            error_message=_ERROR_AVAILABILITY_MAP[AIErrorCategory.AI_DISABLED][1],
            redacted_fields=redacted_kinds,
        )

    if not cfg.ai_need_intake_extraction_enabled:
        return _fail_result(
            availability_state="task_disabled",
            error_category=AIErrorCategory.TASK_DISABLED,
            error_message=_ERROR_AVAILABILITY_MAP[AIErrorCategory.TASK_DISABLED][1],
            redacted_fields=redacted_kinds,
        )

    if not user_ai_assist_enabled:
        return _fail_result(
            availability_state="user_preference_disabled",
            error_category=AIErrorCategory.USER_PREFERENCE_DISABLED,
            error_message=_ERROR_AVAILABILITY_MAP[
                AIErrorCategory.USER_PREFERENCE_DISABLED
            ][1],
            redacted_fields=redacted_kinds,
        )

    gw = gateway or resolve_ai_gateway(db=session, settings=cfg)
    req_input = NeedIntakeExtractionInput(
        requirement_text=scrubbed_text,
        branch_name=(branch_name or "").strip()[:160] or None,
        language_hint=(language_hint or "auto").strip()[:16] or "auto",
        allowed_categories=[c.value for c in NeedCategory],
        allowed_urgencies=[u.value for u in NeedUrgency],
    )
    text_hash = hashlib.sha256(scrubbed_text.encode("utf-8")).hexdigest()[:16]
    ai_response = gw.execute(
        AIRequest(
            task_id=TaskIdentifier.NEED_INTAKE_EXTRACTION.value,
            payload=req_input.model_dump(mode="json"),
            data_classification=DataClassification.MINIMIZED_NON_PII,
            organization_id=organization_id,
            user_ai_assist_enabled=user_ai_assist_enabled,
            correlation_id=correlation_id or f"need-intake-{text_hash}",
        )
    )

    is_mock_provider = bool(
        ai_response.provider_id == AIProviderId.MOCK
        or ai_response.provenance.get("is_mock")
    )
    if is_mock_provider and (cfg.is_production or cfg.is_staging):
        return _fail_result(
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION,
            error_message=_ERROR_AVAILABILITY_MAP[
                AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION
            ][1],
            redacted_fields=list(
                dict.fromkeys([*redacted_kinds, *ai_response.redacted_fields])
            ),
            gateway_request_id=ai_response.request_id,
        )

    if not ai_response.success or not isinstance(ai_response.structured_output, dict):
        cat = ai_response.error_category or AIErrorCategory.TRANSIENT_ERROR
        avail, default_msg = _ERROR_AVAILABILITY_MAP.get(
            cat,
            (
                "ai_unavailable",
                "External AI provider could not complete intake extraction.",
            ),
        )
        return _fail_result(
            availability_state=avail,
            error_category=cat,
            error_message=ai_response.error_message or default_msg,
            redacted_fields=list(
                dict.fromkeys([*redacted_kinds, *ai_response.redacted_fields])
            ),
            gateway_request_id=ai_response.request_id,
            provider_id=ai_response.provider_id.value
            if ai_response.provider_id
            else None,
            model_id=ai_response.model_id,
        )

    try:
        parsed = NeedIntakeExtractionOutput.model_validate(
            ai_response.structured_output
        )
    except ValidationError:
        return _fail_result(
            availability_state="output_validation_error",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            error_message=_ERROR_AVAILABILITY_MAP[
                AIErrorCategory.OUTPUT_VALIDATION_ERROR
            ][1],
            redacted_fields=list(
                dict.fromkeys([*redacted_kinds, *ai_response.redacted_fields])
            ),
            gateway_request_id=ai_response.request_id,
            provider_id=ai_response.provider_id.value
            if ai_response.provider_id
            else None,
            model_id=ai_response.model_id,
        )

    if (
        parsed.human_review_required is not True
        or parsed.has_prohibited_authority_claims()
    ):
        return _fail_result(
            availability_state="output_validation_error",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR,
            error_message=(
                "AI output failed mandatory human-review or non-authority safety checks."
            ),
            redacted_fields=list(
                dict.fromkeys([*redacted_kinds, *ai_response.redacted_fields])
            ),
            gateway_request_id=ai_response.request_id,
            provider_id=ai_response.provider_id.value
            if ai_response.provider_id
            else None,
            model_id=ai_response.model_id,
        )

    # Evidence-grounding checks: strip hallucinated quantities, dates, or locations
    warnings = list(
        dict.fromkeys(w.strip() for w in parsed.validation_warnings if w.strip())
    )
    missing_info = list(
        dict.fromkeys(m.strip() for m in parsed.missing_information if m.strip())
    )
    ambiguities = list(
        dict.fromkeys(a.strip() for a in parsed.ambiguities if a.strip())
    )

    supported_numbers = _collect_supported_numbers(scrubbed_text)
    supported_tokens = _collect_supported_tokens(scrubbed_text, extra=branch_name)
    supported_dates = set(_ISO_DATE_RE.findall(scrubbed_text))

    resolved_category: NeedCategory | None = None
    if parsed.category and parsed.category.strip():
        try:
            resolved_category = NeedCategory(parsed.category.strip().lower())
        except ValueError:
            ambiguities.append(
                "Unrecognized need category returned; select primary category manually."
            )

    resolved_urgency: NeedUrgency | None = None
    if parsed.urgency and parsed.urgency.strip():
        try:
            resolved_urgency = NeedUrgency(parsed.urgency.strip().lower())
        except ValueError:
            ambiguities.append(
                "Unrecognized urgency level returned; confirm urgency manually."
            )

    grounded_resources: list[ResourceRequirementSchema] = []
    seen_res: set[tuple[str, str]] = set()
    for item in parsed.required_resources:
        clean_name = redact_pii_and_secrets(item.name.strip())[0][:200]
        if not clean_name:
            continue
        clean_unit = (
            redact_pii_and_secrets((item.unit or "").strip())[0][:64] or "units"
        )
        if item.quantity is None or item.quantity <= 0:
            missing_info.append(f"Quantity for '{clean_name}'")
            warnings.append(
                f"Resource '{clean_name}' was mentioned without a positive quantity; left unpopulated for manual entry."
            )
            continue
        if float(item.quantity) not in supported_numbers:
            warnings.append(
                f"Removed ungrounded quantity ({item.quantity:g} {clean_unit} for '{clean_name}') not found in source text."
            )
            missing_info.append(f"Exact quantity for '{clean_name}'")
            continue
        key = (clean_name.lower(), clean_unit.lower())
        if key not in seen_res:
            seen_res.add(key)
            grounded_resources.append(
                ResourceRequirementSchema(
                    name=clean_name,
                    quantity=float(item.quantity),
                    unit=clean_unit,
                )
            )

    loc = parsed.location
    address_line = _token_grounded(loc.address_line, supported_tokens)
    locality = _token_grounded(loc.locality, supported_tokens)
    city = _token_grounded(loc.city, supported_tokens)
    district = _token_grounded(loc.district, supported_tokens)
    state_province = _token_grounded(loc.state_province, supported_tokens)
    country_code: str | None = None
    if loc.country_code and _token_grounded(loc.country_code, supported_tokens):
        country_code = loc.country_code.strip().upper()[:2]

    pin_code: str | None = None
    if loc.pin_code and loc.pin_code.strip():
        raw_pin = loc.pin_code.strip()
        if raw_pin in scrubbed_text:
            try:
                pin_code = validate_optional_pin_code(raw_pin, country_code or "IN")
            except ValueError:
                pin_code = None

    # Discard hallucinated street/city/state values transparently
    if loc.city and not city:
        warnings.append(
            "Removed ungrounded city suggestion not present in requirement text."
        )
    if loc.state_province and not state_province:
        warnings.append(
            "Removed ungrounded state/province suggestion not present in requirement text."
        )

    target_date_val: date | None = None
    if parsed.target_date and parsed.target_date.strip():
        raw_td = parsed.target_date.strip()[:10]
        if raw_td in supported_dates:
            try:
                target_date_val = date.fromisoformat(raw_td)
            except ValueError:
                target_date_val = None
        if target_date_val is None:
            warnings.append(
                "Removed ungrounded calendar target date not explicitly stated in text; confirm target date manually."
            )
            ambiguities.append("Exact calendar target date requires human confirmation")

    deadline_text = (
        redact_pii_and_secrets(parsed.requested_deadline_text.strip())[0][:120]
        if parsed.requested_deadline_text and parsed.requested_deadline_text.strip()
        else None
    )
    if deadline_text and target_date_val is None:
        missing_info.append("Exact calendar target date (confirm requested timeframe)")

    clean_title = (
        redact_pii_and_secrets(parsed.title.strip())[0][:200]
        if parsed.title and parsed.title.strip()
        else None
    )
    clean_desc = (
        redact_pii_and_secrets(parsed.description.strip())[0][:4000]
        if parsed.description and parsed.description.strip()
        else None
    )
    clean_subcat = (
        redact_pii_and_secrets(parsed.subcategory.strip())[0][:120]
        if parsed.subcategory and parsed.subcategory.strip()
        else None
    )
    clean_beneficiary = (
        redact_pii_and_secrets(parsed.beneficiary_description.strip())[0][:500]
        if parsed.beneficiary_description and parsed.beneficiary_description.strip()
        else None
    )
    clean_supporting = (
        redact_pii_and_secrets(parsed.supporting_information.strip())[0][:1000]
        if parsed.supporting_information and parsed.supporting_information.strip()
        else None
    )

    # Ensure critical formal submission gaps are always flagged clearly
    if not address_line and not locality:
        missing_info.append("Street / site address or locality / ward")
    if not city:
        missing_info.append("City / town")
    if not state_province:
        missing_info.append("State / Province")
    if not pin_code:
        missing_info.append("PIN / Postal code (if known)")
    if not resolved_urgency:
        missing_info.append("Urgency level")
    missing_info.append("NGO coordination contact details (name & phone/email)")

    suggested_fields: list[str] = []
    if clean_title:
        suggested_fields.append("title")
    if clean_desc:
        suggested_fields.append("description")
    if resolved_category:
        suggested_fields.append("category")
    if resolved_urgency:
        suggested_fields.append("urgency")
    if address_line:
        suggested_fields.append("address_line")
    if locality:
        suggested_fields.append("locality")
    if city:
        suggested_fields.append("city")
    if district:
        suggested_fields.append("district")
    if state_province:
        suggested_fields.append("state_province")
    if pin_code:
        suggested_fields.append("pin_code")
    if grounded_resources:
        suggested_fields.append("required_resources")
    if deadline_text:
        suggested_fields.append("timeframe_label")

    dedup_missing = list(dict.fromkeys(missing_info))
    dedup_ambiguities = list(dict.fromkeys(ambiguities))
    dedup_warnings = list(dict.fromkeys(warnings))
    all_redacted = list(dict.fromkeys([*redacted_kinds, *ai_response.redacted_fields]))
    external_ai_used = not is_mock_provider

    provenance: dict[str, Any] = {
        "task_id": TaskIdentifier.NEED_INTAKE_EXTRACTION.value,
        "schema_version": NEED_INTAKE_SCHEMA_VERSION,
        "mode": "gateway_ai_need_intake",
        "external_ai_used": external_ai_used,
        "is_mock": is_mock_provider,
        "ai_availability_state": "ai_generated",
        "gateway_request_id": ai_response.request_id,
        "provider_id": ai_response.provider_id.value
        if ai_response.provider_id
        else None,
        "model_id": ai_response.model_id,
        "fallback_used": bool(ai_response.fallback_used),
        "latency_ms": ai_response.usage.latency_ms,
        "source_text_sha256": text_hash,
        "pii_excluded": True,
        "requires_human_review": True,
        "auto_submitted": False,
        "suggested_fields": suggested_fields,
        "missing_information": dedup_missing[:20],
        "ambiguities": dedup_ambiguities[:20],
        "validation_warnings": dedup_warnings[:20],
        "subcategory": clean_subcat,
        "beneficiary_description": clean_beneficiary,
        "supporting_information": clean_supporting,
        "generated_at": _utcnow().isoformat(),
    }

    return NeedIntakeAiExtractResponse(
        success=True,
        ai_availability_state="ai_generated",
        external_ai_used=external_ai_used,
        human_review_required=True,
        provider_id=ai_response.provider_id.value if ai_response.provider_id else None,
        model_id=ai_response.model_id,
        gateway_request_id=ai_response.request_id,
        error_category=None,
        error_message=None,
        title=clean_title,
        category=resolved_category,
        subcategory=clean_subcat,
        description=clean_desc,
        required_resources=grounded_resources,
        address_line=address_line,
        locality=locality,
        city=city,
        district=district,
        state_province=state_province,
        pin_code=pin_code,
        country_code=country_code,
        urgency=resolved_urgency,
        requested_deadline_text=deadline_text,
        target_date=target_date_val,
        beneficiary_description=clean_beneficiary,
        supporting_information=clean_supporting,
        missing_information=dedup_missing,
        ambiguities=dedup_ambiguities,
        validation_warnings=dedup_warnings,
        suggested_fields=suggested_fields,
        redacted_fields=all_redacted,
        ai_provenance=provenance,
    )
