"""Phase 8 Multilingual & Multimodal Operational Translation Service.

Core UniteCare Rules:
- Routes exclusively through `UnifiedAIGateway` (`TaskIdentifier.MULTILINGUAL_TRANSLATION`).
- Translates ONLY minimized, privacy-safe operational text (Need descriptions,
  approved field-report excerpts, and human-reviewed drafts) across English (`en`),
  Hindi (`hi`), Bengali (`bn`), and explicitly configured regional languages.
- NEVER modifies authoritative `FieldSubmission` or `CommunityNeed` text automatically.
  Original text is always preserved alongside a separate AI-assisted translation
  that requires human review (`human_review_required=True`, `auto_applied=False`).
- NEVER fabricates quantities, dates, units, or autonomous approvals. Preserves
  ASCII as well as Devanagari (`०-९`) and Bengali (`০-৯`) numerals when checking
  quantity fidelity, and warns officers explicitly when tokens diverge.
- `audio_speech_processing` remains explicitly DEFERRED / DISABLED because no
  privacy-approved zero-billing free-tier speech/audio provider is configured.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.dependencies import resolve_ai_gateway
from app.ai.enums import (
    AIErrorCategory,
    AIProviderId,
    DataClassification,
    MultilingualTranslationState,
    TaskIdentifier,
)
from app.ai.gateway import UnifiedAIGateway
from app.ai.privacy import redact_pii_and_secrets
from app.ai.schemas import (
    AIRequest,
    TranslationInput,
    TranslationOutput,
)
from app.core.config import Settings, get_settings
from app.needs.enums import NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs_officer.draft_assistance import _ISO_DATE_RE, _NUMBER_RE
from app.needs_officer.matching_verification import (
    _PRIVACY_RESTRICTED_MARKERS_RE,
    _contains_privacy_restricted_content,
    _ensure_utc,
    _utcnow,
)
from app.needs_officer.models import FieldSubmission, NeedSourceSubmission

logger = logging.getLogger("unitecare.needs_officer.multilingual")

MULTILINGUAL_TRANSLATION_SCHEMA_VERSION = "phase8.v1"
TRANSLATION_PROVENANCE_KEY = "multilingual_translation"
SUBMISSION_TRANSLATION_META_KEY = "_phase8_translation"

# Primary supported operational languages (tested tier-1 languages)
CORE_SUPPORTED_LANGUAGES: dict[str, dict[str, str]] = {
    "en": {"code": "en", "label": "English", "native_label": "English"},
    "hi": {"code": "hi", "label": "Hindi", "native_label": "हिन्दी"},
    "bn": {"code": "bn", "label": "Bengali", "native_label": "বাংলা"},
}

# Optional regional languages only active when explicitly enabled in configuration
OPTIONAL_REGIONAL_LANGUAGES: dict[str, dict[str, str]] = {
    "as": {"code": "as", "label": "Assamese", "native_label": "অসমীয়া"},
    "gu": {"code": "gu", "label": "Gujarati", "native_label": "ગુજરાતી"},
    "kn": {"code": "kn", "label": "Kannada", "native_label": "ಕನ್ನಡ"},
    "ml": {"code": "ml", "label": "Malayalam", "native_label": "മലയാളം"},
    "mr": {"code": "mr", "label": "Marathi", "native_label": "मराठी"},
    "or": {"code": "or", "label": "Odia", "native_label": "ଓଡ଼ିଆ"},
    "pa": {"code": "pa", "label": "Punjabi", "native_label": "ਪੰਜਾਬੀ"},
    "ta": {"code": "ta", "label": "Tamil", "native_label": "தமிழ்"},
    "te": {"code": "te", "label": "Telugu", "native_label": "తెలుగు"},
    "ur": {"code": "ur", "label": "Urdu", "native_label": "اردو"},
}

_LANGUAGE_ALIASES: dict[str, str] = {
    "english": "en",
    "en-in": "en",
    "en-us": "en",
    "en-gb": "en",
    "hindi": "hi",
    "hi-in": "hi",
    "bengali": "bn",
    "bangla": "bn",
    "bn-in": "bn",
    "bn-bd": "bn",
    "assamese": "as",
    "gujarati": "gu",
    "kannada": "kn",
    "malayalam": "ml",
    "marathi": "mr",
    "odia": "or",
    "oriya": "or",
    "punjabi": "pa",
    "tamil": "ta",
    "telugu": "te",
    "urdu": "ur",
}

# Normalize Devanagari (०-९) and Bengali (০-৯) numerals for fidelity checks
_INDIC_DIGIT_MAP = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯", "01234567890123456789")
_AMBIGUOUS_HINT_RE = re.compile(
    r"\b(?:ambiguous|unclear|untranslatable|incomplete sentence|cannot translate reliably)\b",
    re.IGNORECASE,
)
_STATE_LABELS: dict[MultilingualTranslationState, str] = {
    MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW: (
        "AI-Assisted Translation Ready — Human Review Required"
    ),
    MultilingualTranslationState.UNSUPPORTED_LANGUAGE: (
        "Unsupported Language Requested — Translation Not Run"
    ),
    MultilingualTranslationState.AMBIGUOUS_INPUT: (
        "Ambiguous Source Text — Verify Original Details Manually"
    ),
    MultilingualTranslationState.INSUFFICIENT_CONTEXT: (
        "Insufficient Operational Text — Enter More Context"
    ),
    MultilingualTranslationState.PRIVACY_BLOCKED: (
        "Privacy Boundary Blocked External Translation"
    ),
    MultilingualTranslationState.AI_UNAVAILABLE: (
        "AI Translation Unavailable — Original Text Preserved"
    ),
    MultilingualTranslationState.STALE_TRANSLATION: (
        "Stale Translation — Source Text Changed Since Generation"
    ),
    MultilingualTranslationState.HUMAN_REVIEWED: (
        "Translation Reviewed by Authorized Officer"
    ),
}


@dataclass(slots=True)
class MultilingualTranslationResult:
    """Service-layer structured result for Phase 8 operational translation."""

    translation_state: MultilingualTranslationState
    state_label: str
    ai_availability_state: str
    external_ai_used: bool
    human_review_required: bool = True
    auto_applied: bool = False
    original_text: str = ""
    minimized_source_text: str = ""
    translated_text: str | None = None
    requested_source_language: str = "auto"
    detected_source_language: str = "unknown"
    target_language: str = "en"
    confidence_level: str = "low"
    preserved_tokens: list[str] = field(default_factory=list)
    redacted_fields: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    missing_context: list[str] = field(default_factory=list)
    source_context_fingerprint: str = ""
    stale: bool = False
    stale_reason: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)


def normalize_language_code(raw: str | None) -> str:
    """Normalize ISO/alias language input into canonical lowercase code."""
    cleaned = (raw or "").strip().lower().replace("_", "-")
    if not cleaned:
        return ""
    if cleaned in _LANGUAGE_ALIASES:
        return _LANGUAGE_ALIASES[cleaned]
    if cleaned in CORE_SUPPORTED_LANGUAGES or cleaned in OPTIONAL_REGIONAL_LANGUAGES:
        return cleaned
    return cleaned


def get_supported_translation_languages(
    settings: Settings | None = None,
) -> dict[str, dict[str, str]]:
    """Return actively supported operational translation languages."""
    cfg = settings or get_settings()
    languages = {k: dict(v) for k, v in CORE_SUPPORTED_LANGUAGES.items()}
    for raw_code in cfg.ai_multilingual_additional_languages:
        code = normalize_language_code(raw_code)
        if code in OPTIONAL_REGIONAL_LANGUAGES:
            languages[code] = dict(OPTIONAL_REGIONAL_LANGUAGES[code])
    return languages


def get_multilingual_capabilities_summary(
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Return safe Phase 8 language support and audio deferral capabilities."""
    cfg = settings or get_settings()
    supported = get_supported_translation_languages(cfg)
    audio_enabled_flag = bool(cfg.ai_audio_speech_processing_enabled)
    # Audio remains strictly deferred in Phase 8 because no privacy-approved
    # zero-billing external free-tier audio/speech provider adapter exists.
    audio_supported = False
    return {
        "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
        "translation_task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
        "translation_feature_enabled": bool(
            cfg.ai_enabled and cfg.ai_multilingual_translation_enabled
        ),
        "supported_languages": list(supported.values()),
        "max_source_chars": cfg.ai_multilingual_translation_max_source_chars,
        "audio_task_id": TaskIdentifier.AUDIO_SPEECH_PROCESSING.value,
        "audio_speech_enabled": bool(audio_supported and audio_enabled_flag),
        "audio_speech_status": "deferred_no_approved_free_tier_provider",
        "audio_speech_blocker": (
            "Audio/speech transcription remains disabled by policy: no privacy-approved "
            "zero-billing free-tier speech/audio provider adapter is configured."
        ),
    }


