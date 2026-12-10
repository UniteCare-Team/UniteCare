# UniteCare AI Provider & Task Configuration Guide (Phase 2)

## 1. Default Safe Posture

By default across development, staging, and production:
- `UNITECARE_AI_ENABLED=false` — External AI gateway execution is **OFF**.
- `UNITECARE_AI_ALLOW_PAID_MODELS=false` — Paid models are strictly blocked (startup validator rejects `true` in `staging` and `production`).
- `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false` — Startup validator rejects `true`.
- `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false` — Startup validator rejects `true`.
- `UNITECARE_AI_ALLOW_MOCK_PROVIDER=false` — Disabled by default; startup validator forbids `true` in `staging` and `production`.
- `UNITECARE_AI_ENABLED_PROVIDERS=[]` — **Setting an API key alone NEVER enables a provider.** Operators must explicitly enable `AI_ENABLED=true`, list the provider in `AI_ENABLED_PROVIDERS`, and verify allowlisted models.
- `UNITECARE_AI_PROVIDER=local` and `UNITECARE_SEMANTIC_MATCHING_ENABLED=false` — Deterministic workflows remain active at \$0/month.

---

## 2. Backend Environment Variables (Server-Side Only)

> [!CAUTION]
> Never place AI provider API keys in `apps/android/`, `apps/ngo-portal/`, `apps/platform-admin/`, `NEXT_PUBLIC_*` variables, git-tracked files, logs, or API error messages. Use placeholder values in documentation and `.env.example`.

List-type variables accept either JSON arrays (`["groq","nvidia_nim"]`) or comma-separated strings (`groq,nvidia_nim`).

