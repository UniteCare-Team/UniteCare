# UniteCare — AI Provider Reality Repair & Zero-Billing Safety Report

**Audit & Repair Date:** 2026-12-10  
**Base Commit (`origin/main`):** `9e20608657b05527d330531151466f1fa706a517`  
**Maintenance Branch:** `fix/ai-provider-reality-zero-billing`  
**Global Operational AI Flag (`AI_ENABLED`):** `false` (unchanged; all per-task flags default `false`)  

---

## 1. Files Changed

- `backend/app/ai/enums.py` — Added `PricingStatus.TRIAL_ONLY` (`"trial_only"`).
- `backend/app/ai/schemas.py` — Reconciled `PricingStatus.TRIAL_ONLY` in `ModelSpec` (`is_free_tier_approved=False`, `is_paid=False`).
- `backend/app/core/config.py` — Added `ai_text_summarization_enabled`, `ai_image_document_ocr_enabled`, `cloudflare_enabled`, and `cloudflare_default_model` (all default `False` / `None`).
- `backend/app/ai/gateway.py` — Mapped `text_summarization` & `image_document_ocr` in `_TASK_SETTINGS_FLAGS`, enforced fail-closed `_is_task_enabled()` for unmapped tasks, resolved cross-provider `model_id` lookup collisions against `task.allowed_providers`, and wired `cloudflare_enabled` / `cloudflare_default_model`.
- `backend/app/ai/providers/groq.py` — Deprecated `llama-3.3-70b-versatile` & `llama-3.1-8b-instant`; restricted `DEFAULT_GROQ_APPROVED_MODELS` to `openai/gpt-oss-120b` (candidate requiring account verification).
- `backend/app/ai/providers/cloudflare.py` — Replaced deprecated `@cf/meta/llama-3.1-8b-instruct` with `@cf/meta/llama-3.1-8b-instruct-fast`; explicitly rejected `@cf/meta/llama-3.1-8b-instruct` and `@cf/meta/llama-3.1-8b-instruct-fp8`.
- `backend/app/ai/providers/nvidia_nim.py` — Added `meta/llama-3.1-8b-instruct` and `meta/llama-3.3-70b-instruct` to `DEPRECATED_NVIDIA_MODELS`; kept remaining active hosted catalog IDs blocked from zero-billing operational tasks as `TRIAL_ONLY`.
- `backend/app/ai/providers/openrouter.py` — Added retired `:free` routes to `DEPRECATED_OPENROUTER_FREE_MODELS`; cleared `DEFAULT_OPENROUTER_APPROVED_FREE_MODELS` until a live verified `:free` route is confirmed.
- `backend/app/ai/providers/gemini.py` — Deprecated `gemini-2.5-flash` (rerouted Dec 1, 2026); pinned `DEFAULT_GEMINI_APPROVED_MODELS` to `gemini-2.5-flash-lite` and `gemini-embedding-001`; implemented `thinking_budget=0` on bounded/structured requests for supported models (`ThinkingConfig(thinking_budget=0)` / `thinkingConfig.thinkingBudget=0`) and distinguished `MAX_TOKENS` / thinking token exhaustion from generic empty output.
- `backend/app/ai/registry.py` — Re-curated all 28 registered `ModelSpec` entries and repaired all 12 `TaskConfig` routing chains to eliminate retired, trial-only, unpinned rolling alias, and unverified models.
- `backend/app/ai/smoke_test.py` — Added direct `is_production` rejection and wired `reserve_quota` / `record_event` usage accounting cleanly.
- `backend/app/api/v1/ai.py` — Updated `STAGING_SMOKE_TEST_ALLOWLIST` strictly to `{gemini: "gemini-2.5-flash-lite", cloudflare_workers_ai: "@cf/meta/llama-3.1-8b-instruct-fast"}`.
- `backend/app/needs_officer/intake.py` — Checked `ai_image_document_ocr_enabled` and blocked `gemini-2.5-flash` in `_DEPRECATED_VISION_MODELS`.
- `backend/tests/test_ai_gateway_foundation.py`, `test_ai_multi_provider_multi_model.py`, `test_ai_phase2_persistence_and_providers.py`, `test_ai_pre_live_stabilization.py`, `test_ai_staging_smoke_test_api.py` — Updated outdated retired model references and added explicit task flags.
- `backend/tests/test_ai_provider_reality_zero_billing.py` — New regression suite verifying fail-closed task flags, retired/trial/unknown model blocking, `cloudflare_enabled` isolation, Gemini bounded thinking-budget behavior, direct production smoke block, quota accounting, and cookie/CSRF/AAL2 enforcement.
- `docs/ai/AI_PROVIDER_REALITY_AND_ZERO_BILLING.md` — This verification and remediation report.

