# UniteCare Unified AI Gateway Architecture (Phase 2)

## 1. Architectural Principles

UniteCare's AI architecture lives inside the existing **FastAPI modular monolith** (`backend/app/ai/`) and **PostgreSQL** database — without separate microservices, Docker containers, paid AI gateways, or mandatory Redis infrastructure.

Core guarantees enforced by design:

1. **Task-Specific AI Clusters (`TaskRegistry`)**: Each AI capability is modeled as an independent task cluster with its own primary model, fallback sequence, prompt template, input/output Pydantic schemas, timeout, retry policy, privacy classification, and human-review requirements. There is no universal model assumption.
2. **Multimodal Capability Routing (`CapabilityProfile` & `ModelRegistry`)**: Every registered model declares its supported input/output modalities (`text`, `structured_json`, `image`, `document_pdf`, `audio`, `embedding`). Before dispatching any request, the gateway verifies that the candidate model supports every modality required by both the task and attached payloads.
3. **Algorithm + AI Context Verification (Prepared, Inactive in Production)**: For need matching (`need_matching_verification`) and clustering (`need_clustering_verification`), deterministic algorithms filter, score, and retrieve candidates and **never** publish AI-assisted match recommendations on their own. Production activation remains deferred to Phases 3–4.
4. **AI Is Assistance, Not Authority**: AI outputs are stored separately (`ai_provenance`, `intake_provenance`) from authoritative records and never autonomously approve NGOs, verify identities, accept volunteers/reporters, publish needs, confirm deliveries, or adjudicate fraud.
5. **Graceful Degradation to Manual Workflows**: Every failure category (`AI_DISABLED`, `USER_PREFERENCE_DISABLED`, `CAPABILITY_MISMATCH`, `PRIVACY_POLICY_BLOCKED`, `BILLING_POLICY_BLOCKED`, `PROVIDER_IN_COOLDOWN`, `QUOTA_EXHAUSTED`, `TIMEOUT`, `RATE_LIMITED`, etc.) returns a structured `AIResponse(success=False, fallback_to_manual=True)` so existing manual workflows continue uninterrupted.

---

## 2. Module Layout (`backend/app/ai/`)

```text
backend/app/ai/
├── __init__.py               # Public package exports (including SQLAlchemy models)
├── enums.py                  # Modality, DataClassification, ContextVerificationStatus, AIProviderId, AIErrorCategory, CooldownState, TaskIdentifier
├── exceptions.py             # Sanitized AIGatewayError hierarchy (never leaks keys/prompts)
├── schemas.py                # CapabilityProfile, ModelSpec, TaskConfig, AIRequest/AIResponse, Status schemas
├── privacy.py                # PrivacyPolicyEnforcer, PII/secret redaction & classification gate
├── accounting.py             # Base CooldownManager & UsageAccountant (thread-safe in-memory fallback for isolated unit tests)
├── models.py                 # SQLAlchemy models: AIQuotaCounter, AIProviderCooldown, AIUsageEvent
├── persistence.py            # PostgreSQL-backed PersistentCooldownManager & PersistentUsageAccountant
├── registry.py               # ModelRegistry & TaskRegistry with 10 task-specific cluster definitions
├── gateway.py                # UnifiedAIGateway, build_ai_gateway, verify_matching_candidates
├── dependencies.py           # FastAPI Depends() providers, resolve_user_ai_assist_enabled, build_persistent_ai_gateway
└── providers/
    ├── __init__.py
    ├── base.py               # AIProviderAdapter interface, ProviderRuntimeConfig, ProviderRegistry
    ├── mock.py               # Deterministic offline MockAIProvider (forbidden in staging/production)
    ├── openai_compatible.py  # Shared OpenAI-compatible HTTP transport, Retry-After parser, error normalizer
    ├── nvidia_nim.py         # Live NVIDIA NIM adapter (https://integrate.api.nvidia.com/v1)
    ├── groq.py               # Live Groq adapter (https://api.groq.com/openai/v1)
    ├── cloudflare.py         # Live Cloudflare Workers AI REST adapter
    ├── openrouter.py         # Live OpenRouter explicit free-route adapter (allow_fallbacks=false)
    └── gemini.py             # Live Google Gemini REST adapter (generateContent & embedContent via x-goog-api-key)
```

Endpoint:
- `GET /api/v1/ai/status` (`backend/app/api/v1/ai.py`) — Authenticated read-only endpoint returning `AIGatewayStatusResponse` with global `ai_enabled`, canonical `worker_profiles.ai_assist_enabled`, `external_ai_available`, `multi_instance_accounting_scope` (`database_persistent`), per-provider `operational_available` / cooldown / quota status, and per-task availability & `unavailable_reason` without making live external probes or leaking secrets.

---

## 3. Persistent Accounting & Cooldown Architecture (Phase 2A)

Phase 2 replaces per-process in-memory accounting in production/runtime requests with three minimal PostgreSQL tables created by reversible Alembic migration `0020_ai_gateway_persistent_accounting`:

| Table | Purpose | Key Indexes & Constraints |
|---|---|---|
| `ai_quota_counters` | Concurrency-safe daily counters per `scope_type` (`provider`, `task`, `model`), `scope_key`, and UTC `window_date` | `UNIQUE(scope_type, scope_key, window_date)`, `ix_ai_quota_counters_window_date`, `ix_ai_quota_counters_scope_lookup`, non-negative check constraints |
| `ai_provider_cooldowns` | Cross-worker circuit-breaker state (`closed`, `open`, `half_open`), `consecutive_failures`, UTC `opened_until`, sanitized `last_reason` | `UNIQUE(cooldown_key)`, `ix_ai_provider_cooldowns_provider_id`, `ix_ai_provider_cooldowns_state_opened` |
| `ai_usage_events` | Sanitized operational telemetry (`request_id`, `task_id`, `provider_id`, `model_id`, `success`, `latency_ms`, token counts, flags, `error_category`, `created_at`) | `ix_ai_usage_events_created_at`, `ix_ai_usage_events_provider_created`, `ix_ai_usage_events_task_created` |

### Concurrency Safety & Restart Survival

1. **Atomic Pre-Call Quota Reservation (`PersistentUsageAccountant.reserve_quota`):** Before every upstream provider attempt, a short independent DB transaction inserts missing daily counter rows (`INSERT ... ON CONFLICT DO NOTHING` on PostgreSQL) and locks `(provider, task, model)` rows in canonical order with `SELECT ... FOR UPDATE`. If any cap is reached, the reservation fails cleanly and records a `quota_exhausted` event; otherwise `request_count` increments atomically and the transaction commits *before* the slow HTTP call executes.
2. **Wall-Clock UTC Cooldowns (`PersistentCooldownManager`):** Cooldown expiry (`opened_until`) uses timezone-aware UTC timestamps instead of process-local monotonic clocks, surviving worker restarts and coordinating across all workers/replicas.
3. **Zero Sensitive Data:** Prompts, payloads, beneficiary details, confidential outputs, and API keys are never stored in any column of these tables.

---

## 4. Legacy Gemini Migration Behind the Gateway (Phase 2)

Both legacy direct `urllib.request` Gemini integrations have been migrated behind `UnifiedAIGateway`:

1. **Intake Vision OCR (`backend/app/needs_officer/intake.py`):**
   - Step 1: Deterministic text / PDF text-stream extraction runs first.
   - Step 2: Local open-source Tesseract OCR runs before external AI OCR on images when available.
   - Step 3: External AI OCR runs only via `UnifiedAIGateway` (`TaskIdentifier.IMAGE_DOCUMENT_OCR`) when `AI_ENABLED=true`, canonical `worker_profiles.ai_assist_enabled` is `True`, privacy checks pass (filenames matching identity/KYC patterns are classified `RESTRICTED_IDENTITY` and blocked), and persistent quota/cooldown permit execution.
   - Step 4: Conflict warnings, `intake_provenance`, and `requires_human_confirmation=True` remain intact.
2. **Optional Semantic Embeddings (`backend/app/needs_officer/matching.py`, `matching_worker.py`):**
   - Deterministic 4-layer similarity (location, fuzzy trigram, rare keywords, local concept taxonomy) remains the authoritative baseline.
   - `fetch_optional_embedding` routes strictly through `UnifiedAIGateway` (`TaskIdentifier.SEMANTIC_EMBEDDING`), sharing PostgreSQL quota and cooldown tables via `matching_worker.py`, and degrades cleanly to `None` on any unavailability.

---

## 5. Fallback Policy

Provider fallback proceeds to the next model in `[preferred_model?, task_override?, primary_model, *fallback_models]` **only** if the candidate satisfies every gate independently:
- Registered, non-deprecated, `is_paid=False`, `is_free_tier_approved=True`, and in global/provider allowlists.
- Allowed for the task (`task.allowed_providers`), capability/modality-compatible, and privacy-eligible.
- Provider explicitly enabled with backend credentials configured, not in `OPEN` cooldown, and within its own daily provider quota AND the shared daily task quota.
- Fallback never bypasses a task-level quota cap, never switches to a paid route, and never uses `MockAIProvider` in `staging`/`production`.

---

## 6. Rollback Procedure

1. **Immediate Runtime Kill Switch (No Downgrade Needed):**
   - Set `UNITECARE_AI_ENABLED=false`, `UNITECARE_AI_ENABLED_PROVIDERS=[]`, and `UNITECARE_SEMANTIC_MATCHING_ENABLED=false`.
   - All deterministic parsing, local Tesseract OCR, deterministic 4-layer similarity matching, local draft synthesis, and manual workflows continue operating immediately.
2. **Database Migration Rollback (Reversible):**
   - Run `cd backend && uv run alembic downgrade 0019_need_officer_requests_field_intake` to cleanly drop `ai_usage_events`, `ai_provider_cooldowns`, and `ai_quota_counters` without affecting any existing UniteCare tables.
3. **Code Rollback:**
   - Revert the Phase 2 PR commit on `main`.