| Variable | Alias(es) | Default | Secret? | Purpose |
|---|---|---|---|---|
| `UNITECARE_AI_ENABLED` | `AI_ENABLED` | `false` | No | Master kill switch for Unified AI Gateway and migrated Gemini paths |
| `UNITECARE_AI_IMPACT_SUMMARIZATION_ENABLED` | `AI_IMPACT_SUMMARIZATION_ENABLED` | `false` | No | MT-07 Stage G impact summary gate (must remain `false`) |
| `GROQ_ENABLED` | `UNITECARE_GROQ_ENABLED` | `false` | No | Per-provider enable flag for Groq |
| `GEMINI_ENABLED` | `UNITECARE_GEMINI_ENABLED` | `false` | No | Per-provider enable flag for Google Gemini |
| `OPENROUTER_ENABLED` | `UNITECARE_OPENROUTER_ENABLED` | `false` | No | Per-provider enable flag for OpenRouter |
| `NVIDIA_ENABLED` | `UNITECARE_NVIDIA_ENABLED`, `NVIDIA_NIM_ENABLED` | `false` | No | Per-provider enable flag for NVIDIA API Catalog |
| `GROQ_BASE_URL` | `UNITECARE_GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | No | Groq OpenAI-compatible base URL |
| `GROQ_DEFAULT_MODEL` | `UNITECARE_GROQ_DEFAULT_MODEL` | `null` | No | Optional default Groq model ID |
| `GEMINI_DEFAULT_MODEL` | `UNITECARE_GEMINI_DEFAULT_MODEL` | `null` | No | Optional default Gemini model ID |
| `OPENROUTER_BASE_URL` | `UNITECARE_OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | No | OpenRouter OpenAI-compatible base URL |
| `OPENROUTER_DEFAULT_MODEL` | `UNITECARE_OPENROUTER_DEFAULT_MODEL` | `null` | No | Optional default OpenRouter `:free` model ID |
| `NVIDIA_BASE_URL` | `UNITECARE_NVIDIA_BASE_URL`, `NVIDIA_NIM_BASE_URL` | `https://integrate.api.nvidia.com/v1` | No | NVIDIA API Catalog hosted base URL |
| `NVIDIA_DEFAULT_MODEL` | `UNITECARE_NVIDIA_DEFAULT_MODEL`, `NVIDIA_NIM_DEFAULT_MODEL` | `null` | No | Optional default NVIDIA catalog model ID |
| `NVIDIA_SELF_HOSTED_ENABLED` | `UNITECARE_NVIDIA_SELF_HOSTED_ENABLED` | `false` | No | Isolated toggle for future self-hosted NIM (never shares hosted credentials) |
| `NVIDIA_SELF_HOSTED_BASE_URL` | `UNITECARE_NVIDIA_SELF_HOSTED_BASE_URL` | `null` | No | Explicit base URL required if self-hosted NIM is enabled |
| `NVIDIA_SELF_HOSTED_API_KEY` | `UNITECARE_NVIDIA_SELF_HOSTED_API_KEY` | `null` | **Yes** | Isolated credential for future self-hosted NIM |
| `UNITECARE_AI_ALLOW_PAID_MODELS` | `AI_ALLOW_PAID_MODELS` | `false` | No | Must stay `false` under strict zero-billing policy |
| `UNITECARE_AI_ALLOW_BILLING_UPGRADE` | `AI_ALLOW_BILLING_UPGRADE` | `false` | No | Validator rejects `true` |
| `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE` | `AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE` | `false` | No | Validator rejects `true` |
| `UNITECARE_AI_ALLOW_MOCK_PROVIDER` | `AI_ALLOW_MOCK_PROVIDER` | `false` | No | Local test/dev only; rejected in `staging`/`production` |
| `UNITECARE_AI_ENABLED_PROVIDERS` | `AI_ENABLED_PROVIDERS` | `[]` | No | Explicitly enabled provider IDs (`nvidia_nim` / `nvidia`, `groq`, `cloudflare_workers_ai`, `openrouter`, `gemini`) |
| `UNITECARE_AI_ALLOWED_MODELS` | `AI_ALLOWED_MODELS` | `[]` | No | Global external model allowlist; when non-empty, unlisted external models are blocked |
| `UNITECARE_AI_DISABLED_MODELS` | `AI_DISABLED_MODELS` | `[]` | No | Explicit list of model IDs to disable without changing code |
| `UNITECARE_AI_NVIDIA_NIM_ALLOWED_MODELS` | `AI_NVIDIA_NIM_ALLOWED_MODELS` | `[]` | No | Optional NVIDIA Catalog model allowlist override (defaults to verified free dev models) |
| `UNITECARE_AI_GROQ_ALLOWED_MODELS` | `AI_GROQ_ALLOWED_MODELS` | `[]` | No | Optional Groq model allowlist override |
| `UNITECARE_AI_CLOUDFLARE_ALLOWED_MODELS` | `AI_CLOUDFLARE_ALLOWED_MODELS` | `[]` | No | Optional Cloudflare `@cf/...` model allowlist override |
| `UNITECARE_AI_OPENROUTER_ALLOWED_MODELS` | `AI_OPENROUTER_ALLOWED_MODELS` | `[]` | No | Optional OpenRouter explicit `:free` route allowlist (unrestricted routers always blocked) |
| `UNITECARE_AI_GEMINI_ALLOWED_MODELS` | `AI_GEMINI_ALLOWED_MODELS` | `[]` | No | Optional Gemini allowlist override (retired models always blocked) |
| `UNITECARE_AI_ENABLED_TASKS` | `AI_ENABLED_TASKS` | `[]` | No | Optional task IDs to enable explicitly |
| `UNITECARE_AI_DISABLED_TASKS` | `AI_DISABLED_TASKS` | `[]` | No | Task IDs to force-disable regardless of registry default |
| `UNITECARE_AI_TASK_MODEL_OVERRIDES` | `AI_TASK_MODEL_OVERRIDES` | `{}` | No | JSON map `{task_id: model_id}` overriding primary model (still validated against registry/allowlist/capabilities) |
| `UNITECARE_AI_TASK_ROUTING` | `AI_TASK_ROUTING`, `AI_MODEL_ROUTING` | `{}` | No | JSON map `{task_id: {"provider": "...", "model": "..."}}` for task-level provider/model routing |
| `UNITECARE_AI_PROVIDER_DAILY_REQUEST_LIMIT` | `AI_PROVIDER_DAILY_REQUEST_LIMIT` | `200` | No | Default persistent daily request cap per provider |
| `UNITECARE_AI_NVIDIA_NIM_DAILY_REQUEST_LIMIT` | `AI_NVIDIA_NIM_DAILY_REQUEST_LIMIT` | `null` | No | Optional NVIDIA NIM daily cap override |
| `UNITECARE_AI_GROQ_DAILY_REQUEST_LIMIT` | `AI_GROQ_DAILY_REQUEST_LIMIT` | `null` | No | Optional Groq daily cap override |
| `UNITECARE_AI_CLOUDFLARE_DAILY_REQUEST_LIMIT` | `AI_CLOUDFLARE_DAILY_REQUEST_LIMIT` | `null` | No | Optional Cloudflare daily cap override |
| `UNITECARE_AI_OPENROUTER_DAILY_REQUEST_LIMIT` | `AI_OPENROUTER_DAILY_REQUEST_LIMIT` | `50` | No | Conservative daily cap matching OpenRouter's free 50 RPD tier |
| `UNITECARE_AI_GEMINI_DAILY_REQUEST_LIMIT` | `AI_GEMINI_DAILY_REQUEST_LIMIT` | `null` | No | Optional Gemini daily cap override |
| `UNITECARE_AI_TASK_DAILY_REQUEST_LIMIT` | `AI_TASK_DAILY_REQUEST_LIMIT` | `100` | No | Persistent daily request cap per task |
| `UNITECARE_AI_MAX_INPUT_BYTES` | `AI_MAX_INPUT_BYTES` | `32768` | No | Global ceiling on serialized text input bytes |
| `UNITECARE_AI_MAX_OUTPUT_TOKENS` | `AI_MAX_OUTPUT_TOKENS` | `1024` | No | Global ceiling on completion output tokens |
| `UNITECARE_AI_MULTILINGUAL_ADDITIONAL_LANGUAGES` | `AI_MULTILINGUAL_ADDITIONAL_LANGUAGES` | `[]` | No | Optional regional translation language codes (JSON array or comma-separated string) |
| `UNITECARE_AI_REQUEST_TIMEOUT_SECONDS` | `AI_REQUEST_TIMEOUT_SECONDS` | `8.0` | No | Per-request HTTP timeout ceiling (bounded `0.1`–`30.0` seconds) |
| `UNITECARE_AI_COOLDOWN_SECONDS` | `AI_COOLDOWN_SECONDS` | `120` | No | Default persistent cooldown window |
| `UNITECARE_AI_COOLDOWN_FAILURE_THRESHOLD` | `AI_COOLDOWN_FAILURE_THRESHOLD` | `3` | No | Consecutive transient failures before opening circuit |
| `UNITECARE_AI_MAX_RETRIES` | `AI_MAX_RETRIES` | `1` | No | Maximum bounded retries on suitable transient failures (never retries 429/402) |
| `UNITECARE_AI_PROVIDER` | `AI_PROVIDER` | `local` | No | Legacy Gemini compatibility flag (`local` or `gemini`) |
| `UNITECARE_AI_MODEL` | `AI_MODEL` | `null` | No | Optional Gemini Vision OCR model (routed through gateway) |
| `UNITECARE_AI_EMBEDDING_MODEL` | `AI_EMBEDDING_MODEL` | `gemini-embedding-001` | No | Optional semantic embedding model (routed through gateway) |
| `UNITECARE_SEMANTIC_MATCHING_ENABLED` | `SEMANTIC_MATCHING_ENABLED` | `false` | No | Enables optional embedding layer in `matching_worker.py` (requires `AI_ENABLED=true`) |
| `NVIDIA_API_KEY` | `UNITECARE_NVIDIA_API_KEY`, `NVIDIA_NIM_API_KEY` | `null` | **Yes** | Backend-only single NVIDIA API key shared across all curated NVIDIA catalog models |
| `GROQ_API_KEY` | `UNITECARE_GROQ_API_KEY` | `null` | **Yes** | Backend-only Groq API key |
| `CLOUDFLARE_ACCOUNT_ID` | `UNITECARE_CLOUDFLARE_ACCOUNT_ID` | `null` | **Yes** | Backend-only Cloudflare Account ID |
| `CLOUDFLARE_AI_API_TOKEN` | `UNITECARE_CLOUDFLARE_AI_API_TOKEN` | `null` | **Yes** | Backend-only Cloudflare Workers AI API token |
| `OPENROUTER_API_KEY` | `UNITECARE_OPENROUTER_API_KEY` | `null` | **Yes** | Backend-only OpenRouter API key |
| `OPENROUTER_HTTP_REFERER` | `UNITECARE_AI_OPENROUTER_SITE_URL`, `AI_OPENROUTER_SITE_URL` | `null` | No | Optional non-secret `HTTP-Referer` attribution header (never hardcoded) |
| `OPENROUTER_APP_TITLE` | `UNITECARE_AI_OPENROUTER_APP_NAME`, `AI_OPENROUTER_APP_NAME` | `null` | No | Optional non-secret `X-Title` attribution header (never hardcoded) |
| `GEMINI_API_KEY` | `UNITECARE_GEMINI_API_KEY` | `null` | **Yes** | Backend-only Google Gemini API key (sent via `x-goog-api-key` header) |

