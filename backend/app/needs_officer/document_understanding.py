"""Phase 6 NGO Document & Field-Report Understanding Service.

Core UniteCare Rules:
- Original source reports, attachments, and human review history are strictly preserved;
  AI NEVER overwrites authoritative source fields or merges submissions.
- All AI processing routes exclusively through `UnifiedAIGateway` using the dedicated
  registered tasks (`TaskIdentifier.FIELD_REPORT_UNDERSTANDING` and
  `TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING`), reusing `intake.py` for deterministic
  text/PDF/local-OCR/gateway-OCR extraction without fabricating missing OCR text.
- Strict privacy minimization runs BEFORE any external gateway invocation; restricted
  identity or confidential medical content blocks external AI cleanly.
- Human edits (`domain_verification_data.ai_field_decisions`) are NEVER silently
  overwritten during regeneration.
- Stale extractions are detected both proactively on source/attachment mutations and
  live on read, and are NEVER passed as current evidence into Phase 5 drafting.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    DocumentUnderstandingState,
    EvidenceStrength,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    DocumentUnderstandingInput,
    DocumentUnderstandingOutput,
    FieldReportUnderstandingInput,
    FieldReportUnderstandingOutput,
)
from app.core.config import Settings, get_settings
from app.needs.enums import NeedCategory, NeedUrgency
from app.needs_officer.draft_assistance import (
    _ISO_DATE_RE,
    _NUMBER_RE,
    _draft_source_fingerprint_payload,
    _map_error_to_availability_state,
)
from app.needs_officer.intake import extract_intake_fields
from app.needs_officer.matching_verification import (
    _PRIVACY_RESTRICTED_MARKERS_RE,
    _contains_privacy_restricted_content,
    _ensure_utc,
    _utcnow,
)
from app.needs_officer.models import FieldSubmission, FieldSubmissionAttachment

logger = logging.getLogger("unitecare.needs_officer.document_understanding")

DOCUMENT_UNDERSTANDING_SCHEMA_VERSION = "phase6.v1"
PHASE6_META_KEY = "_phase6_meta"

_RESTRICTED_ATTACHMENT_FILENAME_RE = re.compile(
    r"(?:aadhaar|aadhar|passport|pan[_-]?card|gov[_-]?id|voter[_-]?id|identity[_-]?doc|medical[_-]?record|hiv)",
    re.IGNORECASE,
)

_UNDERSTANDING_LABELS: dict[DocumentUnderstandingState, str] = {
    DocumentUnderstandingState.UNDERSTOOD_FOR_HUMAN_REVIEW: (
        "Extracted for Human Review (Not Verified or Approved)"
    ),
    DocumentUnderstandingState.NEEDS_CLARIFICATION: (
        "Needs Clarification — Missing or Uncertain Details"
    ),
    DocumentUnderstandingState.CONFLICTING_INFORMATION: (
        "Conflicting Statements Detected — Officer Review Required"
    ),
    DocumentUnderstandingState.INSUFFICIENT_OR_UNREADABLE: (
        "Insufficient or Unreadable Source — Manual Review Required"
    ),
    DocumentUnderstandingState.OCR_UNAVAILABLE: (
        "OCR Unavailable — Original Document Preserved for Manual Review"
    ),
    DocumentUnderstandingState.PRIVACY_BLOCKED: (
        "Privacy-Restricted Source — External AI Blocked (Manual Review Only)"
    ),
    DocumentUnderstandingState.AI_UNAVAILABLE: (
        "AI Understanding Unavailable — Original Source Preserved"
    ),
    DocumentUnderstandingState.STALE_EXTRACTION: (
        "Stale Extraction — Source Report or Attachment Changed"
    ),
    DocumentUnderstandingState.HUMAN_REVIEWED: (
        "Human Officer Reviewed Extracted Suggestions"
    ),
}


def get_understanding_state_label(
    state: DocumentUnderstandingState | str | None,
) -> str:
    if state is None:
        return "Not Analyzed — Manual Review Available"
    try:
        enum_val = (
            state
            if isinstance(state, DocumentUnderstandingState)
            else DocumentUnderstandingState(str(state))
        )
        return _UNDERSTANDING_LABELS[enum_val]
    except ValueError:
        return "AI Suggestion — Officer Review Required"


def compute_submission_understanding_fingerprint(
    sub: FieldSubmission,
    attachments: list[FieldSubmissionAttachment] | None = None,
) -> str:
    """Compute canonical SHA-256 prefix over source submission fields and attachment metadata."""
    att_entries = [
        {
            "id": str(att.id),
            "checksum_sha256": att.checksum_sha256,
            "attachment_kind": att.attachment_kind,
            "file_name": (att.file_name or "").strip().lower(),
            "mime_type": (att.mime_type or "").strip().lower(),
            "caption": (att.caption or "").strip(),
        }
        for att in sorted(attachments or [], key=lambda item: str(item.id))
    ]
    payload = {
        "v": DOCUMENT_UNDERSTANDING_SCHEMA_VERSION,
        "submission": _draft_source_fingerprint_payload(sub),
        "attachments": att_entries,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def _get_phase6_meta(
    ai_extraction_result: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(ai_extraction_result, dict):
        return None
    meta = ai_extraction_result.get(PHASE6_META_KEY)
    return meta if isinstance(meta, dict) else None


def is_submission_understanding_stale(
    ai_extraction_result: dict[str, Any] | None,
    sub: FieldSubmission,
    attachments: list[FieldSubmissionAttachment] | None = None,
    *,
    now_utc: datetime | None = None,
    ttl_hours: int = 168,
) -> tuple[bool, str | None]:
    """Return (is_stale, reason) if source report/attachments changed or extraction TTL expired."""
    meta = _get_phase6_meta(ai_extraction_result)
    if not meta:
        return False, None

    if meta.get("stale") is True:
        return True, str(meta.get("stale_reason") or "source_or_attachment_changed")

    stored_fp = meta.get("source_context_fingerprint")
    if stored_fp:
        current_fp = compute_submission_understanding_fingerprint(sub, attachments)
        if str(stored_fp) != current_fp:
            return True, "source_or_attachment_changed"

    gen_raw = meta.get("generated_at")
    if isinstance(gen_raw, str) and gen_raw.strip():
        try:
            gen_dt = _ensure_utc(datetime.fromisoformat(gen_raw))
        except ValueError:
            gen_dt = None
        if gen_dt is not None:
            now = _ensure_utc(now_utc) or _utcnow()
            if now - gen_dt > timedelta(hours=max(1, ttl_hours)):
                return True, "extraction_ttl_expired"

    return False, None


def _is_restricted_attachment(att: FieldSubmissionAttachment) -> bool:
    combined = f"{att.file_name or ''} {att.caption or ''} {att.attachment_kind or ''}"
    return bool(_RESTRICTED_ATTACHMENT_FILENAME_RE.search(combined))


def extract_attachment_text_via_intake(
    raw_bytes: bytes,
    *,
    file_name: str,
    mime_type: str,
    settings: Settings,
    user_ai_assist_enabled: bool,
    db: Session | None = None,
    gateway: UnifiedAIGateway | None = None,
) -> tuple[str | None, str, list[str], dict[str, Any] | None]:
    """Reuse existing `intake.py` text/PDF/local-OCR/gateway-OCR extraction without fabricating text."""
    if not raw_bytes:
        return (
            None,
            "empty_document",
            ["Attached document is empty; preserved as-is for manual review."],
            None,
        )

    clean_mime = (mime_type or "").lower().split(";")[0].strip()
    is_supported = (
        clean_mime == "text/plain"
        or clean_mime == "application/pdf"
        or clean_mime.startswith("image/")
        or file_name.lower().endswith((".txt", ".pdf", ".png", ".jpg", ".jpeg"))
    )
    if not is_supported:
        return (
            None,
            "unsupported_media",
            [
                f"Attachment format '{clean_mime or file_name}' does not support automatic text extraction; original file preserved."
            ],
            None,
        )

    b64 = base64.b64encode(raw_bytes).decode("ascii")
    intake_res = extract_intake_fields(
        file_name=file_name,
        mime_type=mime_type,
        file_content_base64=b64,
        settings=settings,
        user_ai_assist_enabled=user_ai_assist_enabled,
        data_classification=DataClassification.MINIMIZED_NON_PII,
        db=db,
        gateway=gateway,
    )
    text_out = str(intake_res.get("extracted_text") or "").strip()
    prov = intake_res.get("intake_provenance") or {}
    mode = str(prov.get("extraction_mode") or "")
    warnings = list(intake_res.get("warnings") or [])

    if not text_out:
        status = (
            "ocr_unavailable"
            if (clean_mime.startswith("image/") or clean_mime == "application/pdf")
            else "empty_document"
        )
        return None, status, warnings, prov

    if mode == "pdf_text_extractor":
        return text_out, "pdf_text_extracted", warnings, prov
    if mode == "local_tesseract_ocr":
        return text_out, "local_tesseract_ocr", warnings, prov
    if "ocr" in mode:
        return text_out, "gateway_ocr", warnings, prov
    return text_out, "text_extracted", warnings, prov


def build_privacy_safe_understanding_input(
    sub: FieldSubmission,
    attachments: list[FieldSubmissionAttachment],
    *,
    document_kind: str = "field_report",
    document_text: str | None = None,
    ocr_status: str | None = None,
    language_hint: str = "en",
    settings: Settings | None = None,
) -> tuple[
    FieldReportUnderstandingInput | DocumentUnderstandingInput | None, list[str]
]:
    """Build strictly privacy-minimized input for Phase 6 understanding tasks (zero PII)."""
    cfg = settings or get_settings()

    # 1. Privacy restriction checks BEFORE any external AI call
    if _contains_privacy_restricted_content(sub):
        return None, ["privacy_restricted_source"]
    if document_text and _PRIVACY_RESTRICTED_MARKERS_RE.search(document_text):
        return None, ["privacy_restricted_document_text"]
    if any(_is_restricted_attachment(att) for att in attachments):
        return None, ["privacy_restricted_attachment"]

    # 2. Assemble minimized non-PII operational text (strictly excludes beneficiary contacts,
    #    exact private address_line, beneficiary_family_info, and internal review_notes)
    clean_title, _ = redact_pii_and_secrets((sub.title or "").strip())
    clean_desc, _ = redact_pii_and_secrets((sub.description or "").strip())
    clean_feedback, _ = redact_pii_and_secrets((sub.additional_feedback or "").strip())
    clean_doc_text, _ = redact_pii_and_secrets((document_text or "").strip())

    loc_parts = [
        p.strip()
        for p in (
            sub.locality,
            sub.city,
            sub.district,
            sub.state_province,
            sub.pin_code,
        )
        if p and p.strip()
    ]
    loc_line = f"General locality: {', '.join(loc_parts)}" if loc_parts else ""

    text_blocks = [
        f"Title: {clean_title}" if clean_title else "",
        f"Report: {clean_desc}" if clean_desc else "",
        f"Additional observation: {clean_feedback}" if clean_feedback else "",
        loc_line,
        f"Document text ({ocr_status or 'extracted'}): {clean_doc_text}"
        if clean_doc_text
        else "",
    ]
    combined = "\n".join(b for b in text_blocks if b).strip()
    max_chars = max(1000, cfg.ai_document_understanding_max_source_chars)
    combined = combined[:max_chars]

    if len(combined) < 10:
        return None, ["empty_or_unreadable_source"]

    att_refs = [
        f"att-{str(att.id)[:8]} ({att.attachment_kind})" for att in attachments[:10]
    ]
    fingerprint = compute_submission_understanding_fingerprint(sub, attachments)
    source_ref = f"sub-{str(sub.id)[:8]}"

    if document_kind == "ngo_document":
        return (
            DocumentUnderstandingInput(
                document_kind="ngo_supporting_document",
                extracted_text=combined,
                language_hint=language_hint,
                source_reference_id=source_ref,
                source_context_fingerprint=fingerprint,
                attachment_references=att_refs,
                ocr_status=ocr_status,
            ),
            [],
        )

    deterministic_fields = {
        "title": clean_title[:200],
        "description": clean_desc[:1000],
        "category": sub.category,
        "urgency": sub.urgency,
        "locality": (sub.locality or "").strip() or None,
        "city": (sub.city or "").strip() or None,
        "affected_families_count": sub.affected_families_count,
        "affected_people_count": sub.affected_people_count,
    }
    return (
        FieldReportUnderstandingInput(
            report_reference_id=source_ref,
            notes_text=combined,
            language_hint=language_hint,
            document_type="field_report",
            source_context_fingerprint=fingerprint,
            attachment_references=att_refs,
            deterministic_fields=deterministic_fields,
            ocr_status=ocr_status,
        ),
        [],
    )


def _collect_source_numbers(
    sub: FieldSubmission,
    document_text: str | None = None,
) -> set[float]:
    supported: set[float] = set()
    if sub.affected_families_count is not None:
        supported.add(float(sub.affected_families_count))
    if sub.affected_people_count is not None:
        supported.add(float(sub.affected_people_count))
    for raw in (
        sub.title or "",
        sub.description or "",
        sub.additional_feedback or "",
        document_text or "",
    ):
        for m in _NUMBER_RE.findall(raw):
            try:
                supported.add(float(m))
            except ValueError:
                pass
    return supported


def _collect_source_location_tokens(
    sub: FieldSubmission,
    document_text: str | None = None,
) -> set[str]:
    tokens: set[str] = set()
    for raw in (
        sub.locality or "",
        sub.city or "",
        sub.district or "",
        sub.state_province or "",
        sub.pin_code or "",
        sub.ward_or_gp or "",
        sub.landmark or "",
        document_text or "",
    ):
        for tok in re.findall(r"[a-z0-9]+", raw.lower()):
            if len(tok) >= 3:
                tokens.add(tok)
    return tokens


def _collect_source_dates(
    sub: FieldSubmission,
    document_text: str | None = None,
) -> set[str]:
    dates: set[str] = set()
    ts = _ensure_utc(sub.submitted_at)
    if ts is not None:
        dates.add(ts.strftime("%Y-%m-%d"))
    for raw in (
        sub.title or "",
        sub.description or "",
        sub.additional_feedback or "",
        document_text or "",
    ):
        dates.update(_ISO_DATE_RE.findall(raw))
    return dates


def _build_deterministic_missing_fields(sub: FieldSubmission) -> list[str]:
    missing: list[str] = []
    if not (sub.locality or "").strip():
        missing.append("general_locality")
    if not (sub.pin_code or "").strip():
        missing.append("pin_code")
    if sub.affected_families_count is None and sub.affected_people_count is None:
        missing.append("affected_beneficiary_or_resource_quantity")
    if not sub.category or sub.category == NeedCategory.OTHER.value:
        missing.append("specific_resource_category")
    return missing


@dataclass(slots=True)
class DocumentUnderstandingResult:
    """Normalized Phase 6 understanding result stored on `FieldSubmission.ai_extraction_result`."""

    understanding_state: DocumentUnderstandingState
    understanding_label: str
    ai_availability_state: str
    external_ai_used: bool
    extracted_payload: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def understand_field_submission(
    session: Session,
    sub: FieldSubmission,
    attachments: list[FieldSubmissionAttachment],
    *,
    document_kind: str = "field_report",
    attachment_bytes: bytes | None = None,
    attachment_meta: FieldSubmissionAttachment | None = None,
    language_hint: str = "en",
    user_ai_assist_enabled: bool = True,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    correlation_id: str | None = None,
) -> DocumentUnderstandingResult:
    """Execute Phase 6 document/field-report understanding strictly via UnifiedAIGateway.

    Guarantees:
    - Never modifies authoritative source fields on `sub`.
    - Never overwrites human `ai_field_decisions` on regeneration.
    - Blocks privacy-restricted content BEFORE external calls.
    - Preserves original document & honest unavailable state when OCR/AI fails or is disabled.
    """
    cfg = settings or get_settings()
    now = _utcnow()
    expires_at = now + timedelta(hours=max(1, cfg.ai_document_understanding_ttl_hours))
    fingerprint = compute_submission_understanding_fingerprint(sub, attachments)
    task_id = (
        TaskIdentifier.NGO_DOCUMENT_UNDERSTANDING.value
        if document_kind == "ngo_document"
        else TaskIdentifier.FIELD_REPORT_UNDERSTANDING.value
    )
    existing_meta = _get_phase6_meta(sub.ai_extraction_result)
    previous_runs = int((existing_meta or {}).get("generation_count") or 0)

    def _persist_unavailable(
        *,
        state: DocumentUnderstandingState,
        availability_state: str,
        error_category: str | None,
        warnings: list[str],
        ocr_status: str | None = None,
    ) -> DocumentUnderstandingResult:
        det_missing = _build_deterministic_missing_fields(sub)
        meta: dict[str, Any] = {
            "task_id": task_id,
            "schema_version": DOCUMENT_UNDERSTANDING_SCHEMA_VERSION,
            "understanding_state": state.value,
            "understanding_label": get_understanding_state_label(state),
            "ai_availability_state": availability_state,
            "external_ai_used": False,
            "human_review_required": True,
            "source_context_fingerprint": fingerprint,
            "generated_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "error_category": error_category,
            "ocr_status": ocr_status,
            "is_mock": False,
            "stale": False,
            "generation_count": previous_runs + 1,
            "previous_generated_at": (existing_meta or {}).get("generated_at"),
            "missing_fields": det_missing,
            "conflicting_statements": [],
            "ambiguities": [],
            "warnings": warnings,
        }
        # Preserve previous human-reviewed extracted fields if present, updating only _phase6_meta
        payload: dict[str, Any] = (
            dict(sub.ai_extraction_result)
            if isinstance(sub.ai_extraction_result, dict)
            else {
                "summary": "Automatic AI understanding did not run; review the original source submission manually.",
                "missing_fields": det_missing,
                "warnings": warnings,
            }
        )
        payload[PHASE6_META_KEY] = meta
        sub.ai_extraction_result = payload
        session.flush()
        return DocumentUnderstandingResult(
            understanding_state=state,
            understanding_label=get_understanding_state_label(state),
            ai_availability_state=availability_state,
            external_ai_used=False,
            extracted_payload=payload,
            provenance=meta,
            warnings=warnings,
        )

    # 1. Optional attachment text extraction via existing intake.py (never fabricates OCR)
    document_text: str | None = None
    ocr_status: str | None = None
    ocr_warnings: list[str] = []
    if attachment_meta is not None:
        if _is_restricted_attachment(attachment_meta):
            return _persist_unavailable(
                state=DocumentUnderstandingState.PRIVACY_BLOCKED,
                availability_state="privacy_blocked",
                error_category=AIErrorCategory.PRIVACY_POLICY_BLOCKED.value,
                warnings=[
                    "Selected attachment appears to contain restricted identity or confidential medical information; external AI was blocked. Review manually."
                ],
                ocr_status="privacy_blocked",
            )
        if attachment_bytes is not None:
            document_text, ocr_status, ocr_warnings, _ = (
                extract_attachment_text_via_intake(
                    attachment_bytes,
                    file_name=attachment_meta.file_name,
                    mime_type=attachment_meta.mime_type,
                    settings=cfg,
                    user_ai_assist_enabled=user_ai_assist_enabled,
                    db=session,
                    gateway=gateway,
                )
            )
            if ocr_status == "ocr_unavailable" and (
                document_kind == "ngo_document"
                or len((sub.description or "").strip()) < 10
            ):
                return _persist_unavailable(
                    state=DocumentUnderstandingState.OCR_UNAVAILABLE,
                    availability_state="ocr_unavailable",
                    error_category="ocr_unavailable",
                    warnings=ocr_warnings
                    or [
                        "OCR is unavailable for the attached scan; original document preserved for manual officer review."
                    ],
                    ocr_status=ocr_status,
                )
            if ocr_status == "empty_document" and (
                document_kind == "ngo_document"
                or len((sub.description or "").strip()) < 10
            ):
                return _persist_unavailable(
                    state=DocumentUnderstandingState.INSUFFICIENT_OR_UNREADABLE,
                    availability_state="empty_document",
                    error_category="empty_document",
                    warnings=ocr_warnings
                    or [
                        "Attached document is empty or unreadable; original document preserved for manual officer review."
                    ],
                    ocr_status=ocr_status,
                )

    # 2. Privacy minimization & restricted-source check BEFORE checking gateway
    understanding_input, input_blocks = build_privacy_safe_understanding_input(
        sub,
        attachments,
        document_kind=document_kind,
        document_text=document_text,
        ocr_status=ocr_status,
        language_hint=language_hint,
        settings=cfg,
    )
    if understanding_input is None:
        if "empty_or_unreadable_source" in input_blocks:
            return _persist_unavailable(
                state=DocumentUnderstandingState.INSUFFICIENT_OR_UNREADABLE,
                availability_state="empty_document",
                error_category="empty_or_unreadable_source",
                warnings=[
                    "Source report contains insufficient readable text for extraction; review manually."
                ],
                ocr_status=ocr_status or "empty_document",
            )
        return _persist_unavailable(
            state=DocumentUnderstandingState.PRIVACY_BLOCKED,
            availability_state="privacy_blocked",
            error_category=AIErrorCategory.PRIVACY_POLICY_BLOCKED.value,
            warnings=[
                "Source submission or attachment contains privacy-restricted identity or confidential medical markers; external AI was blocked. Review manually."
            ],
            ocr_status=ocr_status,
        )

    # 3. Phase 6 feature flags (strictly disabled by default)
    if not (cfg.ai_enabled and cfg.ai_ngo_document_field_report_understanding_enabled):
        return _persist_unavailable(
            state=DocumentUnderstandingState.AI_UNAVAILABLE,
            availability_state="ai_disabled",
            error_category=AIErrorCategory.AI_DISABLED.value,
            warnings=[
                *ocr_warnings,
                "AI document and field-report understanding is disabled by configuration; original source preserved for manual review.",
            ],
            ocr_status=ocr_status,
        )

    # 4. Canonical backend user AI preference enforcement
    if not user_ai_assist_enabled:
        return _persist_unavailable(
            state=DocumentUnderstandingState.AI_UNAVAILABLE,
            availability_state="user_preference_disabled",
            error_category=AIErrorCategory.USER_PREFERENCE_DISABLED.value,
            warnings=[
                "Your account AI assistance preference is OFF; original source preserved for manual review."
            ],
            ocr_status=ocr_status,
        )

    # 5. Regeneration frequency cooldown guard
    if (
        existing_meta
        and cfg.ai_document_understanding_regeneration_cooldown_seconds > 0
        and isinstance(existing_meta.get("generated_at"), str)
    ):
        try:
            prev_dt = _ensure_utc(datetime.fromisoformat(existing_meta["generated_at"]))
        except ValueError:
            prev_dt = None
        if prev_dt is not None:
            elapsed = (now - prev_dt).total_seconds()
            if (
                0
                <= elapsed
                < cfg.ai_document_understanding_regeneration_cooldown_seconds
            ):
                wait_s = (
                    int(
                        cfg.ai_document_understanding_regeneration_cooldown_seconds
                        - elapsed
                    )
                    + 1
                )
                return _persist_unavailable(
                    state=DocumentUnderstandingState.AI_UNAVAILABLE,
                    availability_state="cooldown_active",
                    error_category=AIErrorCategory.RATE_LIMITED.value,
                    warnings=[
                        f"Understanding regeneration cooldown active ({wait_s}s remaining); previous review state preserved."
                    ],
                    ocr_status=ocr_status,
                )

    # 6. Execute task-specific call through UnifiedAIGateway
    gw = gateway or resolve_ai_gateway(db=session, settings=cfg)
    ai_request = AIRequest(
        task_id=task_id,
        payload=understanding_input.model_dump(mode="json"),
        data_classification=DataClassification.MINIMIZED_NON_PII,
        correlation_id=correlation_id or f"doc-understand-{str(sub.id)[:8]}",
        user_ai_assist_enabled=user_ai_assist_enabled,
        organization_id=sub.organization_id,
    )
    ai_response = gw.execute(ai_request)

    is_mock_provider = bool(
        ai_response.provider_id == AIProviderId.MOCK
        or ai_response.provenance.get("is_mock")
    )
    if is_mock_provider and (cfg.is_production or cfg.is_staging):
        return _persist_unavailable(
            state=DocumentUnderstandingState.AI_UNAVAILABLE,
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.MOCK_FORBIDDEN_IN_PRODUCTION.value,
            warnings=[
                "Mock provider output is prohibited in staging/production; review source manually."
            ],
            ocr_status=ocr_status,
        )

    if not ai_response.success or not isinstance(ai_response.structured_output, dict):
        avail = _map_error_to_availability_state(ai_response.error_category)
        err_cat = (
            ai_response.error_category.value
            if ai_response.error_category
            else AIErrorCategory.TRANSIENT_ERROR.value
        )
        return _persist_unavailable(
            state=DocumentUnderstandingState.AI_UNAVAILABLE,
            availability_state=avail,
            error_category=err_cat,
            warnings=[
                *ocr_warnings,
                f"External AI understanding unavailable ({err_cat}); original source preserved for manual review.",
            ],
            ocr_status=ocr_status,
        )

    # 7. Strict Pydantic validation & authority-claim guard
    try:
        if document_kind == "ngo_document":
            parsed_doc = DocumentUnderstandingOutput.model_validate(
                ai_response.structured_output
            )
            if (
                parsed_doc.human_review_required is not True
                or parsed_doc.has_prohibited_authority_claims()
            ):
                return _persist_unavailable(
                    state=DocumentUnderstandingState.AI_UNAVAILABLE,
                    availability_state="ai_unavailable",
                    error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR.value,
                    warnings=[
                        "AI output contained prohibited verification/approval claims or attempted to bypass human review; rejected."
                    ],
                    ocr_status=ocr_status,
                )
            extracted_fields, meta_lists, evidence_strength = _ground_ngo_doc_output(
                parsed_doc,
                sub=sub,
                ocr_warnings=ocr_warnings,
            )
        else:
            parsed_rep = FieldReportUnderstandingOutput.model_validate(
                ai_response.structured_output
            )
            if (
                parsed_rep.human_review_required is not True
                or parsed_rep.has_prohibited_authority_claims()
            ):
                return _persist_unavailable(
                    state=DocumentUnderstandingState.AI_UNAVAILABLE,
                    availability_state="ai_unavailable",
                    error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR.value,
                    warnings=[
                        "AI output contained prohibited verification/approval claims or attempted to bypass human review; rejected."
                    ],
                    ocr_status=ocr_status,
                )
            extracted_fields, meta_lists, evidence_strength = (
                _ground_field_report_output(
                    parsed_rep,
                    sub=sub,
                    document_text=document_text,
                    ocr_warnings=ocr_warnings,
                )
            )
    except ValidationError:
        return _persist_unavailable(
            state=DocumentUnderstandingState.AI_UNAVAILABLE,
            availability_state="ai_unavailable",
            error_category=AIErrorCategory.OUTPUT_VALIDATION_ERROR.value,
            warnings=[
                "AI output failed strict structured schema validation; original source preserved."
            ],
            ocr_status=ocr_status,
        )

    # 8. Compute authoritative server-side DocumentUnderstandingState
    conflicts = meta_lists["conflicting_statements"]
    missing_fields = meta_lists["missing_fields"]
    ambiguities = meta_lists["ambiguities"]
    uncertain_fields = meta_lists["uncertain_fields"]
    warnings = meta_lists["warnings"]

    if conflicts:
        state = DocumentUnderstandingState.CONFLICTING_INFORMATION
    elif evidence_strength == EvidenceStrength.INSUFFICIENT.value:
        state = DocumentUnderstandingState.INSUFFICIENT_OR_UNREADABLE
    elif missing_fields or ambiguities or uncertain_fields:
        state = DocumentUnderstandingState.NEEDS_CLARIFICATION
    else:
        state = DocumentUnderstandingState.UNDERSTOOD_FOR_HUMAN_REVIEW

    meta: dict[str, Any] = {
        "task_id": task_id,
        "schema_version": DOCUMENT_UNDERSTANDING_SCHEMA_VERSION,
        "understanding_state": state.value,
        "understanding_label": get_understanding_state_label(state),
        "ai_availability_state": "ai_generated",
        "external_ai_used": True,
        "human_review_required": True,
        "gateway_request_id": ai_response.request_id,
        "provider_id": (
            ai_response.provider_id.value if ai_response.provider_id else None
        ),
        "model_id": ai_response.model_id,
        "is_mock": is_mock_provider,
        "fallback_used": bool(ai_response.fallback_used),
        "latency_ms": ai_response.usage.latency_ms,
        "source_context_fingerprint": fingerprint,
        "generated_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "ocr_status": ocr_status,
        "evidence_strength": evidence_strength,
        "evidence_references": meta_lists["evidence_references"],
        "missing_fields": missing_fields,
        "uncertain_fields": uncertain_fields,
        "ambiguities": ambiguities,
        "conflicting_statements": conflicts,
        "warnings": warnings,
        "stale": False,
        "generation_count": previous_runs + 1,
        "previous_generated_at": (existing_meta or {}).get("generated_at"),
    }

    stored_payload = {
        **extracted_fields,
        PHASE6_META_KEY: meta,
    }
    sub.ai_extraction_result = stored_payload
    session.flush()

    return DocumentUnderstandingResult(
        understanding_state=state,
        understanding_label=get_understanding_state_label(state),
        ai_availability_state="ai_generated",
        external_ai_used=True,
        extracted_payload=stored_payload,
        provenance=meta,
        warnings=warnings,
    )


def _ground_ngo_doc_output(
    parsed: DocumentUnderstandingOutput,
    *,
    sub: FieldSubmission,
    ocr_warnings: list[str],
) -> tuple[dict[str, Any], dict[str, list[str]], str | None]:
    clean_summary, _ = redact_pii_and_secrets(parsed.summary.strip())
    detected: dict[str, str] = {}
    for k, v in parsed.detected_fields.items():
        clean_v, _ = redact_pii_and_secrets(str(v).strip())
        detected[str(k)[:80]] = clean_v[:300]

    extracted: dict[str, Any] = {
        "document_type": "ngo_document",
        "summary": clean_summary[:2000],
        **{f"doc_{k}": v for k, v in detected.items()},
    }
    meta_lists = {
        "missing_fields": list(dict.fromkeys(parsed.missing_fields)),
        "uncertain_fields": list(dict.fromkeys(parsed.uncertain_fields)),
        "ambiguities": list(dict.fromkeys(parsed.ambiguities)),
        "conflicting_statements": list(dict.fromkeys(parsed.conflicting_statements)),
        "evidence_references": list(dict.fromkeys(parsed.evidence_references))
        or [f"sub-{str(sub.id)[:8]}"],
        "warnings": list(dict.fromkeys([*ocr_warnings, *parsed.warnings])),
    }
    strength = parsed.evidence_strength.value if parsed.evidence_strength else None
    return extracted, meta_lists, strength


def _ground_field_report_output(
    parsed: FieldReportUnderstandingOutput,
    *,
    sub: FieldSubmission,
    document_text: str | None,
    ocr_warnings: list[str],
) -> tuple[dict[str, Any], dict[str, list[str]], str | None]:
    guard_warnings: list[str] = []
    missing_fields = list(
        dict.fromkeys(
            [*_build_deterministic_missing_fields(sub), *parsed.missing_fields]
        )
    )
    ambiguities = list(dict.fromkeys(parsed.ambiguities))
    conflicts = list(dict.fromkeys(parsed.conflicting_statements))
    uncertain = list(dict.fromkeys(parsed.uncertain_fields))

    # Resource quantity grounding check
    supported_numbers = _collect_source_numbers(sub, document_text)
    grounded_resources: list[dict[str, Any]] = []
    for item in parsed.extracted_resources:
        clean_name, _ = redact_pii_and_secrets(item.name.strip())
        if item.quantity is None:
            missing_fields.append(f"quantity_for_{clean_name[:40]}")
            continue
        if float(item.quantity) not in supported_numbers:
            guard_warnings.append(
                f"Stripped unsupported AI quantity ({item.quantity} {item.unit or 'units'} for '{clean_name[:50]}') not found in source report."
            )
            missing_fields.append("resource_quantities")
            continue
        grounded_resources.append(
            {
                "name": clean_name[:160],
                "quantity": float(item.quantity),
                "unit": (item.unit or "units").strip()[:48],
                "evidence_backed": True,
            }
        )

    # Locality grounding check
    grounded_locality: str | None = None
    if parsed.general_locality and parsed.general_locality.strip():
        supported_loc = _collect_source_location_tokens(sub, document_text)
        cand_tokens = [
            tok
            for tok in re.findall(r"[a-z0-9]+", parsed.general_locality.lower())
            if len(tok) >= 3
        ]
        if cand_tokens and any(tok in supported_loc for tok in cand_tokens):
            grounded_locality = redact_pii_and_secrets(parsed.general_locality.strip())[
                0
            ][:200]
        else:
            guard_warnings.append(
                "Removed ungrounded AI locality not present in source report."
            )
            ambiguities.append("Ungrounded locality mention removed")

    # Date grounding check
    grounded_time_window: str | None = None
    if parsed.relevant_time_window and parsed.relevant_time_window.strip():
        supported_dates = _collect_source_dates(sub, document_text)
        ai_dates = _ISO_DATE_RE.findall(parsed.relevant_time_window)
        if ai_dates and any(d not in supported_dates for d in ai_dates):
            guard_warnings.append(
                "Cleared AI-invented date not present in source submission."
            )
            ambiguities.append("Ambiguous or unsupported date in time window")
        else:
            grounded_time_window = redact_pii_and_secrets(
                parsed.relevant_time_window.strip()
            )[0][:160]

    # Validate category / urgency enums safely
    valid_cat: str | None = None
    if parsed.suggested_category:
        try:
            valid_cat = NeedCategory(parsed.suggested_category.strip().lower()).value
        except ValueError:
            valid_cat = None

    valid_urg: str | None = None
    if parsed.suggested_urgency:
        try:
            valid_urg = NeedUrgency(parsed.suggested_urgency.strip().lower()).value
        except ValueError:
            valid_urg = None

    clean_title, _ = redact_pii_and_secrets((parsed.suggested_title or "").strip())
    clean_summary, _ = redact_pii_and_secrets(parsed.summary.strip())
    clean_incident, _ = redact_pii_and_secrets(
        (parsed.incident_description or "").strip()
    )

    extracted: dict[str, Any] = {
        "document_type": parsed.document_type or "field_report",
        "summary": clean_summary[:2500],
    }
    if clean_title:
        extracted["suggested_title"] = clean_title[:200]
    if clean_incident:
        extracted["incident_description"] = clean_incident[:2000]
    if valid_cat:
        extracted["suggested_category"] = valid_cat
    if valid_urg:
        extracted["suggested_urgency"] = valid_urg
    if grounded_locality:
        extracted["general_locality"] = grounded_locality
    if grounded_time_window:
        extracted["relevant_time_window"] = grounded_time_window
    if grounded_resources:
        extracted["extracted_resources"] = grounded_resources
    if parsed.observed_conditions:
        extracted["observed_conditions"] = [
            redact_pii_and_secrets(c)[0][:200] for c in parsed.observed_conditions[:8]
        ]

    meta_lists = {
        "missing_fields": list(dict.fromkeys(missing_fields)),
        "uncertain_fields": list(dict.fromkeys(uncertain)),
        "ambiguities": list(dict.fromkeys(ambiguities)),
        "conflicting_statements": list(dict.fromkeys(conflicts)),
        "evidence_references": list(dict.fromkeys(parsed.evidence_references))
        or [f"sub-{str(sub.id)[:8]}"],
        "warnings": list(
            dict.fromkeys([*ocr_warnings, *parsed.warnings, *guard_warnings])
        ),
    }
    strength = parsed.evidence_strength.value if parsed.evidence_strength else None
    return extracted, meta_lists, strength


def evaluate_submission_understanding_status(
    sub: FieldSubmission,
    attachments: list[FieldSubmissionAttachment],
    *,
    settings: Settings | None = None,
    now_utc: datetime | None = None,
) -> tuple[str | None, bool, str | None, dict[str, Any] | None]:
    """Compute live `(understanding_state, is_stale, stale_reason, sanitized_provenance)`."""
    cfg = settings or get_settings()
    meta = _get_phase6_meta(sub.ai_extraction_result)
    if not meta:
        return None, False, None, None

    stale, stale_reason = is_submission_understanding_stale(
        sub.ai_extraction_result,
        sub,
        attachments,
        now_utc=now_utc,
        ttl_hours=cfg.ai_document_understanding_ttl_hours,
    )

    safe_prov = {
        key: meta[key]
        for key in (
            "task_id",
            "schema_version",
            "understanding_state",
            "understanding_label",
            "ai_availability_state",
            "external_ai_used",
            "human_review_required",
            "provider_id",
            "model_id",
            "is_mock",
            "fallback_used",
            "generated_at",
            "expires_at",
            "error_category",
            "ocr_status",
            "evidence_strength",
            "evidence_references",
            "missing_fields",
            "uncertain_fields",
            "ambiguities",
            "conflicting_statements",
            "warnings",
            "generation_count",
        )
        if key in meta and meta[key] is not None
    }

    if stale:
        safe_prov["stale"] = True
        safe_prov["stale_reason"] = stale_reason
        return (
            DocumentUnderstandingState.STALE_EXTRACTION.value,
            True,
            stale_reason,
            safe_prov,
        )

    # Check if human officer already recorded decisions on extracted fields
    domain_raw = sub.domain_verification_data
    ai_decisions = (
        domain_raw.get("ai_field_decisions")
        if isinstance(domain_raw, dict)
        and isinstance(domain_raw.get("ai_field_decisions"), dict)
        else {}
    )
    if ai_decisions:
        safe_prov["human_reviewed_fields_count"] = len(ai_decisions)
        return (
            DocumentUnderstandingState.HUMAN_REVIEWED.value,
            False,
            None,
            safe_prov,
        )

    state = str(
        meta.get("understanding_state")
        or DocumentUnderstandingState.AI_UNAVAILABLE.value
    )
    return state, False, None, safe_prov


def invalidate_submission_understanding(
    sub: FieldSubmission,
    *,
    reason: str = "source_or_attachment_changed",
) -> bool:
    """Proactively flag `sub.ai_extraction_result` as stale when source/attachments change."""
    meta = _get_phase6_meta(sub.ai_extraction_result)
    if not meta:
        return False
    updated_result = dict(sub.ai_extraction_result or {})
    updated_meta = dict(meta)
    updated_meta["stale"] = True
    updated_meta["stale_reason"] = reason
    updated_meta["invalidated_at"] = _utcnow().isoformat()
    updated_meta["understanding_state"] = (
        DocumentUnderstandingState.STALE_EXTRACTION.value
    )
    updated_result[PHASE6_META_KEY] = updated_meta
    sub.ai_extraction_result = updated_result
    return True


def extract_reviewed_phase6_evidence_for_draft(
    subs: list[FieldSubmission],
    attachments_by_sub: dict[Any, list[FieldSubmissionAttachment]] | None = None,
    *,
    settings: Settings | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Bridge current, non-stale, human-reviewed Phase 6 extractions into Phase 5 drafting.

    Returns `(evidence_notes, extra_conflicts, extra_missing_fields)`.
    - Never consumes stale extractions.
    - Never consumes rejected AI fields.
    - Prefers human-edited `human_value` over raw AI text.
    """
    cfg = settings or get_settings()
    evidence_notes: list[str] = []
    extra_conflicts: list[str] = []
    extra_missing: list[str] = []

    for sub in subs:
        meta = _get_phase6_meta(sub.ai_extraction_result)
        if not meta or not meta.get("external_ai_used"):
            continue
        atts = (attachments_by_sub or {}).get(sub.id, [])
        stale, _ = is_submission_understanding_stale(
            sub.ai_extraction_result,
            sub,
            atts,
            ttl_hours=cfg.ai_document_understanding_ttl_hours,
        )
        if stale:
            continue

        domain_raw = sub.domain_verification_data
        decisions = (
            domain_raw.get("ai_field_decisions")
            if isinstance(domain_raw, dict)
            and isinstance(domain_raw.get("ai_field_decisions"), dict)
            else {}
        )
        # Only carry forward fields accepted or edited by an officer (skip rejected)
        reviewed_snippets: list[str] = []
        for field_key, dec in decisions.items():
            if not isinstance(dec, dict):
                continue
            status = dec.get("status")
            if status == "rejected":
                continue
            if status == "edited" and dec.get("human_value"):
                clean_val, _ = redact_pii_and_secrets(str(dec["human_value"]))
                reviewed_snippets.append(f"{field_key}={clean_val[:120]}")
            elif status == "accepted":
                raw_val = (sub.ai_extraction_result or {}).get(field_key)
                if raw_val is not None:
                    clean_val, _ = redact_pii_and_secrets(str(raw_val))
                    reviewed_snippets.append(f"{field_key}={clean_val[:120]}")

        if reviewed_snippets:
            evidence_notes.append(
                f"Officer-reviewed extraction (sub-{str(sub.id)[:8]}): "
                + "; ".join(reviewed_snippets[:5])
            )

        for c in meta.get("conflicting_statements") or []:
            extra_conflicts.append(redact_pii_and_secrets(str(c))[0][:220])
        for m in meta.get("missing_fields") or []:
            extra_missing.append(str(m)[:100])

    return (
        evidence_notes[:10],
        list(dict.fromkeys(extra_conflicts))[:8],
        list(dict.fromkeys(extra_missing))[:10],
    )