def get_translation_state_label(state: MultilingualTranslationState) -> str:
    return _STATE_LABELS.get(state, state.value)


def compute_translation_fingerprint(
    *,
    entity_kind: str,
    entity_id: str | None,
    content_scope: str,
    requested_source_language: str,
    target_language: str,
    minimized_source_text: str,
) -> str:
    """Compute SHA-256 source-context fingerprint for translation staleness checks."""
    canonical = {
        "schema": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
        "entity_kind": entity_kind,
        "entity_id": entity_id or "",
        "content_scope": content_scope,
        "requested_source_language": requested_source_language,
        "target_language": target_language,
        "minimized_source_text": minimized_source_text,
    }
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_translation_stale(
    provenance: dict[str, Any] | None,
    *,
    current_fingerprint: str | None = None,
    now_utc: datetime | None = None,
    ttl_hours: int = 168,
) -> tuple[bool, str | None]:
    """Evaluate stored translation provenance for explicit invalidation or TTL expiry."""
    if not isinstance(provenance, dict) or not provenance:
        return False, None
    if provenance.get("stale") is True:
        return True, str(provenance.get("stale_reason") or "source_text_modified")
    stored_fp = provenance.get("source_context_fingerprint")
    if current_fingerprint and stored_fp and stored_fp != current_fingerprint:
        return True, "source_text_modified"
    generated_raw = provenance.get("generated_at")
    if isinstance(generated_raw, str):
        try:
            gen_dt = _ensure_utc(datetime.fromisoformat(generated_raw))
        except ValueError:
            gen_dt = None
        if gen_dt is not None:
            now = _ensure_utc(now_utc) or _utcnow()
            if now - gen_dt > timedelta(hours=max(1, ttl_hours)):
                return True, "translation_ttl_expired"
    return False, None