---

## 3. Verified Provider API & Free-Tier Eligibility Notes

Free-tier provider quotas and terms are controlled by each third-party vendor and are **not permanent or guaranteed**. Always verify live account limits in each provider console before enabling in any environment.

1. **NVIDIA API Catalog / NIM (`https://integrate.api.nvidia.com/v1/chat/completions`)**
   - **Auth:** `Authorization: Bearer <NVIDIA_API_KEY>` (single key shared across all catalog models).
   - **Verified Terms & Limits:** Free hosted endpoints on `build.nvidia.com` are tied to the NVIDIA Developer Program without requiring a credit card, with dynamic unpublished rate limits (~40 RPM on common models). **Important:** NVIDIA's free hosted tier is restricted to **prototyping, development, testing, and research** — not unlimited commercial production.
   - **Default Allowlist:** `meta/llama-3.1-8b-instruct`, `meta/llama-3.3-70b-instruct`, `nvidia/nemotron-3-nano-30b-a3b`, `nvidia/nemotron-3-super-120b-a12b`, `openai/gpt-oss-20b`, `openai/gpt-oss-120b` (`deepseek-ai/deepseek-v4-flash` is deprecated/blocked; `nvidia/nemotron-3.5-super-vl-120b-a12b` is prepared as a VLM extension point pending account/free-tier verification).
