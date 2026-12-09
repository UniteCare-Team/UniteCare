# UniteCare AI Provider & Task Configuration Guide

## 1. Phase 1 Default Posture

By default in Phase 1:
- `UNITECARE_AI_ENABLED=false` — External AI gateway execution is **OFF**.
- `UNITECARE_AI_ALLOW_PAID_MODELS=false` — Paid models are strictly blocked.
- `UNITECARE_AI_ALLOW_BILLING_UPGRADE=false` — Automatic billing upgrades are forbidden (validated at startup).
- `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false` — Automatic credit purchases are forbidden (validated at startup).
- `UNITECARE_AI_ALLOW_MOCK_PROVIDER=false` — Mock provider is disabled by default and strictly forbidden in `staging` and `production` environments.
- `UNITECARE_AI_PROVIDER=local` and `UNITECARE_SEMANTIC_MATCHING_ENABLED=false` — Existing deterministic workflows remain active with $0 external cost.

---

## 2. Backend Environment Variables (Server-Side Only)

> [!CAUTION]
> Never place AI provider API keys in `apps/android/`, `apps/ngo-portal/`, `apps/platform-admin/`, `NEXT_PUBLIC_*` variables, git-tracked files, logs, or API error messages.

| Variable | Alias(es) | Default | Secret? | Purpose |
|---|---|---|---|---|
| `UNITECARE_AI_ENABLED` | `AI_ENABLED` | `false` | No | Master kill switch for the Unified AI Gateway and external Gemini calls |
| `UNITECARE_AI_ALLOW_PAID_MODELS` | `AI_ALLOW_PAID_MODELS` | `false` | No | Must stay `false` under UniteCare's strict zero-billing policy |
| `UNITECARE_AI_ALLOW_BILLING_UPGRADE` | `AI_ALLOW_BILLING_UPGRADE` | `false` | No | Validator rejects `true` to prevent billing upgrades |
| `UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE` | `AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE` | `false` | No | Validator rejects `true` to prevent auto credit top-ups |
| `UNITECARE_AI_ALLOW_MOCK_PROVIDER` | `AI_ALLOW_MOCK_PROVIDER` | `false` | No | Test/dev only; rejected in `staging`/`production` |
| `UNITECARE_AI_ENABLED_PROVIDERS` | `AI_ENABLED_PROVIDERS` | `[]` | No | JSON list of enabled provider IDs (e.g. `["groq"]`) |
| `UNITECARE_AI_ALLOWED_MODELS` | `AI_ALLOWED_MODELS` | `[]` | No | Explicit external model allowlist; when non-empty, unlisted external models are blocked |
| `UNITECARE_AI_ENABLED_TASKS` | `AI_ENABLED_TASKS` | `[]` | No | Optional task IDs to enable explicitly |
| `UNITECARE_AI_DISABLED_TASKS` | `AI_DISABLED_TASKS` | `[]` | No | Task IDs to force-disable regardless of registry default |
| `UNITECARE_AI_PROVIDER_DAILY_REQUEST_LIMIT` | `AI_PROVIDER_DAILY_REQUEST_LIMIT` | `200` | No | Per-process daily request cap per provider |
| `UNITECARE_AI_TASK_DAILY_REQUEST_LIMIT` | `AI_TASK_DAILY_REQUEST_LIMIT` | `100` | No | Per-process daily request cap per task |
| `UNITECARE_AI_MAX_INPUT_BYTES` | `AI_MAX_INPUT_BYTES` | `32768` | No | Global ceiling on serialized text input bytes |
| `UNITECARE_AI_MAX_OUTPUT_TOKENS` | `AI_MAX_OUTPUT_TOKENS` | `1024` | No | Global ceiling on completion output tokens |
| `UNITECARE_AI_COOLDOWN_SECONDS` | `AI_COOLDOWN_SECONDS` | `120` | No | Default circuit-breaker cooldown duration |
| `UNITECARE_AI_MAX_RETRIES` | `AI_MAX_RETRIES` | `1` | No | Maximum bounded retries on suitable transient failures |
| `UNITECARE_AI_PROVIDER` | `AI_PROVIDER` | `local` | No | Legacy intake/embedding provider selector (`local` or `gemini`) |
| `UNITECARE_AI_MODEL` | `AI_MODEL` | `null` | No | Optional legacy Gemini Vision OCR model |
| `UNITECARE_AI_EMBEDDING_MODEL` | `AI_EMBEDDING_MODEL` | `gemini-embedding-001` | No | Optional embedding model (retired models blocked) |
| `UNITECARE_SEMANTIC_MATCHING_ENABLED` | `SEMANTIC_MATCHING_ENABLED` | `false` | No | Enables optional embedding layer in `matching_worker.py` (also gated by `AI_ENABLED`) |
| `GEMINI_API_KEY` | `UNITECARE_GEMINI_API_KEY` | `null` | **Yes** | Backend-only Google Gemini API key |
| `NVIDIA_NIM_API_KEY` | `UNITECARE_NVIDIA_NIM_API_KEY` | `null` | **Yes** | Backend-only NVIDIA NIM API key (Phase 2) |
| `GROQ_API_KEY` | `UNITECARE_GROQ_API_KEY` | `null` | **Yes** | Backend-only Groq API key (Phase 2) |
| `CLOUDFLARE_AI_API_TOKEN` | `UNITECARE_CLOUDFLARE_AI_API_TOKEN` | `null` | **Yes** | Backend-only Cloudflare Workers AI token (Phase 2) |
| `CLOUDFLARE_ACCOUNT_ID` | `UNITECARE_CLOUDFLARE_ACCOUNT_ID` | `null` | **Yes** | Backend-only Cloudflare account ID (Phase 2) |
| `OPENROUTER_API_KEY` | `UNITECARE_OPENROUTER_API_KEY` | `null` | **Yes** | Backend-only OpenRouter API key (Phase 2 free `:free` routes only) |

