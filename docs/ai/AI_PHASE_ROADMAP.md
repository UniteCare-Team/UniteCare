# UniteCare AI Architecture Phase Roadmap

This roadmap sequences UniteCare's task-specific, multimodal AI rollout after **Phase 1 (AI Inventory & Unified AI Gateway Foundation)** while preserving existing deterministic rules, privacy boundaries, zero-billing limits, and human review authority.

---

## Phase 1 (Completed Foundation): AI Inventory, Multimodal Framework & Unified AI Gateway
- Audit all existing AI integrations, deterministic algorithms, schemas, and client AI toggles (`PHASE_1_AI_INVENTORY.md`).
- Implement `backend/app/ai/` inside the FastAPI modular monolith (`TaskRegistry`, `ModelRegistry`, `CapabilityProfile`, `PrivacyPolicyEnforcer`, `CooldownManager`, `UsageAccountant`, `MockAIProvider`, `UnifiedAIGateway`).
- Enforce `AI_ENABLED=false` default, zero-billing validators, and `GET /api/v1/ai/status`.
- Gate existing direct Gemini calls in `intake.py` and `matching.py` behind `settings.ai_enabled`.

---

## Phase 2: Provider Adapters, Persistent Quota Accounting & Controlled Free-Tier Integration
- Implement and verify live free-tier adapters behind `AIProviderAdapter`:
  - `OpenAICompatibleAdapter` validation for **Groq**, **NVIDIA NIM**, and **OpenRouter (`:free` routes)**
  - Dedicated **Cloudflare Workers AI** REST adapter
  - Migrated **Gemini** gateway adapter (replacing direct `urllib.request` calls in `intake.py` and `matching.py`)
- Upgrade `UsageAccountant` / `CooldownManager` from process-local memory to PostgreSQL-backed sliding-window counters (reusing `backend/app/auth/rate_limit.py` patterns) so quotas and cooldowns remain consistent across restarts and multiple instances.
- Align NGO Portal AI preference toggle with `worker_profiles.ai_assist_enabled` and `GET /api/v1/ai/status` so web and Android share one canonical user preference.

---

## Phase 3: Need Matching & AI Context Verification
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
- Route `POST /api/v1/needs-officer/intake/extract` multimodal OCR/extraction through `field_report_understanding` and `image_document_ocr` gateway tasks (preserving deterministic regex/PDF/Tesseract baseline when AI is unavailable).
- Populate `FieldSubmission.ai_extraction_result` cleanly and enforce `worker_profiles.ai_assist_enabled` on AI-backed endpoints.
- Add optional non-authoritative `ngo_document_understanding` assistance for Platform Admin document review (never auto-approving NGOs or verifying legal identity).
- Upgrade `POST /api/v1/needs-officer/drafts/assist` to optionally enhance local non-PII synthesis using `text_summarization` / `field_report_understanding` while retaining full deterministic fallback.

---

## Phase 6: Inventory Assistance & Task-Specific Recommendations
- Activate `inventory_assistance` task cluster to suggest non-authoritative resource/kit breakdowns for approved or drafted community needs, grounded strictly in verified item catalogs (`backend/app/needs_officer/catalog.py`) without hallucinating stock or quantities.

---

## Phase 7: Multilingual & Multimodal Task Expansion
- Activate `multilingual_translation` for minimized operational descriptions across English, Hindi, Bengali, and regional languages.
- Activate `audio_speech_processing` only where a compatible free-tier speech/audio model is configured and privacy-approved.
- Expand `CapabilityProfile` checks for new modalities without redesigning the gateway core.

---

## Later Phases: Evaluation, Monitoring & Model Improvements
- Offline golden-set evaluation harnesses for matching verification accuracy, non-hallucination rates, and conflict detection.
- Aggregated admin telemetry dashboards (latency, fallback rates, cooldown frequency, free-tier headroom) built on sanitized `UsageEvent` logs.
- Controlled A/B or canary updates to task-specific `ModelSpec` assignments as free-tier provider offerings evolve.