2. **Groq (`https://api.groq.com/openai/v1/chat/completions`)**
   - **Auth:** `Authorization: Bearer <GROQ_API_KEY>`.
   - **Verified Terms & Limits:** No credit card required for the free tier. Quotas are enforced per-model at the organization level (RPM, RPD, TPM, TPD; e.g., `openai/gpt-oss-120b` free tier lists 30 RPM, 1,000 RPD, 8,000 TPM, 200,000 TPD). Adapter parses `Retry-After` and `x-ratelimit-reset-*` headers into persistent cooldowns.
   - **Default Allowlist:** `llama-3.3-70b-versatile`, `llama-3.1-8b-instant`, `openai/gpt-oss-120b`.
3. **Cloudflare Workers AI (`https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model_id}`)**
   - **Auth:** `Authorization: Bearer <CLOUDFLARE_AI_API_TOKEN>` with backend-only `CLOUDFLARE_ACCOUNT_ID`.
   - **Verified Terms & Limits:** Includes **10,000 free Neurons/day** on all plans. On the **Workers Free plan**, exceeding 10,000 Neurons/day triggers a hard limit failure without billing. **Caution:** On a **Workers Paid plan**, overages are billed (\$0.011 per 1,000 Neurons). Under UniteCare's zero-billing policy, keep Cloudflare Workers AI disabled unless the Cloudflare account is verified on the Free plan with conservative `AI_CLOUDFLARE_DAILY_REQUEST_LIMIT`.
   - **Default Allowlist:** `@cf/meta/llama-3.1-8b-instruct`.