---

## 2. Explicit Status Classification Definitions

- `VERIFIED_ACTIVE_FREE` — Active upstream model ID, working adapter, documented recurring $0 free tier with hard free-tier cap or non-billing mode; still blocked unless provider credentials are configured.
- `VERIFIED_ACTIVE_PAID` — Active upstream model requiring pay-as-you-go billing.
- `TRIAL_ONLY` — Uses finite promotional/developer trial credits rather than recurring $0 access (blocked under zero-billing policy).
- `DEPRECATED` — Retired, shut down, or upstream-deprecated endpoint (blocked at registry, gateway, and adapter levels).
- `UNAVAILABLE` — Disabled or unimplemented in the gateway.
- `REQUIRES_VERIFICATION` — Endpoint exists upstream, but free-tier permanence, pricing isolation, or pinned stability requires operator/live verification before activation.
- `NOT_CONFIGURED` — Required backend credentials or explicit enablement flag missing in deployment environment.

---

## 3. Provider-by-Provider Status

| Provider (`AIProviderId`) | Credential Env Vars Checked | Host Credential State | Provider Readiness |
|---|---|---|---|
| `mock` | None (dev/test offline stub) | N/A | **UNAVAILABLE** in staging/prod; offline test-only |
| `gemini` | `GEMINI_API_KEY` | **NOT_CONFIGURED** (Missing) | **NOT_CONFIGURED** (Adapter & pinned models ready; awaiting free AI Studio key) |
| `cloudflare_workers_ai` | `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_AI_API_TOKEN` | **NOT_CONFIGURED** (Missing) | **NOT_CONFIGURED** (Adapter & `-fast` model ready; `CLOUDFLARE_ENABLED=false`) |
| `groq` | `GROQ_API_KEY` | **NOT_CONFIGURED** (Missing) | **REQUIRES_VERIFICATION** / **NOT_CONFIGURED** (Llama 3.x shut down; `gpt-oss-120b` needs org Free Plan verification) |
| `nvidia_nim` | `NVIDIA_API_KEY` / `NVIDIA_NIM_API_KEY` | **NOT_CONFIGURED** (Missing) | **TRIAL_ONLY** / **NOT_CONFIGURED** (Finite 1,000–5,000 trial credits; ineligible for recurring zero-billing) |
| `openrouter` | `OPENROUTER_API_KEY` | **NOT_CONFIGURED** (Missing) | **DEPRECATED** / **NOT_CONFIGURED** (Previously registered `:free` routes retired upstream) |
| `local` | None | N/A | **UNAVAILABLE** at gateway (domain deterministic fallbacks only) |

---

## 4. Model-by-Model Status (All 28 Registered Models)

