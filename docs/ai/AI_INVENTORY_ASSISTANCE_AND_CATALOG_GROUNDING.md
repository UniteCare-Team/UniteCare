# UniteCare Phase 7 — Inventory Assistance & Catalog Grounding Architecture

## 1. Purpose & Design

Phase 7 activates the `inventory_assistance` task-specific AI cluster (`TaskIdentifier.INVENTORY_ASSISTANCE`) to help authorized Needs Officers identify relevant verified catalog items and kits for an operational Need Draft, Field Submission, or Work Order—without ever fabricating warehouse stock balances, quantities, expiry dates, batch numbers, prices, or availability guarantees.

---

## 2. Authoritative Catalog Grounding (`backend/app/needs_officer/catalog.py`)

### 2.1 Verified Resource Item & Kit Catalog
`catalog.py` retains the centralized Category & Skill Catalog (`SKILL_CATALOG_DEFINITIONS`) and adds the canonical **Verified Resource Item & Kit Catalog** (`RESOURCE_CATALOG_VERSION = "2026.12.v1"`):
- `ResourceItemDefinition`: `code`, `label`, `category`, `default_unit`, `allowed_units`, `description`, `is_verified`, `is_active`, `requires_cold_chain`, `requires_clinical_oversight`, `incompatible_with`, `compatibility_notes`.
- `ResourceKitDefinition`: `code`, `label`, `category`, `default_unit`, `description`, `component_items: tuple[tuple[str, float, str], ...]`, `is_verified`, `is_active`, `compatibility_notes`.

### 2.2 Deterministic Filtering & Validation Pipeline
1. **Verified Catalog Filtering (`get_verified_resource_catalog`)**:
   - Excludes any item or kit where `is_active=False` or `is_verified=False`.
   - Excludes any kit referencing an inactive or unverified component item.
2. **Bounded Context Selection (`filter_candidate_catalog_for_context`)**:
   - Ranks verified entries deterministically by `NeedCategory` alignment and operational keyword overlap.
   - Caps total candidates sent to the gateway at `UNITECARE_AI_INVENTORY_ASSISTANCE_MAX_ITEMS` (default `12`), avoiding unnecessary full-catalog prompt bloat.
3. **Post-Gateway Grounding (`recommend_inventory_for_context` in `backend/app/needs_officer/inventory_assistance.py`)**:
   - Rejects any recommendation whose `catalog_code` is missing from the supplied verified candidates.
   - Restores canonical `label`, `default_unit` / `allowed_units`, `requires_cold_chain`, `requires_clinical_oversight`, and `kit_components` directly from `catalog.py`.
   - Strips AI-suggested `recommended_quantity` to `None` when source context lacks positive numeric beneficiary/item scale.
   - Computes pairwise `incompatible_with` conflicts across recommended items and surfaces `INCOMPATIBILITY_WARNING` alongside handling notes.

---

## 3. Catalog Verification vs. Stock Verification Separation

UniteCare does not currently maintain a live warehouse stock-balance ledger (`InventoryObligationChecker` in `lifecycle/domain/closure.py` is an unwired integration protocol). Accordingly:
- `catalog_verified` is `True` only for recommendations validated against active, verified entries in `catalog.py`.
- `stock_verified` is strictly `False` across Phase 7.
- If a `CommunityNeed` has `required_resources` or `NeedCollaboration` commitments, they are passed and returned strictly as `InventoryCommitmentSnapshotItem` (`snapshot_note = "need_commitment_snapshot_not_live_stock"`), never represented as live warehouse stock.
- `InventoryAssistanceOutput.has_prohibited_authority_or_stock_claims()` rejects AI outputs containing phrases such as `"in stock"`, `"stock verified"`, `"guaranteed available"`, `"warehouse balance"`, `"expiry date"`, `"batch number"`, `"lot number"`, `"unit price"`, `"already approved"`, or `"automatically dispatched"`.

---

## 4. Endpoints, API Client & NGO Portal Integration

### 4.1 Backend Endpoints (`backend/app/api/v1/needs_officer.py`)
- `GET /api/v1/needs-officer/reference/inventory-catalog`: Returns active, verified items & kits (`InventoryCatalogResponse`) strictly to authorized Needs Officers.
- `POST /api/v1/needs-officer/inventory/recommend`: Executes privacy checks, catalog filtering, `UnifiedAIGateway` routing (`TaskIdentifier.INVENTORY_ASSISTANCE`), post-gateway grounding, and returns `InventoryAssistanceResponse`.
- `NeedDraftDetailResponse` adds optional `inventory_assistance_stale`, `inventory_assistance_stale_reason`, and `inventory_assistance_provenance`.

### 4.2 Staleness Invalidation
- `compute_inventory_context_fingerprint` hashes the non-PII Need/submission fields, operational summary, and `compute_resource_catalog_fingerprint()`.
- Stored `CommunityNeed.ai_provenance["inventory_assistance"]` is invalidated proactively on `update_need_draft` and `correct_field_submission`, and checked live in `_build_draft_detail` against source changes, catalog fingerprint changes, and TTL (`ai_inventory_assistance_ttl_hours = 168`).

### 4.3 NGO Portal (`InventoryAssistancePanel.tsx`)
- Integrated inside Section 6 of `NeedDraftEditor.tsx` and inside `WorkOrderPane.tsx` (in `NeedInvestigationWorkspace.tsx`).
- Displays `Catalog Verified` and `Stock Not Checked (No Live Stock)` badges, compatibility/cold-chain/clinical-oversight warnings, missing-context notices, stale banners, and explicit human **"Add to Supply List"** buttons (never auto-mutating or reserving supplies).