---

## 3. Registered Task-Specific AI Clusters

| Task ID | Required Input Modalities | Primary Model (Candidate) | Fallback Sequence | Context Verification? | Enabled Default |
|---|---|---|---|---|---|
| `need_matching_verification` | `text`, `structured_json` | `llama-3.3-70b-versatile` (Groq) | `meta/llama-3.1-8b-instruct`, `meta-llama/llama-3.3-70b-instruct:free`, `mock-text-structured-v1` | **Yes (Mandatory)** | `True` (gated by `AI_ENABLED`) |
| `need_clustering_verification` | `text`, `structured_json` | `llama-3.3-70b-versatile` (Groq) | `meta/llama-3.1-8b-instruct`, `mock-text-structured-v1` | **Yes (Mandatory)** | `True` (gated by `AI_ENABLED`) |
| `ngo_document_understanding` | `text` | `gemini-2.5-flash` (Gemini) | `meta/llama-3.1-8b-instruct`, `mock-multimodal-vision-v1`, `mock-text-structured-v1` | No (Human review req.) | `True` (gated by `AI_ENABLED`) |
| `field_report_understanding` | `text` | `gemini-2.5-flash` (Gemini) | `llama-3.3-70b-versatile`, `mock-multimodal-vision-v1`, `mock-text-structured-v1` | No (Human review req.) | `True` (gated by `AI_ENABLED`) |
| `inventory_assistance` | `text`, `structured_json` | `meta/llama-3.1-8b-instruct` (NIM) | `@cf/meta/llama-3.1-8b-instruct`, `mock-text-structured-v1` | No (Human review req.) | `True` (gated by `AI_ENABLED`) |
| `multilingual_translation` | `text` | `@cf/meta/llama-3.1-8b-instruct` (CF) | `llama-3.3-70b-versatile`, `mock-text-structured-v1` | No (Human review req.) | `True` (gated by `AI_ENABLED`) |
| `text_summarization` | `text` | `meta/llama-3.1-8b-instruct` (NIM) | `@cf/meta/llama-3.1-8b-instruct`, `mock-text-structured-v1` | No (Human review req.) | `True` (gated by `AI_ENABLED`) |
| `image_document_ocr` | `image` | `gemini-2.5-flash` (Gemini) | `mock-multimodal-vision-v1` | No (Human review req.) | `True` (gated by `AI_ENABLED`) |
| `audio_speech_processing` | `audio` | `mock-audio-v1` | None | No (Human review req.) | `False` (Phase 7) |
| `semantic_embedding` | `text` -> `embedding` | `gemini-embedding-001` (Gemini) | `mock-embedding-v1` | No (Candidate retrieval only) | `True` (gated by `AI_ENABLED`) |

---

## 4. Provider Eligibility & Terms Notes

- **NVIDIA NIM & Groq:** Integrated via `OpenAICompatibleAdapter` foundation; require free-tier developer keys and explicit allowlisting in `AI_ENABLED_PROVIDERS` and `AI_ALLOWED_MODELS` in Phase 2 after verifying rate limits and terms.
- **Cloudflare Workers AI:** Reserved via `StubExternalProviderAdapter` for Phase 2 REST adapter implementation (`https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{model}`), bounded by free daily neuron quotas.
- **Google Gemini API:** Subject to free-tier data/terms review; existing direct calls in `intake.py` and `matching.py` are now gated by `AI_ENABLED` and will migrate into the gateway in Phase 2.
- **OpenRouter:** Only explicit `:free` model slugs (`is_free_tier_approved=True`, `is_paid=False`) are permitted; account credit top-up must remain disabled.