4. **OpenRouter (`https://openrouter.ai/api/v1/chat/completions`)**
   - **Auth:** `Authorization: Bearer <OPENROUTER_API_KEY>`.
   - **Verified Terms & Limits:** Free `:free` model routes are capped at **20 RPM** and **50 RPD** for accounts with < \$10 lifetime credits (failed attempts count toward daily limits).
   - **Zero-Billing Hardening:** Adapter rejects unrestricted routers (`openrouter/free`, `openrouter/auto`), refuses any model not in the explicit approved allowlist (suffix `:free` alone is insufficient), sends `"provider": {"allow_fallbacks": false}` without a `models` fallback array, rejects HTTP 402 with `AIBillingPolicyError`, and verifies the returned response `model` field against the allowlist.
   - **Default Allowlist:** `nvidia/nemotron-3-super-120b-a12b:free`, `meta-llama/llama-3.3-70b-instruct:free`.
5. **Google Gemini (`https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent` / `:embedContent`)**
   - **Auth:** `x-goog-api-key: <GEMINI_API_KEY>` HTTP header via `google-genai` SDK (never placed in URL query strings).
   - **Safety & Privacy:** Retired models (`gemini-2.0-flash`, `gemini-1.5-*`, `text-embedding-004`, `embedding-001`) are explicitly blocked. Google AI Studio free tier inputs/outputs may be reviewed or used for product improvement outside EEA/UK/CH; initial tests must use synthetic data only.
   - **Default Allowlist:** `gemini-flash-latest`, `gemini-2.5-flash`, `gemini-embedding-001`.

---

## 4. Model Allowlist Onboarding Process

To add a new free-tier model without touching application business logic:
1. Verify current free-tier pricing, rate limits, and data/privacy terms in official vendor documentation.
2. Register a `ModelSpec` in `backend/app/ai/registry.py` with accurate `CapabilityProfile`, `is_free_tier_approved=True`, and `is_paid=False`.
3. Add the model ID to the provider adapter's allowlist (or `UNITECARE_AI_<PROVIDER>_ALLOWED_MODELS`) and `UNITECARE_AI_ALLOWED_MODELS` in deployment config.
4. Assign it to a specific task cluster (via `TaskRegistry` or `UNITECARE_AI_TASK_MODEL_OVERRIDES`) only if modalities and output format match.

---

## 5. Local Development & Production Deployment Guidance

- **Local Development (Offline / Zero-Cost):** Keep `UNITECARE_AI_ENABLED=false` (default) or enable `UNITECARE_AI_ALLOW_MOCK_PROVIDER=true` with `UNITECARE_AI_ENABLED=true` in `development`/`test` only.
- **Database Migration Deployment:** Run `cd backend && uv run alembic upgrade head` (applies AI migrations `0020_ai_gateway_persistent_accounting`, `0021_ai_matching_context_verification`, and `0022_ai_cluster_context_verification`; current single head is `0022_ai_cluster_context_verification`). For Phase 3–8 per-task feature flags and current audit findings, see `docs/ai/UNITECARE_AI_COMPLETION_AUDIT.md`.
- **Production Posture:** Keep `UNITECARE_AI_ENABLED=false` and `UNITECARE_AI_ENABLED_PROVIDERS=[]` until explicit operational approval and live free-tier account verification are completed. Do not overwrite existing production environment secrets.
