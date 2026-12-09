# UniteCare Unified AI Gateway Architecture (Phase 1)

## 1. Architectural Principles

UniteCare's AI architecture is built directly inside the existing **FastAPI modular monolith** (`backend/app/ai/`) — without separate microservices, Docker containers, paid AI gateways, or mandatory Redis infrastructure.

Core guarantees enforced by design:

1. **Task-Specific AI Clusters (`TaskRegistry`)**: Each AI capability is modeled as an independent task cluster with its own primary model, fallback sequence, prompt template, input/output Pydantic schemas, timeout, retry policy, privacy classification, and human-review requirements. There is no universal model assumption.
2. **Multimodal Capability Routing (`CapabilityProfile` & `ModelRegistry`)**: Every registered model declares its supported input/output modalities (`text`, `structured_json`, `image`, `document_pdf`, `audio`, `embedding`). Before dispatching any request, the gateway verifies that the candidate model supports every modality required by both the task and attached payloads.
3. **Algorithm + AI Context Verification**: For need matching (`need_matching_verification`) and clustering (`need_clustering_verification`), deterministic algorithms may filter, score, and retrieve candidates, **never** publish final AI-assisted match recommendations on their own. The AI verification service must independently evaluate privacy-minimized candidate context and return a valid `ContextVerificationStatus` (`supported`, `unsupported`, `insufficient_context`, `conflicting_context`, or `needs_human_review`) with `human_review_required=True`.
4. **AI Is Assistance, Not Authority**: AI outputs are stored separately (`ai_provenance`, `intake_provenance`) from authoritative records and never autonomously approve NGOs, verify identities, accept volunteers/reporters, publish needs, confirm deliveries, or adjudicate fraud.
5. **Graceful Degradation to Manual Workflows**: Every failure category (`AI_DISABLED`, `USER_PREFERENCE_DISABLED`, `CAPABILITY_MISMATCH`, `PRIVACY_POLICY_BLOCKED`, `BILLING_POLICY_BLOCKED`, `PROVIDER_IN_COOLDOWN`, `QUOTA_EXHAUSTED`, `TIMEOUT`, `RATE_LIMITED`, etc.) returns a structured `AIResponse(success=False, fallback_to_manual=True)` so existing manual workflows continue uninterrupted.

---

## 2. Module Layout (`backend/app/ai/`)

```text
backend/app/ai/
├── __init__.py               # Public package exports
├── enums.py                  # Modality, DataClassification, ContextVerificationStatus, AIProviderId, AIErrorCategory, CooldownState, TaskIdentifier
├── exceptions.py             # Sanitized AIGatewayError hierarchy (never leaks keys/prompts)
├── schemas.py                # CapabilityProfile, ModelSpec, TaskConfig, AIRequest/AIResponse, Task Input/Output Pydantic schemas
├── privacy.py                # PrivacyPolicyEnforcer, PII/secret redaction & classification gate
├── accounting.py             # CooldownManager (circuit breaker) & UsageAccountant (lightweight telemetry/quota)
├── registry.py               # ModelRegistry & TaskRegistry with 10 task-specific cluster definitions
├── gateway.py                # UnifiedAIGateway, build_ai_gateway, verify_matching_candidates
├── dependencies.py           # FastAPI Depends() providers sharing process cooldown/accounting state
└── providers/
    ├── __init__.py
    ├── base.py               # AIProviderAdapter interface, ProviderRuntimeConfig, ProviderRegistry
    ├── mock.py               # Deterministic offline MockAIProvider (forbidden in staging/production)
    └── openai_compatible.py  # Reusable OpenAI-compatible adapter + Phase 2 external provider stubs
```

Endpoint exposed in Phase 1:
- `GET /api/v1/ai/status` (`backend/app/api/v1/ai.py`) — Authenticated read-only endpoint returning `AIGatewayStatusResponse` (global `ai_enabled`, canonical `worker_profiles.ai_assist_enabled`, zero-billing posture, provider health/cooldowns without secrets, and task metadata).

---

## 3. Request Routing & Verification Flow

Every `UnifiedAIGateway.execute(request)` call executes the following ordered checks:

1. **Global Kill Switch:** Verify `Settings.ai_enabled` is `True`.
2. **User Preference Check:** If `user_ai_assist_enabled is False`, reject with `USER_PREFERENCE_DISABLED`.
3. **Task Existence & Enablement:** Verify `task_id` exists in `TaskRegistry` and is enabled (honoring `ai_enabled_tasks` / `ai_disabled_tasks` overrides).
4. **Input Validation:** Validate `request.payload` against `task.input_schema`.
5. **Candidate Model Evaluation (Primary -> Fallback Sequence):** For each model in `[preferred_model, primary_model, *fallback_models]`:
   - Registered and not deprecated (`is_deprecated=False`)
   - Provider in `task.allowed_providers`
   - Strict zero-billing eligibility (`is_paid=False`, `is_free_tier_approved=True`, and in `AI_ALLOWED_MODELS` if configured)
   - Multimodal & structured-JSON compatibility (`CapabilityProfile.supports_all_modalities`)
   - Production safety: reject `MockAIProvider` in staging/production or when `ai_allow_mock_provider=False`
   - Privacy classification eligibility for both model and provider
   - Provider enabled & backend credentials configured
   - Circuit breaker not `OPEN` (`CooldownManager.is_in_cooldown`)
   - Per-provider and per-task daily quota not exhausted (`UsageAccountant.check_quota`)
6. **Privacy Boundary & Size Check:** Run `PrivacyPolicyEnforcer.enforce_and_minimize` right before dispatch.
7. **Bounded Execution & Retry:** Invoke adapter with bounded timeout (`min(task.timeout_seconds, settings.ai_request_timeout_seconds)`) and bounded retries only for suitable transient errors (`TIMEOUT`, `TRANSIENT_ERROR`), never retrying rate limits (`429`).
8. **Output Schema Validation:** Parse JSON and validate against `task.output_schema` (and enforce valid `ContextVerificationStatus` + `human_review_required=True` on verification tasks).
9. **Telemetry & Cooldown Update:** Record sanitized `UsageEvent` and reset or trip circuit breaker.

---

## 4. Multi-Instance Accounting & Cooldown Behavior

> [!IMPORTANT]
> Phase 1 stores quota counters and circuit-breaker cooldown records in **process-local memory** (`threading.Lock` inside `CooldownManager` and `UsageAccountant`).
> - In a single-worker deployment (such as Render Free Tier `--workers 1`), cooldowns and daily counters are consistent within that process until restart/spin-down.
> - When running multiple backend instances or workers, in-memory cooldowns and daily quota counters are **per-process and NOT globally shared**.
> - Moving to PostgreSQL-backed rate/quota buckets (reusing UniteCare's `auth/rate_limit.py` pattern) is planned for Phase 2 before multi-instance external AI activation.

---

## 5. Rollback Strategy

Phase 1 introduces additive modules (`backend/app/ai/`, `backend/app/api/v1/ai.py`) with **zero database migrations** and defaults `UNITECARE_AI_ENABLED=false`.

1. **Immediate Runtime Kill Switch:** Set `UNITECARE_AI_ENABLED=false` (or unset it) and `UNITECARE_SEMANTIC_MATCHING_ENABLED=false` in Render environment variables. Existing deterministic extraction, similarity matching, and manual workflows continue operating immediately.
2. **Code Rollback:** Revert the Phase 1 commit/PR or remove `ai_router` from `backend/app/api/v1/router.py` and the `if not settings.ai_enabled:` guards in `intake.py` / `matching.py` if reverting to prior behavior. No Alembic downgrade is needed.
