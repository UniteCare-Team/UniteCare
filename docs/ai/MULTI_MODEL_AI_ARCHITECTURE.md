# UniteCare Multi-Provider, Multi-Model AI Architecture

## 1. Overview

UniteCare extends the existing **Unified AI Gateway** (`backend/app/ai/`) rather than introducing a second AI stack. Every AI request flows through one pipeline:

`task -> task/provider/model routing -> ModelRegistry & capability check -> zero-billing check -> PrivacyPolicyEnforcer -> persistent quota/cooldown -> AIProviderAdapter (official SDK) -> normalized AIResponse`

Supported live providers (all **disabled by default**):
1. **Groq** (`AIProviderId.GROQ`) — `openai` SDK against `https://api.groq.com/openai/v1`
2. **Google Gemini** (`AIProviderId.GEMINI`) — official `google-genai` SDK (`generateContent` & `embedContent`)
3. **OpenRouter** (`AIProviderId.OPENROUTER`) — `openai` SDK against `https://openrouter.ai/api/v1` (strict `:free` routes only, `allow_fallbacks: false`)
4. **NVIDIA API Catalog / NIM** (`AIProviderId.NVIDIA_NIM`, alias `nvidia`) — `openai` SDK against `https://integrate.api.nvidia.com/v1`
5. **Cloudflare Workers AI** (`AIProviderId.CLOUDFLARE_WORKERS_AI`) — existing REST adapter

---

## 2. NVIDIA Multi-Model Single-Key Architecture

NVIDIA API Catalog is implemented as **one provider adapter** (`NvidiaNimProviderAdapter`) using:
- **One API key:** `NVIDIA_API_KEY` (also accepts legacy `NVIDIA_NIM_API_KEY`)
- **One hosted base URL:** `NVIDIA_BASE_URL` (default `https://integrate.api.nvidia.com/v1`)
- **One enable flag:** `NVIDIA_ENABLED=false`
- **Multiple selectable catalog models:** Supplied per request (`model=request.model_id`) via the `openai` Python SDK.

### Curated NVIDIA Model Registry Entries (Verified 2026-12-10)

| Model ID | Type | Input Modalities | Output Modalities | Context Limit | Streaming | Structured JSON (`response_format`) | Reasoning Field | Pricing / Availability |
|---|---|---|---|---|---|---|---|---|
| `meta/llama-3.1-8b-instruct` | LLM | text, structured_json | text, structured_json | 131,072 | Yes | Yes (`json_object`) | No | `verified_free` / `available` |
| `meta/llama-3.3-70b-instruct` | LLM | text, structured_json | text, structured_json | 131,072 | Yes | Yes (`json_object`) | No | `verified_free` / `available` |
| `nvidia/nemotron-3-nano-30b-a3b` | LLM | text, structured_json | text, structured_json | 262,144 | Yes | Prompt-enforced (`response_format` disabled) | `reasoning_content` | `verified_free` / `available` |
| `nvidia/nemotron-3-super-120b-a12b` | LLM | text, structured_json | text, structured_json | 1,048,576 | Yes | Yes (`json_object`) | `reasoning_content` | `verified_free` / `available` |
| `openai/gpt-oss-20b` | LLM | text, structured_json | text, structured_json | 131,072 | Yes | Yes (`json_object`) | `reasoning_content` | `verified_free` / `available` |
| `openai/gpt-oss-120b` | LLM | text, structured_json | text, structured_json | 131,072 | Yes | Yes (`json_object`) | `reasoning_content` | `verified_free` / `available` |
| `nvidia/nemotron-3.5-super-vl-120b-a12b` | VLM | text, structured_json, image | text, structured_json | 1,048,576 | Yes | Prompt-enforced | `reasoning_content` | `unknown` / `requires_verification` (VLM extension point) |
| `deepseek-ai/deepseek-v4-flash` | LLM | text | text | 1,048,576 | No | No | No | `not_available` / `deprecated` (blocked) |

