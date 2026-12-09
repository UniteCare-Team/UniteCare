# UniteCare AI Architecture Phase Roadmap

This roadmap sequences UniteCare's task-specific, multimodal AI rollout while preserving existing deterministic rules, privacy boundaries, zero-billing limits, and human review authority.

---

## Phase 1 (Completed — PR #60): AI Inventory, Multimodal Framework & Unified AI Gateway
- Audited all existing AI integrations, deterministic algorithms, schemas, and client AI toggles (`PHASE_1_AI_INVENTORY.md`).
- Implemented `backend/app/ai/` inside the FastAPI modular monolith (`TaskRegistry`, `ModelRegistry`, `CapabilityProfile`, `PrivacyPolicyEnforcer`, `CooldownManager`, `UsageAccountant`, `MockAIProvider`, `UnifiedAIGateway`).
- Enforced `AI_ENABLED=false` default, zero-billing validators, and `GET /api/v1/ai/status`.
- Gated existing direct Gemini calls in `intake.py` and `matching.py` behind `settings.ai_enabled`.

---

## Phase 2 (Completed): Persistent Reliability, Free-Tier Providers, Gateway Migration & Preference Sync
- Added PostgreSQL-backed persistent quota accounting (`ai_quota_counters`, `ai_usage_events`) and cross-worker circuit-breaker cooldowns (`ai_provider_cooldowns`) via reversible Alembic migration `0020_ai_gateway_persistent_accounting`, with concurrency-safe `SELECT ... FOR UPDATE` quota reservation.
- Implemented live provider adapters behind `AIProviderAdapter`:
  - **NVIDIA NIM** (`NvidiaNimProviderAdapter`)
  - **Groq** (`GroqProviderAdapter`)
  - **Cloudflare Workers AI** (`CloudflareWorkersAIAdapter`, free daily neuron tier)
  - **OpenRouter** (`OpenRouterFreeProviderAdapter`, explicit `:free` allowlist + `allow_fallbacks: false`)
  - **Google Gemini** (`GeminiProviderAdapter`, `x-goog-api-key` header auth, multimodal OCR & semantic embeddings)
- Migrated legacy direct Gemini calls in `backend/app/needs_officer/intake.py` and `backend/app/needs_officer/matching.py` behind `UnifiedAIGateway` (preserving deterministic parsing and local Tesseract OCR first).
- Enforced `worker_profiles.ai_assist_enabled` on backend AI paths and synchronized NGO Portal AI preference with `/api/v1/me/profile` while maintaining full Android compatibility.
- Enhanced `GET /api/v1/ai/status` with safe per-provider operational health and per-task availability/quota/cooldown reporting.
- Kept production AI disabled by default (`AI_ENABLED=false`) and kept matching/clustering AI inactive.
- See `docs/ai/PHASE_2_COMPLETION_REPORT.md` for full verification details.

---

## Phase 3 (Next — Requires Controlled Approval): Need Matching & AI Context Verification
- Wire `TaskIdentifier.NEED_MATCHING_VERIFICATION` into `backend/app/needs_officer/matching_worker.py` **after** deterministic candidate retrieval:
  1. Deterministic 4-layer engine retrieves and scores candidate pairs.
  2. Privacy-minimized candidate context (`MatchingVerificationInput`) is dispatched to `UnifiedAIGateway.verify_matching_candidates(...)`.
  3. AI independently evaluates and returns `ContextVerificationStatus` (`supported`, `unsupported`, `insufficient_context`, `conflicting_context`, `needs_human_review`) plus supporting factors and limitations.
  4. Backend validates the output schema; only `supported` results with `human_review_required=True` may be presented as AI-assisted matches (mock bypass strictly forbidden).
  5. Needs Officers remain solely responsible for confirming or rejecting matches.

---

## Phase 4: Need Clustering & Group Context Verification
- Wire `TaskIdentifier.NEED_CLUSTERING_VERIFICATION` into suggested `AssessmentGroup` formation (`matching_worker.py`).
- Evaluate group-level cohesion and conflicting counts/locations/domains before surfacing `SYSTEM_SUGGESTED` clusters as AI-verified suggestions.
- Preserve existing finalized-group immutability and officer ownership rules.

---

## Phase 5: NGO Document & Field-Report Understanding
- Route `POST /api/v1/needs-officer/intake/extract` optional LLM field structuring through `field_report_understanding` (preserving deterministic regex/PDF/Tesseract baseline).
- Populate `FieldSubmission.ai_extraction_result` cleanly.
- Add optional non-authoritative `ngo_document_understanding` assistance for Platform Admin document review (never auto-approving NGOs or verifying legal identity).
- Optionally enhance `POST /api/v1/needs-officer/drafts/assist` via `text_summarization` / `field_report_understanding` while retaining full deterministic fallback.

---

## Phase 6: Inventory Assistance & Task-Specific Recommendations
- Activate `inventory_assistance` task cluster to suggest non-authoritative resource/kit breakdowns grounded strictly in verified item catalogs (`backend/app/needs_officer/catalog.py`) without hallucinating stock or quantities.

---

## Phase 7: Multilingual & Multimodal Task Expansion
- Activate `multilingual_translation` for minimized operational descriptions across English, Hindi, Bengali, and regional languages.
- Activate `audio_speech_processing` only where a compatible free-tier speech/audio model is configured and privacy-approved.
