# UniteCare Phase 8 — Multilingual & Multimodal Framework Architecture

## 1. Scope & Supported Languages

Phase 8 activates **operational text translation** through the existing **UniteCare Unified AI Gateway** (`TaskIdentifier.MULTILINGUAL_TRANSLATION`):

- **Primary Supported Languages (Tested Tier-1):**
  - `en` — English
  - `hi` — Hindi (`हिन्दी`)
  - `bn` — Bengali (`বাংলা`)
- **Regional Languages:** Additional Indian regional codes (`as`, `gu`, `kn`, `ml`, `mr`, `or`, `pa`, `ta`, `te`, `ur`) are accepted **only** when explicitly allowlisted by operators via `UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES`. Any unconfigured or unknown language returns `translation_state="unsupported_language"` deterministically before invoking any external AI provider.
- **Audio & Speech (`audio_speech_processing`):** Explicitly **deferred/disabled** (`deferred_no_approved_free_tier_provider`) because no privacy-approved zero-billing free-tier audio adapter exists.

---

## 2. Gateway, Contracts, and Provider Routing

- **Gateway Enforcement:** All translation execution routes strictly through `UnifiedAIGateway.execute()` (`backend/app/ai/registry.py` -> `TaskIdentifier.MULTILINGUAL_TRANSLATION`). Direct client-side or service-layer LLM calls are forbidden.
- **Task Contracts (`backend/app/ai/schemas.py` & `enums.py`):**
  - `MultilingualTranslationState`: `translated_for_human_review`, `unsupported_language`, `ambiguous_input`, `insufficient_context`, `privacy_blocked`, `ai_unavailable`, `stale_translation`, `human_reviewed`.
  - `TranslationInput`: `source_text`, `source_language` (`"auto"` or explicit supported code), `target_language`, `content_kind`, `preserved_numeric_tokens`, `preserved_date_tokens`, `supported_languages`.
  - `TranslationOutput`: `translated_text`, `detected_source_language`, `target_language`, `translation_state`, `confidence_level`, `preserved_tokens`, `missing_context`, `warnings`, `human_review_required=True` (enforced by validator; rejects prohibited autonomous approval/verification claims).
- **Eligible Providers:** Free-tier allowlisted providers configured on `MULTILINGUAL_TRANSLATION`: Cloudflare Workers AI (`@cf/meta/llama-3.1-8b-instruct`), Groq (`llama-3.3-70b-versatile`), NVIDIA NIM (`meta/llama-3.1-8b-instruct`), Gemini (`gemini-2.5-flash`), OpenRouter `:free` (`meta-llama/llama-3.3-70b-instruct:free`), plus offline `MockAIProvider` (test/dev only; strictly forbidden in staging/production).

---

## 3. Factual Fidelity, Original Preservation & Staleness

1. **Indic Digit & Date Preservation (`backend/app/needs_officer/multilingual.py`):**
   - Extracts numeric tokens and ISO dates (`YYYY-MM-DD`) before dispatch.
   - Normalizes ASCII digits alongside Devanagari (`०-९`) and Bengali (`০-৯`) numerals when checking translated output, attaching explicit warning `"Numeric quantities or dates in translation differ from source text — verify carefully before using."` whenever numbers/dates diverge.
2. **Original Text Always Preserved:**
   - Responses always carry both `original_text` and `translated_text` alongside `human_review_required=True` and `auto_applied=False`.
   - `FieldSubmission.description` and `CommunityNeed.description` are never overwritten automatically.
3. **Staleness Invalidation & Zero New Migrations:**
   - Reuses `CommunityNeed.ai_provenance["multilingual_translation"]` and `FieldSubmission.ai_extraction_result["_phase8_translation"]` with SHA-256 `source_context_fingerprint` (hashed from immutable source content parameters) and `ttl_hours` expiry.
   - `correct_field_submission` and `update_need_draft` proactively mark stored translations stale (`stale=True`), and `FieldSubmissionDetailResponse` / `NeedDraftDetailResponse` expose `translation_stale` and `translation_stale_reason`.

---

## 4. API & NGO Portal Integration

- `GET /api/v1/needs-officer/reference/translation-languages`: Returns supported language metadata, `translation_feature_enabled`, and explicit `audio_speech_status`.
- `POST /api/v1/needs-officer/translate`: Translates minimized operational descriptions for a `CommunityNeed`, `FieldSubmission`, or branch-scoped operational excerpt with active NGO/branch authorization and regeneration cooldown enforcement.
- **NGO Portal (`apps/ngo-portal/src/components/officer/MultilingualTranslationPanel.tsx`):** Integrated inside both `NeedInvestigationWorkspace` and `NeedDraftEditor` with side-by-side Original vs. Translated panes, warnings, staleness banners, disabled/unavailable degradation, and human-only confirmation when copying into a draft.