### Model Discovery & Limitations
- `NvidiaNimProviderAdapter.discover_hosted_models()` optionally calls `GET {NVIDIA_BASE_URL}/models` via `client.models.list()` with Bearer auth and safe error handling.
- It is **never** a prerequisite for normal execution, **never** queries `https://nvidia.com`, **never** auto-enables unverified or paid models, and treats the curated `ModelRegistry` as authoritative because hosted catalog `/v1/models` does not guarantee free-tier pricing or full catalog coverage.

### Hosted Catalog vs Self-Hosted NIM Isolation
- Initial configuration strictly uses the hosted NVIDIA API Catalog (`deployment_mode="hosted_catalog"`).
- Any future self-hosted NIM deployment uses isolated settings (`NVIDIA_SELF_HOSTED_ENABLED`, `NVIDIA_SELF_HOSTED_BASE_URL`, `NVIDIA_SELF_HOSTED_API_KEY`) and never inherits hosted API keys or assumptions.

---

## 3. Multi-Provider Model Registry & Task-Level Routing

- `ModelRegistry` stores specs keyed by `(provider_id, model_id)` so models sharing identical IDs across providers (e.g., `openai/gpt-oss-120b` on both Groq and NVIDIA) never collide.
- Task-level routing resolves candidates in strict precedence:
  1. `AIRequest.preferred_provider` / `AIRequest.preferred_model`
  2. `AI_TASK_ROUTING` (`{"<task_id>": {"provider": "...", "model": "..."}}`)
  3. `AI_TASK_MODEL_OVERRIDES` (`{"<task_id>": "<model_id>"}` or `"<provider>::<model_id>"`)
  4. Enabled provider `*_DEFAULT_MODEL` (for tasks allowing that provider)
  5. `TaskConfig.primary_model` and `TaskConfig.fallback_models`
- When `allow_fallback=False`, only the first selected candidate is attempted.

---

## 4. Reasoning Isolation & Privacy

- Inline `<think>...</think>` blocks, OpenAI-compatible `reasoning` / `reasoning_content` fields, and Gemini `part.thought == True` parts are stripped/ignored before `output_text` or `structured_output` leaves the adapter.
- `PrivacyPolicyEnforcer` continues blocking `CONFIDENTIAL_PII` and `RESTRICTED_IDENTITY`, removing forbidden PII fields, and scrubbing phone numbers, emails, national IDs, and API key tokens before any external request.
- All AI outputs remain non-authoritative drafts requiring `human_review_required=True`. `AI_IMPACT_SUMMARIZATION_ENABLED` remains `false`.

---

## 5. Controlled First Live Smoke-Test Procedure

1. Keep `AI_ENABLED=false` and `AI_IMPACT_SUMMARIZATION_ENABLED=false` in the backend environment.
2. Configure only the target backend secret (e.g., `NVIDIA_API_KEY`) directly in your deployment platform (Render Dashboard -> Environment -> Secret Files/Env Vars) or backend shell session — never in git or client bundles.
3. Enable **only** the single provider being tested (e.g., `NVIDIA_ENABLED=true`) and verify `GET /api/v1/ai/status` shows the provider configured & enabled while `ai_enabled` remains `false`.
4. Run **one** synthetic request using the protected CLI tool:
   ```bash
   cd backend
   uv run python -m scripts.ai_smoke_test \
     --provider nvidia \
     --model nvidia/nemotron-3-nano-30b-a3b
   ```
5. Inspect the JSON output (`success`, `provider_id`, `model_id`, `pricing_status`, `usage.latency_ms`, `usage.input_tokens`, `usage.output_tokens`, `error_category`).
6. Repeat for a second NVIDIA model using the **same** `NVIDIA_API_KEY`:
   ```bash
   uv run python -m scripts.ai_smoke_test \
     --provider nvidia \
     --model openai/gpt-oss-20b
   ```
7. Keep `AI_ENABLED=false` until operational approval is explicitly granted.
