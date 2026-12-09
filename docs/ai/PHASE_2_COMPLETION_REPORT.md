# UniteCare Phase 2 Completion Report — Persistent AI Reliability, Free-Tier Providers & Gateway Migration

**Date:** 2026-12-09  
**Feature Branch:** `feature/phase-2-ai-provider-integration`  
**Base Branch:** `main` (after PR #60 `d291bde` merged Phase 1 `unified_ai_gateway_foundation`)  
**Default Production AI Posture:** `UNITECARE_AI_ENABLED=false` (Disabled by default; zero paid fallback)

---

## Status Classification Matrix

| Capability | Status | Notes |
|---|---|---|
| PostgreSQL persistent quota accounting & concurrency-safe reservation | **Implemented and tested** | Verified via offline SQLite concurrency + restart tests and migration `0020` upgrade/downgrade |
| PostgreSQL persistent cross-worker cooldown & circuit breaker | **Implemented and tested** | Verified across fresh manager instances, `Retry-After` handling, `OPEN -> HALF_OPEN -> CLOSED` |
| NVIDIA NIM live adapter (`NvidiaNimProviderAdapter`) | **Implemented but not live-provider tested** | Verified with offline mocked HTTP tests; disabled by configuration by default |
| Groq live adapter (`GroqProviderAdapter`) | **Implemented but not live-provider tested** | Verified with offline mocked HTTP tests (including HTTP 413 TPM & `x-ratelimit-reset-*`); disabled by default |
| Cloudflare Workers AI live adapter (`CloudflareWorkersAIAdapter`) | **Implemented but not live-provider tested** | Verified with offline mocked HTTP tests; free-tier 10,000 Neurons/day verified from official docs; disabled by default |
| OpenRouter explicit free-route adapter (`OpenRouterFreeProviderAdapter`) | **Implemented but not live-provider tested** | Verified with offline mocked HTTP tests (`allow_fallbacks: false`, HTTP 402 & silent-reroute rejection); disabled by default |
| Google Gemini live adapter (`GeminiProviderAdapter`) | **Implemented but not live-provider tested** | Migrated behind gateway with `x-goog-api-key` header auth; verified via offline mocked HTTP tests; disabled by default |
| Legacy Gemini Vision OCR & Semantic Embedding migration | **Implemented and tested** | Direct `urllib.request` calls removed from `intake.py` and `matching.py`; deterministic + local Tesseract run first |
| Backend canonical user AI preference enforcement | **Implemented and tested** | `resolve_user_ai_assist_enabled` enforces `worker_profiles.ai_assist_enabled` on external AI paths without breaking manual workflows |
| NGO Portal backend AI preference synchronization | **Implemented and tested** | Syncs with `GET/PATCH /api/v1/me/profile`, surfaces save failures honestly, keeps `localStorage` as cache |
| Android AI preference compatibility | **Verified compatible** | Reuses `/api/v1/me/profile`; Android `verify:react-compat`, autolinking, `tsc`, and 30 unit tests pass |
| Enhanced `GET /api/v1/ai/status` endpoint | **Implemented and tested** | Reports persistent accounting scope, `external_ai_available`, per-provider operational state, per-task availability/quota/cooldown without secrets or live probes |
| Production live AI activation | **Disabled by configuration / Requires operational approval** | `AI_ENABLED=false`, `AI_ENABLED_PROVIDERS=[]` by default |
| Need Matching & Clustering AI context verification in production | **Not implemented / Deferred to Phases 3–4** | Deterministic 4-layer similarity remains baseline; production AI matching/clustering is NOT activated |

---

## 1. Phase 1 Integration Status

- Phase 1 (`unified_ai_gateway_foundation`, commit `7c376b2`) was merged into `main` via **PR #60** (`d291bde`).
- `feature/phase-2-ai-provider-integration` was branched directly from `main` at `d291bde`, preserving the entire Phase 1 foundation (`UnifiedAIGateway`, `TaskRegistry`, `ModelRegistry`, `PrivacyPolicyEnforcer`, `MockAIProvider`, schemas, and documentation).

---

## 2. Persistent Accounting & Cooldown Implementation

- Added SQLAlchemy models in `backend/app/ai/models.py`:
  - `AIQuotaCounter` (`ai_quota_counters`): daily request, success, failure, rate-limit, cooldown, fallback, quota-exhausted, token, and latency counters scoped by `('provider', 'task', 'model')` and UTC `window_date`.
  - `AIProviderCooldown` (`ai_provider_cooldowns`): cross-worker circuit-breaker state (`closed`, `open`, `half_open`), `consecutive_failures`, UTC `opened_until`, sanitized `last_reason`, and timestamps.
  - `AIUsageEvent` (`ai_usage_events`): sanitized operational audit telemetry with strictly zero prompts, request payloads, beneficiary PII, or API keys.
- Added `PersistentCooldownManager` and `PersistentUsageAccountant` in `backend/app/ai/persistence.py`:
  - Atomic pre-call `reserve_quota(...)` executes in a short independent DB transaction using PostgreSQL `INSERT ... ON CONFLICT DO NOTHING` + canonical-order `SELECT ... FOR UPDATE` row locks, preventing concurrent workers from exceeding configured daily caps.
  - Wired into FastAPI via `backend/app/ai/dependencies.py` (`get_ai_gateway`, `build_persistent_ai_gateway`, `resolve_ai_gateway`) and shared with background similarity workers (`matching_worker.py`).
  - Zero Redis, Docker, or paid services introduced.

---

## 3. Database Migration Details

- **Revision:** `0020_ai_gateway_persistent_accounting`
- **Down Revision:** `0019_need_officer_requests_field_intake`
- **File:** `backend/migrations/versions/0020_ai_gateway_persistent_accounting.py`
- **Alembic Metadata:** Registered `import app.ai.models` in `backend/migrations/env.py`.
- **Schema Impact:** Purely additive (creates `ai_quota_counters`, `ai_provider_cooldowns`, `ai_usage_events` with targeted lookup indexes and non-negative/enum check constraints). Alters zero existing UniteCare tables.
- **Reversibility:** Tested `upgrade -> downgrade -> upgrade` cleanly; `downgrade` drops all 3 tables and their indexes cleanly.
- **Single Head Verified:** `uv run alembic heads` -> `0020_ai_gateway_persistent_accounting (head)`.
- **Deployment Command:** `cd backend && uv run alembic upgrade head` (not executed against production).

---

## 4. Provider Adapters Implemented

All adapters live under `backend/app/ai/providers/`, implement `AIProviderAdapter`, remain isolated from business logic, and default to disabled:

1. **NVIDIA NIM** (`nvidia_nim.py` — `NvidiaNimProviderAdapter`): `https://integrate.api.nvidia.com/v1/chat/completions`, backend-only `NVIDIA_NIM_API_KEY`, explicit free-tier model allowlist, structured JSON mode, `Retry-After` parsing, error normalization.
2. **Groq** (`groq.py` — `GroqProviderAdapter`): `https://api.groq.com/openai/v1/chat/completions`, backend-only `GROQ_API_KEY`, explicit allowlist, HTTP 413 TPM & `x-ratelimit-reset-*` header normalization.
3. **Cloudflare Workers AI** (`cloudflare.py` — `CloudflareWorkersAIAdapter`): `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_id}`, backend-only `CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_AI_API_TOKEN`, account ID regex validation, `@cf/...` allowlist, response envelope & daily neuron quota handling.
4. **OpenRouter** (`openrouter.py` — `OpenRouterFreeProviderAdapter`): `https://openrouter.ai/api/v1/chat/completions`, backend-only `OPENROUTER_API_KEY`, explicit `:free` allowlist only, blocks unrestricted routers (`openrouter/free`, `openrouter/auto`), sends `"provider": {"allow_fallbacks": false}`, rejects HTTP 402 and silent paid-model rerouting with `AIBillingPolicyError`.
5. **Google Gemini** (`gemini.py` — `GeminiProviderAdapter`): `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` and `:embedContent`, authenticates via `x-goog-api-key` header (never URL query parameter), blocks deprecated models, supports multimodal IMAGE/PDF `inline_data` OCR and semantic embeddings.

---

## 5. Provider/Model Eligibility and Limitations

- **NVIDIA NIM:** Official hosted developer free tier (`build.nvidia.com`) requires no credit card and has dynamic rate limits (~40 RPM on common models), but is restricted to **prototyping, development, testing, and research** (not commercial production).
- **Groq:** Free tier requires no credit card; per-model organization-level RPM/RPD/TPM/TPD caps (e.g., tight ~8,000 TPM limits on some models) may trigger HTTP 413/429.
- **Cloudflare Workers AI:** Includes 10,000 free Neurons/day; hard cutoff on Workers Free plan, but **overages are billed on Workers Paid plans** (\$0.011/1,000 Neurons). Must remain disabled unless verified on a Free plan with conservative daily caps.
- **OpenRouter:** Free `:free` models are limited to 20 RPM and 50 RPD for accounts with < \$10 lifetime credits (failed attempts count toward quota). Default `AI_OPENROUTER_DAILY_REQUEST_LIMIT=50`.
- **General:** Third-party free tiers are subject to vendor change at any time and were NOT live-API tested in CI.

---

## 6. Gemini Migration Details

- **`backend/app/needs_officer/intake.py`:** Removed direct `urllib.request.urlopen` calls to `generativelanguage.googleapis.com`. Enforced intended order: (1) deterministic text / PDF text-stream extraction, (2) local Tesseract OCR for images, (3) optional external AI OCR strictly via `UnifiedAIGateway` (`TaskIdentifier.IMAGE_DOCUMENT_OCR`). Added restricted identity filename classification (`RESTRICTED_IDENTITY`) to prevent KYC/identity scans from leaving the backend. Preserved existing conflict warnings, field confidence, `intake_provenance`, and `requires_human_confirmation=True`.
- **`backend/app/needs_officer/matching.py` & `matching_worker.py`:** Removed direct `urllib.request.urlopen` calls. `fetch_optional_embedding` now routes through `UnifiedAIGateway` (`TaskIdentifier.SEMANTIC_EMBEDDING`), sharing PostgreSQL quota and cooldown tables from `matching_worker.py` and degrading cleanly to `None` while keeping the 4-layer deterministic similarity engine intact.

---

## 7. Preference Synchronization Details

- **Backend (`backend/app/ai/dependencies.py`, `backend/app/needs_officer/service.py`, `backend/app/api/v1/ai.py`):**
  - Centralized `resolve_user_ai_assist_enabled(db, user_id)` reading `worker_profiles.ai_assist_enabled` (defaults `True` when unset).
  - Enforced in `POST /api/v1/needs-officer/intake/extract` (blocks external AI OCR when `False` while preserving deterministic parsing and local Tesseract OCR) and surfaced in `POST /api/v1/needs-officer/drafts/assist` provenance (`external_ai_used: false`, preserving deterministic local synthesis).
- **NGO Portal (`apps/ngo-portal/src/lib/ai-preferences.ts`, `NeedDraftEditor.tsx`):**
  - Hydrates authoritative preference from `GET /api/v1/me/profile` on mount.
  - Persists toggles via `PATCH /api/v1/me/profile`; on error, reverts UI state and displays an explicit inline alert (`data-testid="ai-pref-sync-notice"`) without falsely claiming server persistence.
- **API Client (`packages/api-client/src/client.ts`, `types.ts`):** Added typed `apiClient.ai.getStatus()` (`GET /api/v1/ai/status`) alongside existing `apiClient.members.getMyProfile()` / `updateMyProfile()`.
- **Android (`apps/android/`):** Verified compatible with existing `/api/v1/me/profile` contract; no breaking changes required.

---

## 8. AI Status Endpoint Behavior

`GET /api/v1/ai/status` (authenticated) now reports:
- `ai_enabled`, `user_ai_assist_enabled`, `effective_ai_available`, `external_ai_available`
- `multi_instance_accounting_scope` (`"database_persistent"` in FastAPI runtime)
- `configured_provider_categories` (e.g. `external_free_tier`, `mock_offline`)
- Per-provider `operational_available`, `cooldown_state`, `cooldown_remaining_seconds`, `last_cooldown_reason`, `requests_today`, `daily_limit`, `quota_exhausted`
- Per-task `available`, `unavailable_reason`, `allowed_providers`, `requests_today`, `daily_limit`, `quota_exhausted`, `in_cooldown`
- Never leaks secrets, never makes live external HTTP health probes, and never reports a provider as operational merely because an API key is configured.

---

## 9. Privacy Safeguards

- `PrivacyPolicyEnforcer` continues blocking `CONFIDENTIAL_PII` and `RESTRICTED_IDENTITY` from all external providers and redacting incidental phone/email/12-digit ID/key tokens.
- Identity-document filename guard added to intake OCR.
- Gemini API key moved from URL query string to `x-goog-api-key` header.
- Persistent DB tables store strictly sanitized operational counters and metadata (verified by automated migration column inspection).

---

## 10. Zero-Billing Safeguards

- `UNITECARE_AI_ENABLED=false`, `UNITECARE_AI_ALLOW_PAID_MODELS=false`, `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false`, `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false`, `UNITECARE_AI_ALLOW_MOCK_PROVIDER=false`.
- API key presence alone never enables any provider (`AI_ENABLED_PROVIDERS` explicit opt-in required).
- Dual allowlist validation (gateway `ModelRegistry` + global `AI_ALLOWED_MODELS` + per-provider allowlists).
- OpenRouter `"provider": {"allow_fallbacks": false}` + HTTP 402 & reroute rejection.
- Concurrency-safe PostgreSQL quota reservation prevents multi-worker overrun.

---

## 11. Test Results

All checks executed offline without external provider API keys or credits:

| Suite / Command | Result |
|---|---|
| `cd backend && uv run ruff check .` | **Passed** (0 errors) |
| `cd backend && uv run ruff format --check .` | **Passed** (294 files formatted) |
| `cd backend && uv run python -m compileall -q app` | **Passed** |
| `cd backend && uv run alembic heads` | **Passed** (`0020_ai_gateway_persistent_accounting (head)`) |
| `cd backend && uv run pytest tests/test_ai_gateway_foundation.py tests/test_ai_phase2_persistence_and_providers.py tests/test_unified_similarity_workflow.py tests/test_config.py tests/test_router_registration.py -v` | **49 passed** |
| `cd backend && uv run pytest` (12-file regression: AI, similarity, all migration chain tests, WP7 officer workspace, need requests, needs workflow, mobile volunteer) | **71 passed, 2 skipped** (2 PG-only tests skip when `TEST_DATABASE_URL` is unset) |
| `pnpm --filter @unitecare/api-client test` | **31 passed** |
| `pnpm --filter @unitecare/ngo-portal test` | **134 passed** |
| `pnpm --filter @unitecare/platform-admin test` | **21 passed** |
| `pnpm --filter @unitecare/android verify:react-compat` + `verify-autolinking.mjs` + `typecheck` + `test` | **Passed** (30/30 tests passed) |
| TypeScript `tsc --noEmit` (`api-client`, `ngo-portal`, `platform-admin`) | **Passed** |
| `pnpm --filter @unitecare/ngo-portal build` | **Passed** (41/41 pages) |
| `pnpm --filter @unitecare/platform-admin build` | **Passed** (15/15 pages) |

---

## 12. Files Changed

- **Backend AI Core & Persistence:** `backend/app/ai/__init__.py`, `backend/app/ai/accounting.py`, `backend/app/ai/dependencies.py`, `backend/app/ai/gateway.py`, `backend/app/ai/models.py`, `backend/app/ai/persistence.py`, `backend/app/ai/registry.py`, `backend/app/ai/schemas.py`, `backend/app/api/v1/ai.py`, `backend/app/core/config.py`
- **Provider Adapters:** `backend/app/ai/providers/__init__.py`, `backend/app/ai/providers/openai_compatible.py`, `backend/app/ai/providers/nvidia_nim.py`, `backend/app/ai/providers/groq.py`, `backend/app/ai/providers/cloudflare.py`, `backend/app/ai/providers/openrouter.py`, `backend/app/ai/providers/gemini.py`
- **Database Migration:** `backend/migrations/env.py`, `backend/migrations/versions/0020_ai_gateway_persistent_accounting.py`
- **Legacy Migration & Preference Enforcement:** `backend/app/needs_officer/intake.py`, `backend/app/needs_officer/matching.py`, `backend/app/needs_officer/matching_worker.py`, `backend/app/needs_officer/service.py`
- **Frontend & Shared API Client:** `packages/api-client/src/types.ts`, `packages/api-client/src/client.ts`, `apps/ngo-portal/src/lib/ai-preferences.ts`, `apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx`, `apps/ngo-portal/src/independent-reporter-verified-pool.test.tsx`
- **Tests:** `backend/tests/test_ai_phase2_persistence_and_providers.py`, `backend/tests/test_ai_gateway_foundation.py`, plus Alembic head updates in `test_auth_models_and_migration.py`, `test_auth_postgresql_integration.py`, `test_identity_migrations.py`, `test_organizations_models_and_migration.py`, `test_otp_migrations.py`, `test_wp7_needs_officer_workspace.py`
- **Configuration & Docs:** `backend/.env.example`, `docs/ai/AI_GATEWAY_ARCHITECTURE.md`, `docs/ai/AI_PROVIDER_CONFIGURATION.md`, `docs/ai/AI_PRIVACY_AND_ZERO_BILLING.md`, `docs/ai/AI_PHASE_ROADMAP.md`, `docs/ai/PHASE_2_COMPLETION_REPORT.md`

---

## 13. CI Results

- Local verification mirrored `.github/workflows/backend-ci.yml` and `.github/workflows/frontend-ci.yml` (Ruff check/format, `compileall`, Alembic single-head, pytest, API client/NGO Portal/Platform Admin/Android tests, TypeScript checks, and Next.js production builds).
- GitHub Actions CI runs automatically on push and PR against `main` (including full PostgreSQL 18 integration tests).

---

## 14. Pull Request URL & 15. Commit Hash

- **Pull Request URL:** https://github.com/UniteCare-Team/UniteCare/pull/61
- **Implementation Commit Hash:** `315a60ade75e7b6b6b5b2c7f4348d196ad25c436`

---

## 16. Rollback Procedure

1. **Immediate Runtime Kill Switch (0 downtime):** Ensure `UNITECARE_AI_ENABLED=false`, `UNITECARE_AI_ENABLED_PROVIDERS=[]`, and `UNITECARE_SEMANTIC_MATCHING_ENABLED=false`.
2. **Reversible Database Rollback:** Run `cd backend && uv run alembic downgrade 0019_need_officer_requests_field_intake` to cleanly drop `ai_usage_events`, `ai_provider_cooldowns`, and `ai_quota_counters`.
3. **Code Rollback:** Revert the Phase 2 merge commit on `main`.

---

## 17. Remaining Limitations

1. Live third-party provider HTTP endpoints (NVIDIA NIM, Groq, Cloudflare Workers AI, OpenRouter, Gemini) were tested strictly against mocked HTTP responses; live smoke testing requires explicit operational approval and backend-only free-tier credentials.
2. PostgreSQL `SELECT ... FOR UPDATE` multi-process concurrency was verified in code and via SQLite thread-concurrency tests locally; GitHub Actions Backend CI executes the full PostgreSQL 18 suite with `TEST_DATABASE_URL`.
3. Retention cleanup (`PersistentUsageAccountant.prune_old_records(retention_days=30)`) is implemented but not yet wired to a recurring cron job.
4. `FieldSubmission.ai_extraction_result` population and LLM-backed `drafts/assist` remain scoped for Phase 5.

---

## 18. Recommended Phase 3 Readiness

Before enabling Phase 3 (`need_matching_verification` in `matching_worker.py`):
1. Run `alembic upgrade head` in staging and verify `GET /api/v1/ai/status` reports `multi_instance_accounting_scope: "database_persistent"`.
2. Verify chosen free-tier provider accounts (Groq / NVIDIA NIM / OpenRouter free tier) in staging with explicit `AI_ALLOWED_MODELS` and conservative daily caps (`AI_PROVIDER_DAILY_REQUEST_LIMIT`, `AI_TASK_DAILY_REQUEST_LIMIT`).
3. Keep `AI_ALLOW_PAID_MODELS=false` and verify golden-set matching context-verification accuracy offline before any staging rollout.
