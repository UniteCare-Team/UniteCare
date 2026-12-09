# Phase 8 Privacy, Authorization, Human Authority & Zero-Billing Safeguards

## 1. Strict Zero-Billing Posture (Disabled by Default)

All Phase 8 settings in `backend/app/core/config.py` and `backend/.env.example` default strictly **OFF**:

```env
UNITECARE_AI_ENABLED=false
UNITECARE_AI_MULTILINGUAL_TRANSLATION_ENABLED=false
UNITECARE_AI_MULTILINGUAL_TRANSLATION_MAX_SOURCE_CHARS=4000
UNITECARE_AI_MULTILINGUAL_TRANSLATION_TTL_HOURS=168
UNITECARE_AI_MULTILINGUAL_TRANSLATION_REGENERATION_COOLDOWN_SECONDS=10
UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES=[]
UNITECARE_AI_AUDIO_SPEECH_PROCESSING_ENABLED=false
UNITECARE_AI_ALLOW_PAID_MODELS=false
UNITECARE_AI_ALLOW_BILLING_UPGRADE=false
UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false
UNITECARE_AI_ALLOW_MOCK_PROVIDER=false
```

- When AI is disabled, rate-limited, in cooldown, or quota-exhausted, the service returns a safe `ai_unavailable` response with preserved `original_text`, keeping all manual NGO workflows uninterrupted.
- Offline `MockAIProvider` is rejected at startup validation in `staging` and `production`.

---

## 2. Privacy & Data Minimization Boundary

Before `UnifiedAIGateway.execute()` is invoked:

1. **Minimized Text Assembly Only:** From `FieldSubmission` or `CommunityNeed`, only operational descriptions or notes are read — never beneficiary names, phone numbers, emails, private street addresses (`address_line`), PIN codes, internal review notes (`review_notes`), or restricted attachments.
2. **Restricted Content Blocking:** `_PRIVACY_RESTRICTED_MARKERS_RE` and `_contains_privacy_restricted_content()` inspect source text for identity documents (Aadhaar/PAN/passport/voter ID), confidential medical records, and credentials; matches return `translation_state="privacy_blocked"` with zero external AI calls.
3. **Pattern Redaction:** `redact_pii_and_secrets()` strips incidental emails, phone numbers, 12-digit numeric identifiers, and API key prefixes before external dispatch, returning `redacted_fields` for officer visibility. If nothing substantive remains post-redaction, execution stops cleanly with `insufficient_context`.
4. **PII-Free Audit Events:** `NeedsOfficerAuditLog` records `multilingual.ai_translation_evaluated` with outcome metadata, requested/detected languages, and flags — never raw source text or personal details.

---

## 3. Authorization & Human Decision Authority

- **Backend Enforcement (`NeedsOfficerService`):**
  - Requires authenticated unrestricted principal with active verified NGO membership and Needs Officer workspace permissions (`can_review_submissions`, `can_manage_drafts`, `can_manage_groups`, or `can_access_approval_queue`).
  - Enforces NGO ownership (`enforce_entity_scope`) and branch access (`resolve_branch_for_write`).
  - Respects canonical `worker_profiles.ai_assist_enabled` user preference (`ai_availability_state="user_preference_disabled"`).
- **Non-Authoritative Guarantee:**
  - Translations cannot approve/reject Needs, submit drafts, modify authoritative records, verify identities, or alter inventory/clinical decisions.
  - `TranslationOutput` validator rejects prohibited authority assertions and enforces `human_review_required=True`.
