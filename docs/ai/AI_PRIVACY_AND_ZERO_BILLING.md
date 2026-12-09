# UniteCare AI Privacy, Data Minimization & Zero-Billing Policy (Phase 2)

## 1. Privacy Boundary & Data Classification

Before any request is dispatched to an external AI provider, `PrivacyPolicyEnforcer` (`backend/app/ai/privacy.py`) classifies and minimizes the payload.

### 1.1 Data Classifications
| Classification | External AI Permitted? | Description |
|---|---|---|
| `public` | Yes (with size/redaction checks) | Public non-sensitive catalog or aggregate community descriptions |
| `internal_operational` | Yes (with redaction checks) | Internal NGO workflow metadata containing no beneficiary PII |
| `minimized_non_pii` | Yes (default for AI tasks) | Anonymized reference IDs + operational summaries stripped of personal identifiers |
| `confidential_pii` | **NEVER** (`PRIVACY_POLICY_BLOCKED`) | Beneficiary names, phone numbers, email addresses, exact private addresses, sensitive medical records |
| `restricted_identity` | **NEVER** (`PRIVACY_POLICY_BLOCKED`) | Government IDs (Aadhaar/PAN/passport), encrypted KYC documents, NGO confidential legal filings, auth tokens/keys |

### 1.2 Automatic Redaction, Identity Document Protection & Clean Accounting
1. Forbidden field names (`beneficiary_contact_name`, `beneficiary_contact_phone`, `beneficiary_contact_email`, `gov_id_number`, `aadhaar`, `address_line`, `password`, `session_token`, `api_key`, etc.) are automatically stripped.
2. Phone numbers, email addresses, 12-digit national IDs, Bearer tokens, and provider API key prefixes (`AIza...`, `sk-...`, `gsk_...`, `nvapi-...`) are redacted from text payloads and sanitized from error messages.
3. Migrated intake OCR (`backend/app/needs_officer/intake.py`) inspects document hints/filenames for restricted identity documents (`aadhaar`, `passport`, `pan`, `gov_id`, `kyc`, `voter_id`, `driving_license`) and classifies them as `RESTRICTED_IDENTITY`, preventing them from leaving the backend.
4. Migrated Gemini transport uses the `x-goog-api-key` header instead of `?key=...` URL query parameters so credentials never appear in URL logs or HTTP exception strings.
5. PostgreSQL accounting tables (`ai_quota_counters`, `ai_provider_cooldowns`, `ai_usage_events`) store strictly operational counts, UTC timestamps, token counts, latency, and error categories — **never** prompts, request payloads, beneficiary details, or raw AI outputs.

---

## 2. Strict Zero-Billing Safeguards

UniteCare operates under a strict **\$0.00/month** AI budget constraint:

1. **Startup Configuration Validators (`Settings.validate_ai_zero_billing_and_mock_safety`):**
   - `AI_ENABLED=false` and `AI_ALLOW_PAID_MODELS=false` by default.
   - `AI_ALLOW_BILLING_UPGRADE=true` or `AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=true` raises a startup `ValueError`.
   - `AI_ALLOW_MOCK_PROVIDER=true` raises a startup `ValueError` in `staging` and `production`.
2. **Explicit Enablement & Dual Allowlists:**
   - Configuring an API key alone never enables a provider (`AI_ENABLED_PROVIDERS` opt-in required).
   - Models must pass both `ModelRegistry` (`is_paid=False`, `is_free_tier_approved=True`, `is_deprecated=False`) and global/provider allowlists.
3. **OpenRouter Paid-Route Prevention:**
   - Rejects unrestricted meta-routers (`openrouter/free`, `openrouter/auto`).
   - Sends `"provider": {"allow_fallbacks": false}` on every request and rejects HTTP 402 or unexpected upstream model reroutes with `AIBillingPolicyError`.
4. **Concurrency-Safe Persistent Quotas & Cooldowns:**
   - PostgreSQL `SELECT ... FOR UPDATE` quota reservation guarantees concurrent workers cannot race past daily provider or task caps.
   - HTTP 429 and upstream quota-exhaustion errors immediately open a persistent cooldown (`CooldownState.OPEN`) without retrying, honoring `Retry-After` headers.
   - Quota exhaustion degrades cleanly to `fallback_to_manual=True` rather than switching to paid routes.

---

## 3. Canonical User Preference Enforcement Across Backend, NGO Portal & Android

- **Authoritative Backend Source of Truth:** `worker_profiles.ai_assist_enabled` (read via `resolve_user_ai_assist_enabled`, exposed via `GET /api/v1/me/profile` and `GET /api/v1/ai/status`, updated via `PATCH /api/v1/me/profile`).
- **Backend Enforcement:**
  - `UnifiedAIGateway.execute()` blocks external AI whenever `user_ai_assist_enabled is False`.
  - `POST /api/v1/needs-officer/intake/extract` enforces the user's backend preference before allowing external AI OCR while preserving deterministic text/PDF extraction and local Tesseract OCR.
  - `POST /api/v1/needs-officer/drafts/assist` uses deterministic local non-AI synthesis (`external_ai_used: false`) so normal manual and finalized-group workflows stay uninterrupted when AI is turned off.
- **NGO Portal Synchronization (`apps/ngo-portal/src/lib/ai-preferences.ts`, `NeedDraftEditor.tsx`):**
  - Hydrates from `GET /api/v1/me/profile` on load (server state overrides stale browser `localStorage`).
  - Persists toggles to `PATCH /api/v1/me/profile`; if the server request fails, reverts the switch and surfaces an inline alert rather than falsely reporting a saved server preference.
- **Android Compatibility (`apps/android/src/services/aiPreferences.ts`, `FieldReportForm.tsx`):**
  - Continues using the exact same `/api/v1/me/profile` contract with per-user local cache and graceful offline degradation.