def invalidate_stale_translation_for_need(
    session: Session,
    need: CommunityNeed,
    *,
    reason: str = "need_draft_updated",
) -> bool:
    """Proactively mark stored translation provenance on a Need Draft as stale."""
    prov = need.ai_provenance
    if not isinstance(prov, dict):
        return False
    tr_prov = prov.get(TRANSLATION_PROVENANCE_KEY)
    if not isinstance(tr_prov, dict):
        return False
    updated_tr = dict(tr_prov)
    updated_tr["stale"] = True
    updated_tr["stale_reason"] = reason
    updated_tr["invalidated_at"] = _utcnow().isoformat()
    updated_tr["translation_state"] = (
        MultilingualTranslationState.STALE_TRANSLATION.value
    )
    updated_prov = dict(prov)
    updated_prov[TRANSLATION_PROVENANCE_KEY] = updated_tr
    need.ai_provenance = updated_prov
    session.flush()
    return True


def invalidate_stale_translation_for_submission(
    session: Session,
    submission: FieldSubmission,
    *,
    reason: str = "submission_details_updated",
) -> int:
    """Proactively mark stored translation provenance on a FieldSubmission and linked drafts stale."""
    changed = 0
    ext = submission.ai_extraction_result
    if isinstance(ext, dict) and isinstance(
        ext.get(SUBMISSION_TRANSLATION_META_KEY), dict
    ):
        updated_tr = dict(ext[SUBMISSION_TRANSLATION_META_KEY])
        updated_tr["stale"] = True
        updated_tr["stale_reason"] = reason
        updated_tr["invalidated_at"] = _utcnow().isoformat()
        updated_tr["translation_state"] = (
            MultilingualTranslationState.STALE_TRANSLATION.value
        )
        updated_ext = dict(ext)
        updated_ext[SUBMISSION_TRANSLATION_META_KEY] = updated_tr
        submission.ai_extraction_result = updated_ext
        changed += 1

    need_ids = list(
        session.scalars(
            select(NeedSourceSubmission.need_id).where(
                NeedSourceSubmission.submission_id == submission.id
            )
        ).all()
    )
    if need_ids:
        drafts = list(
            session.scalars(
                select(CommunityNeed).where(
                    CommunityNeed.id.in_(need_ids),
                    CommunityNeed.workflow_status == NeedWorkflowStatus.DRAFT.value,
                    CommunityNeed.ai_provenance.is_not(None),
                )
            ).all()
        )
        for draft in drafts:
            if invalidate_stale_translation_for_need(session, draft, reason=reason):
                changed += 1
    if changed:
        session.flush()
    return changed


