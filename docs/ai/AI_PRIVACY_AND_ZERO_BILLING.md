# UniteCare AI Privacy, Data Minimization & Zero-Billing Policy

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

### 1.2 Automatic Redaction & Field Stripping
Even on `minimized_non_pii` tasks, `PrivacyPolicyEnforcer` automatically:
1. Drops forbidden keys (`beneficiary_contact_name`, `beneficiary_contact_phone`, `beneficiary_contact_email`, `gov_id_number`, `aadhaar`, `address_line`, `password`, `session_token`, `api_key`, etc.).
2. Scrubs phone numbers, email addresses, 12-digit national IDs, Bearer tokens, and provider API key prefixes (`AIza...`, `sk-...`, `gsk_...`, `nvapi-...`) from text fields.
3. Enforces per-task and global byte limits (`ai_max_input_bytes`, `task.max_input_bytes`).
4. Never logs raw prompts, beneficiary payloads, or API credentials (`UsageEvent` stores only timestamps, IDs, token counts, latency, and error categories).

---

## 2. Strict Zero-Billing Safeguards

UniteCare operates on a **$0.00/month** budget constraint. The gateway enforces multiple independent layers against accidental charges:

1. **Startup Configuration Validator (`Settings.validate_ai_zero_billing_and_mock_safety`):**
   - `ai_enabled` defaults to `false`.
   - `ai_allow_paid_models` defaults to `false`.
   - Setting `ai_allow_billing_upgrade=true` or `ai_allow_automatic_credit_purchase=true` raises a startup `ValueError`.
2. **Model-Level Billing Gate (`UnifiedAIGateway._check_model_eligibility`):**
   - Rejects any model where `is_paid=True` or `is_free_tier_approved=False` with `BILLING_POLICY_BLOCKED`.
   - Rejects deprecated models (`is_deprecated=True`).
   - Enforces optional `AI_ALLOWED_MODELS` allowlist on external models.
3. **Quota & Rate-Limit Protection:**
   - Enforces per-provider (`ai_provider_daily_request_limit`) and per-task (`min(task.max_daily_requests, ai_task_daily_request_limit)`) request caps.
   - Immediately trips cooldown (`CooldownState.OPEN`) on HTTP `429` without retrying, honoring `Retry-After` headers.
   - Caps output tokens (`min(task.max_output_tokens, spec.capabilities.max_output_tokens, settings.ai_max_output_tokens)`).
4. **Graceful Manual Continuity:**
   - When quota is exhausted or a provider is in cooldown, the gateway never upgrades billing or switches to a paid model. It returns `AIResponse(success=False, error_category=..., fallback_to_manual=True)` so manual UniteCare operations remain 100% functional.

---

## 3. Client & Preference Enforcement Rules

- **No Client-Side AI Calls:** Neither `apps/android`, `apps/ngo-portal`, nor `apps/platform-admin` ever calls an external AI provider directly or holds provider credentials.
- **Canonical Preference Alignment:**
  - Android persists user AI preference locally and syncs to `worker_profiles.ai_assist_enabled` via `PATCH /api/v1/members/me`.
  - NGO Portal currently persists `unitecare.ngo_portal.ai_assist_enabled.v1` in browser `localStorage` (gap documented in `PHASE_1_AI_INVENTORY.md`; syncing portal toggle to `worker_profiles.ai_assist_enabled` is scoped for Phase 2 UI alignment).
  - Backend `GET /api/v1/ai/status` exposes the authoritative `ai_enabled`, `user_ai_assist_enabled`, and `effective_ai_available` status, and `UnifiedAIGateway.execute()` blocks AI execution whenever `user_ai_assist_enabled is False`.