| Provider | Exact Model ID | Code Registry (`avail` / `pricing`) | Audit Status | Notes & Evidence |
|---|---|---|---|---|
| `mock` | `mock-text-structured-v1`, `mock-text-only-v1`, `mock-multimodal-vision-v1`, `mock-audio-v1`, `mock-embedding-v1` | `available` / `verified_free` | **UNAVAILABLE** (prod/staging) | Offline deterministic mocks for automated tests only. |
| `gemini` | `gemini-2.5-flash-lite` | `available` / `verified_free` | **VERIFIED_ACTIVE_FREE** (awaiting key) | Active pinned multimodal model (`1M` ctx, JSON, PDF/Image, `thinking_budget=0` supported). AI Studio Free Tier is $0 when no Cloud Billing account is linked (`https://ai.google.dev/gemini-api/docs/models`). |
| `gemini` | `gemini-embedding-001` | `available` / `verified_free` | **VERIFIED_ACTIVE_FREE** (awaiting key) | Active text embedding model (`2,048` in, Free Tier eligible in AI Studio; Paid $0.15/1M). |
| `gemini` | `gemini-flash-latest` | `requires_verification` / `unknown` | **REQUIRES_VERIFICATION** | Dynamic rolling alias; removed from task defaults per pinned-model policy. |
| `gemini` | `gemini-2.5-flash` | `deprecated` / `not_available` | **DEPRECATED** | Deprecated in Gemini Developer API; reroutes to Gemini 3.5 Flash-Lite starting Dec 1, 2026. |
| `gemini` | `gemini-2.0-flash`, `gemini-1.5-flash`, `gemini-1.5-pro`, `text-embedding-004` | `deprecated` / `not_available` | **DEPRECATED** | Shut down / retired upstream; blocked in `DEPRECATED_GEMINI_MODELS`. |
| `cloudflare_workers_ai` | `@cf/meta/llama-3.1-8b-instruct-fast` | `available` / `verified_free` | **VERIFIED_ACTIVE_FREE** (awaiting Workers Free key) | Active model (`response_format` JSON supported). Cloudflare grants 10,000 Neurons/day free on all plans; hard stop on Workers Free plan (`https://developers.cloudflare.com/workers-ai/models/`). |
| `cloudflare_workers_ai` | `@cf/meta/llama-3.1-8b-instruct` | `deprecated` / `not_available` | **DEPRECATED** | Base model deprecated upstream; blocked in `DEPRECATED_CLOUDFLARE_MODELS`. |
| `groq` | `openai/gpt-oss-120b` | `requires_verification` / `unknown` | **REQUIRES_VERIFICATION** | Active catalog model with Free Plan caps (30 RPM / 1K RPD / 8K TPM / 200K TPD, no credit card), but also pay-as-you-go Developer Plan ($0.15–$0.33/M in, $0.60–$0.71/M out); not assumed permanently free without verifying org billing tier. |
| `groq` | `llama-3.3-70b-versatile`, `llama-3.1-8b-instant` | `deprecated` / `not_available` | **DEPRECATED** | Shut down on Groq Free & Developer tiers Aug 16, 2026 (`404 model_not_found`); blocked in `DEPRECATED_GROQ_MODELS`. |
| `nvidia_nim` | `nvidia/nemotron-3-nano-30b-a3b`, `nvidia/nemotron-3-super-120b-a12b`, `nvidia/nemotron-3.5-super-vl-120b-a12b`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b` | `requires_verification` / `trial_only` | **TRIAL_ONLY** | Active on `build.nvidia.com`, but hosted developer catalog relies on finite trial credits (1,000–5,000), not recurring free access. |
| `nvidia_nim` | `meta/llama-3.1-8b-instruct`, `meta/llama-3.3-70b-instruct`, `deepseek-ai/deepseek-v4-flash` | `deprecated` / `not_available` | **DEPRECATED** | Free serverless Llama endpoints deprecated on `build.nvidia.com`; blocked in `DEPRECATED_NVIDIA_MODELS`. |
| `openrouter` | `nvidia/nemotron-3-super-120b-a12b:free`, `meta-llama/llama-3.3-70b-instruct:free` | `deprecated` / `not_available` | **DEPRECATED** | Both free routes retired/removed upstream; standard Llama 3.3 route is `VERIFIED_ACTIVE_PAID` and remains blocked. |

---

## 5. Key Security & Architecture Fixes

1. **Task Safety Fail-Closed Enforcement (`gateway.py`, `config.py`, `intake.py`):**
   - Added `ai_text_summarization_enabled` (`AI_TEXT_SUMMARIZATION_ENABLED`) and `ai_image_document_ocr_enabled` (`AI_IMAGE_DOCUMENT_OCR_ENABLED`), both `False` by default.
   - Mapped every `TaskIdentifier` (all 12 tasks) inside `_TASK_SETTINGS_FLAGS`.
   - Removed the fail-open `return task.enabled` / `ai_enabled_tasks` bypass in `_is_task_enabled()` so unmapped or unknown task IDs strictly fail closed (`TASK_DISABLED` / `TASK_NOT_FOUND`).
2. **Gemini Bounded-Output Correction (`gemini.py`):**
   - Added `thinking_budget=0` via `ThinkingConfig(thinking_budget=0)` (SDK path) and `thinkingConfig: {"thinkingBudget": 0}` (urllib path) ONLY for models verified to accept it (`gemini-2.5-flash-lite` or `supported_extra_params` containing `"thinking_budget"`) when `max_output_tokens <= 256`, `controlled_smoke_test`, or `requires_structured_json=True`.
   - Computed token usage before checking `not text_out` so `MAX_TOKENS` / thinking-token exhaustion emits a dedicated error message while valid non-empty responses are preserved.
3. **Cloudflare Explicit Enablement (`config.py`, `gateway.py`):**
   - Added `cloudflare_enabled` (`CLOUDFLARE_ENABLED` / `UNITECARE_CLOUDFLARE_ENABLED`) and `cloudflare_default_model` (defaults `False` / `None`) matching all other external providers.
4. **Staging Smoke-Test Hardening (`api/v1/ai.py`, `smoke_test.py`):**
   - Replaced all 5 obsolete entries in `STAGING_SMOKE_TEST_ALLOWLIST` with only the 2 active recurring-free candidates (`gemini:gemini-2.5-flash-lite`, `cloudflare_workers_ai:@cf/meta/llama-3.1-8b-instruct-fast`).
   - Added direct `cfg.is_production` rejection inside `run_controlled_provider_smoke_test()` and recorded smoke-test calls via `gw.accountant.reserve_quota` + `record_event`.

---

## 6. Automated & Live Verification Results

### Automated Checks (Executed Against PostgreSQL 18 After Final Code Edits)

- **Formatting & Linting (`uv run ruff format --check .` & `uv run ruff check .`):** Passed (`333 files already formatted`, zero lint errors).
- **Compilation & Alembic (`uv run python -m compileall -q app` & `uv run alembic heads`):** Passed cleanly, single migration head (`0025_mt07_assistance_delivery_and_impact (head)`).
- **Focused AI & MT-07 Suites (`tests/test_ai*.py` + `tests/test_mt07_assistance_delivery_and_impact.py` on PG18):** **138 passed, 0 failed, 0 skipped in 31.24s**:
  - Offline unit / gateway tests (Type A mocked stubs & DB-backed persistence): `114+` cases across `test_ai_gateway_foundation.py`, `test_ai_phase3..8`, `test_ai_pre_live_stabilization.py`, `test_ai_provider_reality_zero_billing.py`, `test_ai_staging_smoke_test_api.py`, and `test_mt07_assistance_delivery_and_impact.py`.
  - Mocked HTTP/SDK adapter tests (Type B real `openai` / `google-genai` / `urllib` adapters with `httpx2.MockTransport` & `urllib` stubs): `test_ai_multi_provider_multi_model.py` (`10/10`), `test_ai_phase2_persistence_and_providers.py` (`14/14`), and adapter cases in `test_ai_provider_reality_zero_billing.py` (`5/5`).
- **Full Backend Test Suite Run (PG18 prior to report creation, identical Python code):** **982 passed, 1 pre-existing intermittent failure** in `tests/test_mt07_assistance_delivery_and_impact.py::test_stage_f_and_g_end_to_end_delivery_verification_security_impact_and_ai` caused by a ~1-in-281 random UUIDv4 ending in 12 decimal digits colliding with `_NATIONAL_ID_12_RE` in `redact_pii_and_secrets()` (`'national_id'` in `privacy_redactions_applied`); that exact test passed `2/2` both before and after in `test_mt07_assistance_delivery_and_impact.py`.

### Live External Inference Status

- **Live external inference tests run:** **0** (**all live tests skipped**).
- **Reason:** No provider API keys (`GEMINI_API_KEY`, `CLOUDFLARE_AI_API_TOKEN` + `CLOUDFLARE_ACCOUNT_ID`, `GROQ_API_KEY`, `NVIDIA_API_KEY`, `OPENROUTER_API_KEY`) are present on this server (`env` and filesystem contain zero `.env` credentials), so zero-billing live execution conditions were not met. Mocked tests **do not** prove live upstream success.

---

## 7. Pricing Guardrails & Exact Manual Operator Instructions

### Provider Spend-Prevention Guardrails
- **Google Gemini Free Tier:** Guaranteed $0 **only when the API key belongs to a Google AI Studio project with NO Google Cloud Billing account linked** (Google enforces hard HTTP 429 limits when Free Tier RPM/RPD caps are reached). Note that Free Tier content may be reviewed/used by Google; keep `MINIMIZED_NON_PII` enforcement active.
- **Cloudflare Workers AI:** Guaranteed $0 for 10,000 Neurons/day **only on a Cloudflare Workers Free plan without an active Workers Paid subscription/overage** (Workers Paid bills $0.011 per 1,000 excess Neurons). Keep `AI_CLOUDFLARE_DAILY_REQUEST_LIMIT` conservative.
- **Groq:** Do not attach a payment method / Developer Plan upgrade if running free; `openai/gpt-oss-120b` requires manual org Free Plan verification before changing `ModelRegistry` from `REQUIRES_VERIFICATION`.
- **NVIDIA NIM:** Trial credits (`1,000` initial, up to `5,000`) will exhaust; keep disabled for recurring zero-billing production use.

### Operator Setup Checklist for Controlled Staging Verification (Keep `AI_ENABLED=false`)
1. Confirm the Google AI Studio project for your staging key has **no Cloud Billing account linked**, set `GEMINI_API_KEY=<secret>` and `GEMINI_ENABLED=true` in private staging backend env vars (keeping `AI_ENABLED=false`).
2. Or on a Cloudflare **Workers Free** account, set `CLOUDFLARE_ACCOUNT_ID=<id>`, `CLOUDFLARE_AI_API_TOKEN=<secret>`, and `CLOUDFLARE_ENABLED=true` (keeping `AI_ENABLED=false`).
3. As an AAL2-verified Platform Admin with valid session/CSRF cookies on `staging`, invoke `POST /api/v1/ai/smoke-test` with `{"provider_id": "gemini", "model_id": "gemini-2.5-flash-lite"}` and confirm `"success": true` and non-empty `output_preview`.