def _extract_numeric_and_date_tokens(text: str) -> tuple[list[str], list[str]]:
    normalized = (text or "").translate(_INDIC_DIGIT_MAP)
    dates = list(dict.fromkeys(_ISO_DATE_RE.findall(normalized)))[:20]
    nums = list(dict.fromkeys(_NUMBER_RE.findall(normalized)))[:40]
    return nums, dates


def _normalize_numeric_set(text: str) -> set[str]:
    normalized = (text or "").translate(_INDIC_DIGIT_MAP)
    return set(_NUMBER_RE.findall(normalized))


def _map_gateway_error_state(category: AIErrorCategory | None) -> str:
    if category in (
        AIErrorCategory.AI_DISABLED,
        AIErrorCategory.TASK_DISABLED,
    ):
        return "disabled"
    if category == AIErrorCategory.USER_PREFERENCE_DISABLED:
        return "user_preference_disabled"
    if category == AIErrorCategory.QUOTA_EXHAUSTED:
        return "quota_exhausted"
    if category in (
        AIErrorCategory.PROVIDER_IN_COOLDOWN,
        AIErrorCategory.RATE_LIMITED,
    ):
        return "cooldown_active"
    if category == AIErrorCategory.PRIVACY_POLICY_BLOCKED:
        return "privacy_blocked"
    return "unavailable"


