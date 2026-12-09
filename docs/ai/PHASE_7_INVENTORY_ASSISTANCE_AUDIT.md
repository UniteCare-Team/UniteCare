# UniteCare Phase 7 Audit — Inventory Assistance & Catalog Grounding

**Audit Date:** 2026-12-09  
**Base Commit:** `1fb0fc9` (`origin/main`, PR #65 merged Phase 6)  
**Branch:** `feature/phase-7-inventory-assistance`

---

## 1. Existing Inventory, Catalog & AI Baseline Findings

### 1.1 `backend/app/needs_officer/catalog.py`
- Currently serves as the centralized, configuration-driven **Category & Skill Catalog** (`SKILL_CATALOG_DEFINITIONS`, `CATEGORY_SKILL_GROUPS`, `SKILL_CATALOG_BY_CODE`) via `GET /api/v1/needs-officer/reference/categories-skills`.
- Enforces deterministic skill validation via `validate_and_normalize_skills`.
- **Gap:** Contains no verified **Resource Item / Kit Catalog** yet; `CommunityNeed.required_resources` and `WorkOrderSummaryResponse` accept free-text `ResourceRequirementSchema(name, quantity, unit)` entries entered manually or deterministically estimated in `NeedsOfficerService.assist_need_draft_with_ai`.

### 1.2 Authoritative Stock vs. Need Resource Commitments
- `backend/app/lifecycle/domain/closure.py` defines `InventoryObligationChecker` (`Protocol`) for closure readiness, which is currently an unwired integration protocol with **no warehouse stock-balance database table, batch/expiry ledger, or live stock service** in the repository.
- `CommunityNeed.required_resources`, `NeedCollaboration.contributed_resources`, and `WorkOrderSummaryResponse` (`required_resources`, `contributed_resources`, `unmet_resources`) track **Need-level resource requirements and NGO collaboration commitments**, NOT live warehouse inventory stock.
- **Implication for Phase 7:** Any recommendation grounded in `catalog.py` must set `catalog_verified=True` and `stock_verified=False` (or clearly mark any supplied Need-level `contributed_resources` data as a non-live commitment snapshot). AI must never fabricate stock balances, expiry dates, batch IDs, prices, or availability guarantees.

### 1.3 Existing `inventory_assistance` Gateway Cluster (Phase 1–2)
- `TaskIdentifier.INVENTORY_ASSISTANCE = "inventory_assistance"` is already registered in `backend/app/ai/enums.py` and `backend/app/ai/registry.py` (primary `meta/llama-3.1-8b-instruct`, fallbacks `@cf/meta/llama-3.1-8b-instruct` and `mock-text-structured-v1`, `requires_structured_json=True`, `requires_human_review=True`, `data_classification=MINIMIZED_NON_PII`).
- `InventoryAssistanceInput` and `InventoryAssistanceOutput` in `backend/app/ai/schemas.py` and `MockAIProvider` in `backend/app/ai/providers/mock.py` are Phase 1 minimal placeholders lacking catalog-code grounding, compatibility checks, `catalog_verified` vs `stock_verified` separation, and prohibited stock-claim validation.

### 1.4 Authorization, Privacy & Feature Flags
- `NeedsOfficerAuthorizationResolver` (`backend/app/needs_officer/authorization.py`) enforces active verified NGO membership, officer permissions, and strict branch scoping (`allowed_branch_ids`), and `resolve_user_ai_assist_enabled` (`backend/app/ai/dependencies.py`) reads `worker_profiles.ai_assist_enabled`.
- `backend/app/core/config.py` includes dedicated feature flags for Phases 3–6 (`ai_matching_verification_enabled`, `ai_cluster_verification_enabled`, `ai_need_draft_assistance_enabled`, `ai_ngo_document_field_report_understanding_enabled`), all defaulting to `False`. Phase 7 requires `UNITECARE_AI_INVENTORY_ASSISTANCE_ENABLED=false`.

### 1.5 NGO Portal Integration Points
- `apps/ngo-portal/src/components/officer/NeedDraftEditor.tsx` (Section 6: "Recommended Supply Quantities & Units") and `apps/ngo-portal/src/components/officer/WorkOrderPane.tsx` (Final NGO Work Order resource planner inside `NeedInvestigationWorkspace.tsx`) are the exact operational workflows where Needs Officers define and review required supplies.
- Integrating a shared `InventoryAssistancePanel` into those existing operational views avoids creating a parallel standalone dashboard while keeping human officers in full control.

### 1.6 Database & Migration Assessment
- Current Alembic head: `0022_ai_cluster_context_verification` (single coherent head).
- `CommunityNeed.ai_provenance` (`JSON`, nullable) and `NeedsOfficerAuditLog` already exist for non-authoritative AI provenance and PII-free audit events.
- **Decision:** Zero new database migrations are required for Phase 7.