def translate_operational_text(
    session: Session,
    *,
    settings: Settings | None = None,
    gateway: UnifiedAIGateway | None = None,
    user_ai_assist_enabled: bool = True,
    source_text: str,
    source_language: str = "auto",
    target_language: str,
    content_kind: str = "operational_description",
    entity_kind: str = "operational_text",
    need: CommunityNeed | None = None,
    submission: FieldSubmission | None = None,
) -> MultilingualTranslationResult:
    """Translate minimized operational text strictly through `UnifiedAIGateway`.

    Guarantees:
    - Never alters original `need` or `submission` text.
    - Blocks restricted PII/identity/medical content before external AI dispatch.
    - Validates language support deterministically before calling external providers.
    - Preserves quantities/dates with Indic digit normalization & mismatch warnings.
    """
    cfg = settings or get_settings()
    now = _utcnow()
    supported_langs = get_supported_translation_languages(cfg)

    raw_original = (source_text or "").strip()
    req_src_lang = normalize_language_code(source_language) or "auto"
    req_tgt_lang = normalize_language_code(target_language)

    entity_id = (
        str(need.id)
        if need is not None
        else (str(submission.id) if submission is not None else None)
    )

    # 1. Input completeness check (must contain readable operational content)
    if len(raw_original) < 3:
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.INSUFFICIENT_CONTEXT,
            state_label=get_translation_state_label(
                MultilingualTranslationState.INSUFFICIENT_CONTEXT
            ),
            ai_availability_state="insufficient_context",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang or "en",
            missing_context=[
                "Provide at least 3 characters of minimized operational text to translate."
            ],
            warnings=["Original text is empty or too short for translation."],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "insufficient_context",
                "external_ai_used": False,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 2. Language validation before invoking external AI
    if not req_tgt_lang or req_tgt_lang not in supported_langs:
        supported_list = ", ".join(sorted(supported_langs.keys()))
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.UNSUPPORTED_LANGUAGE,
            state_label=get_translation_state_label(
                MultilingualTranslationState.UNSUPPORTED_LANGUAGE
            ),
            ai_availability_state="unsupported_language",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang or "unknown",
            warnings=[
                f"Target language '{target_language}' is not supported. Supported languages: {supported_list}."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "unsupported_target_language",
                "external_ai_used": False,
                "supported_languages": sorted(supported_langs.keys()),
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    if req_src_lang != "auto" and req_src_lang not in supported_langs:
        supported_list = ", ".join(sorted(supported_langs.keys()))
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.UNSUPPORTED_LANGUAGE,
            state_label=get_translation_state_label(
                MultilingualTranslationState.UNSUPPORTED_LANGUAGE
            ),
            ai_availability_state="unsupported_language",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            warnings=[
                f"Source language '{source_language}' is not supported. Supported languages: auto, {supported_list}."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "unsupported_source_language",
                "external_ai_used": False,
                "supported_languages": sorted(supported_langs.keys()),
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 3. Privacy boundary & PII minimization BEFORE any gateway dispatch
    bounded_text = raw_original[
        : cfg.ai_multilingual_translation_max_source_chars
    ].strip()
    if len(raw_original) > cfg.ai_multilingual_translation_max_source_chars:
        truncation_warning = f"Input truncated to {cfg.ai_multilingual_translation_max_source_chars} characters for safety."
    else:
        truncation_warning = None

    if _PRIVACY_RESTRICTED_MARKERS_RE.search(bounded_text) or (
        submission is not None and _contains_privacy_restricted_content(submission)
    ):
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.PRIVACY_BLOCKED,
            state_label=get_translation_state_label(
                MultilingualTranslationState.PRIVACY_BLOCKED
            ),
            ai_availability_state="privacy_blocked",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            warnings=[
                "Restricted identity, confidential medical, or credential data cannot be sent to external translation providers."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "privacy_blocked",
                "external_ai_used": False,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    minimized_text, redacted_fields = redact_pii_and_secrets(bounded_text)
    if len(minimized_text.strip()) < 3:
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.INSUFFICIENT_CONTEXT,
            state_label=get_translation_state_label(
                MultilingualTranslationState.INSUFFICIENT_CONTEXT
            ),
            ai_availability_state="insufficient_context",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            minimized_source_text=minimized_text,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            redacted_fields=redacted_fields,
            missing_context=[
                "No non-PII operational content remained after privacy redaction."
            ],
            warnings=["Translation aborted because only redacted PII remained."],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "insufficient_after_redaction",
                "external_ai_used": False,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    fp = compute_translation_fingerprint(
        entity_kind=entity_kind,
        entity_id=entity_id,
        content_scope=content_kind,
        requested_source_language=req_src_lang,
        target_language=req_tgt_lang,
        minimized_source_text=minimized_text,
    )

    # 4. Feature-flag & user preference gates (Phase 8 flag defaults to False)
    if not cfg.ai_enabled or not cfg.ai_multilingual_translation_enabled:
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.AI_UNAVAILABLE,
            state_label=get_translation_state_label(
                MultilingualTranslationState.AI_UNAVAILABLE
            ),
            ai_availability_state="disabled",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            minimized_source_text=minimized_text,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            redacted_fields=redacted_fields,
            source_context_fingerprint=fp,
            warnings=[
                "AI multilingual translation is disabled by backend configuration. Original text remains intact."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "ai_disabled",
                "external_ai_used": False,
                "source_context_fingerprint": fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    if not user_ai_assist_enabled:
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.AI_UNAVAILABLE,
            state_label=get_translation_state_label(
                MultilingualTranslationState.AI_UNAVAILABLE
            ),
            ai_availability_state="user_preference_disabled",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            minimized_source_text=minimized_text,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            redacted_fields=redacted_fields,
            source_context_fingerprint=fp,
            warnings=[
                "Your AI assistance preference is turned OFF. Manual review continues with original text."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "user_preference_disabled",
                "external_ai_used": False,
                "source_context_fingerprint": fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 5. Regeneration cooldown on unchanged entity context
    cooldown_sec = cfg.ai_multilingual_translation_regeneration_cooldown_seconds
    existing_tr_prov: dict[str, Any] | None = None
    if need is not None and isinstance(need.ai_provenance, dict):
        cand = need.ai_provenance.get(TRANSLATION_PROVENANCE_KEY)
        if isinstance(cand, dict):
            existing_tr_prov = cand
    elif submission is not None and isinstance(submission.ai_extraction_result, dict):
        cand = submission.ai_extraction_result.get(SUBMISSION_TRANSLATION_META_KEY)
        if isinstance(cand, dict):
            existing_tr_prov = cand

    if existing_tr_prov is not None and cooldown_sec > 0:
        stale_now, _ = is_translation_stale(
            existing_tr_prov,
            current_fingerprint=fp,
            now_utc=now,
            ttl_hours=cfg.ai_multilingual_translation_ttl_hours,
        )
        gen_raw = existing_tr_prov.get("generated_at")
        if not stale_now and isinstance(gen_raw, str):
            try:
                gen_dt = _ensure_utc(datetime.fromisoformat(gen_raw))
            except ValueError:
                gen_dt = None
            if gen_dt is not None and (now - gen_dt).total_seconds() < cooldown_sec:
                return MultilingualTranslationResult(
                    translation_state=MultilingualTranslationState.AI_UNAVAILABLE,
                    state_label=get_translation_state_label(
                        MultilingualTranslationState.AI_UNAVAILABLE
                    ),
                    ai_availability_state="cooldown_active",
                    external_ai_used=False,
                    human_review_required=True,
                    auto_applied=False,
                    original_text=raw_original,
                    minimized_source_text=minimized_text,
                    requested_source_language=req_src_lang,
                    target_language=req_tgt_lang,
                    redacted_fields=redacted_fields,
                    source_context_fingerprint=fp,
                    warnings=[
                        f"Translation cooldown active for unchanged text ({cooldown_sec}s between identical requests)."
                    ],
                    provenance={
                        **existing_tr_prov,
                        "cooldown_enforced": True,
                    },
                )

    # 6. Prepare token preservation metadata and execute through UnifiedAIGateway
    num_tokens, date_tokens = _extract_numeric_and_date_tokens(minimized_text)
    task_input = TranslationInput(
        source_text=minimized_text,
        source_language=req_src_lang,
        target_language=req_tgt_lang,
        content_kind=content_kind,
        preserved_numeric_tokens=num_tokens,
        preserved_date_tokens=date_tokens,
        supported_languages=sorted(supported_langs.keys()),
    )

    resolved_gateway = resolve_ai_gateway(db=session, settings=cfg, gateway=gateway)
    ai_response = resolved_gateway.execute(
        AIRequest(
            task_id=TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
            payload=task_input.model_dump(mode="json"),
            data_classification=DataClassification.MINIMIZED_NON_PII,
            user_ai_assist_enabled=user_ai_assist_enabled,
            correlation_id=f"tr-{entity_kind}-{entity_id or 'adhoc'}",
        )
    )

    if not ai_response.success or not ai_response.structured_output:
        avail_state = _map_gateway_error_state(ai_response.error_category)
        fail_state = (
            MultilingualTranslationState.PRIVACY_BLOCKED
            if ai_response.error_category == AIErrorCategory.PRIVACY_POLICY_BLOCKED
            else MultilingualTranslationState.AI_UNAVAILABLE
        )
        return MultilingualTranslationResult(
            translation_state=fail_state,
            state_label=get_translation_state_label(fail_state),
            ai_availability_state=avail_state,
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            minimized_source_text=minimized_text,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            redacted_fields=redacted_fields,
            source_context_fingerprint=fp,
            warnings=[
                ai_response.error_message
                or "AI translation is currently unavailable. Original text remains intact."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": avail_state,
                "request_id": ai_response.request_id,
                "error_category": (
                    ai_response.error_category.value
                    if ai_response.error_category
                    else None
                ),
                "external_ai_used": False,
                "source_context_fingerprint": fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    # 7. Validate & verify structured TranslationOutput
    try:
        parsed = TranslationOutput.model_validate(ai_response.structured_output)
    except ValidationError:
        return MultilingualTranslationResult(
            translation_state=MultilingualTranslationState.AI_UNAVAILABLE,
            state_label=get_translation_state_label(
                MultilingualTranslationState.AI_UNAVAILABLE
            ),
            ai_availability_state="invalid_ai_output",
            external_ai_used=False,
            human_review_required=True,
            auto_applied=False,
            original_text=raw_original,
            minimized_source_text=minimized_text,
            requested_source_language=req_src_lang,
            target_language=req_tgt_lang,
            redacted_fields=redacted_fields,
            source_context_fingerprint=fp,
            warnings=[
                "AI translation output failed validation and was discarded. Original text remains intact."
            ],
            provenance={
                "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
                "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
                "mode": "invalid_ai_output",
                "request_id": ai_response.request_id,
                "external_ai_used": False,
                "source_context_fingerprint": fp,
                "generated_at": now.isoformat(),
                "stale": False,
            },
        )

    warnings: list[str] = list(parsed.warnings)
    if truncation_warning:
        warnings.append(truncation_warning)
    if redacted_fields:
        warnings.append(
            "Sensitive patterns were redacted locally before translation ("
            + ", ".join(redacted_fields)
            + ")."
        )
    if req_src_lang != "auto" and req_src_lang == req_tgt_lang:
        warnings.append(
            "Requested source and target language match; confirm whether translation is needed."
        )

    # Verify numeric & date fidelity against minimized input (allowing Hindi/Bengali digits)
    source_num_set = _normalize_numeric_set(minimized_text)
    translated_num_set = _normalize_numeric_set(parsed.translated_text)
    missing_nums = sorted(source_num_set - translated_num_set)
    extra_nums = sorted(translated_num_set - source_num_set)
    if missing_nums or extra_nums:
        warnings.append(
            "Numeric quantities or dates in translation differ from source text — verify carefully before using."
        )

    # Normalize output translation_state
    raw_state = (parsed.translation_state or "").strip().lower()
    if raw_state == MultilingualTranslationState.UNSUPPORTED_LANGUAGE.value:
        final_state = MultilingualTranslationState.UNSUPPORTED_LANGUAGE
    elif (
        raw_state == MultilingualTranslationState.AMBIGUOUS_INPUT.value
        or _AMBIGUOUS_HINT_RE.search(parsed.translated_text)
    ):
        final_state = MultilingualTranslationState.AMBIGUOUS_INPUT
    else:
        final_state = MultilingualTranslationState.TRANSLATED_FOR_HUMAN_REVIEW

    detected_src = normalize_language_code(parsed.detected_source_language) or "unknown"
    used_external = bool(
        ai_response.provider_id and ai_response.provider_id != AIProviderId.MOCK
    )

    provenance: dict[str, Any] = {
        "task_id": TaskIdentifier.MULTILINGUAL_TRANSLATION.value,
        "schema_version": MULTILINGUAL_TRANSLATION_SCHEMA_VERSION,
        "request_id": ai_response.request_id,
        "provider_id": (
            ai_response.provider_id.value if ai_response.provider_id else None
        ),
        "model_id": ai_response.model_id,
        "external_ai_used": used_external,
        "fallback_used": bool(ai_response.fallback_used),
        "translation_state": final_state.value,
        "requested_source_language": req_src_lang,
        "detected_source_language": detected_src,
        "target_language": req_tgt_lang,
        "source_context_fingerprint": fp,
        "generated_at": now.isoformat(),
        "stale": False,
        "stale_reason": None,
        "human_review_required": True,
        "auto_applied": False,
    }

    # Persist non-authoritative provenance on entity without mutating source text
    if need is not None:
        updated_prov = dict(need.ai_provenance or {})
        updated_prov[TRANSLATION_PROVENANCE_KEY] = provenance
        need.ai_provenance = updated_prov
        session.flush()
    elif submission is not None:
        updated_ext = dict(submission.ai_extraction_result or {})
        updated_ext[SUBMISSION_TRANSLATION_META_KEY] = provenance
        submission.ai_extraction_result = updated_ext
        session.flush()

    deduped_warnings = list(dict.fromkeys(w for w in warnings if w))[:10]

    return MultilingualTranslationResult(
        translation_state=final_state,
        state_label=get_translation_state_label(final_state),
        ai_availability_state="available",
        external_ai_used=used_external,
        human_review_required=True,
        auto_applied=False,
        original_text=raw_original,
        minimized_source_text=minimized_text,
        translated_text=parsed.translated_text.strip(),
        requested_source_language=req_src_lang,
        detected_source_language=detected_src,
        target_language=req_tgt_lang,
        confidence_level=parsed.confidence_level or "medium",
        preserved_tokens=list(dict.fromkeys(num_tokens + date_tokens))[:20],
        redacted_fields=redacted_fields,
        warnings=deduped_warnings,
        missing_context=list(parsed.missing_context or [])[:8],
        source_context_fingerprint=fp,
        stale=False,
        stale_reason=None,
        provenance=provenance,
    )
