# UniteCare Phase 7 — Inventory Privacy, Authorization & Authority Boundaries

## 1. Strict Backend Authorization

All Phase 7 endpoints enforce authorization on the backend (`NeedsOfficerAuthorizationResolver`, `backend/app/needs_officer/authorization.py`), never relying on UI-only checks:

1. **Authentication & Account Status:** Unauthenticated callers receive HTTP `401`. Restricted accounts are blocked by `enforce_unrestricted(ctx)` (`403`).
2. **Active Verified NGO & Officer Permission:** `enforce_officer_workspace_access(ctx)` verifies an active, verified NGO membership with Needs Officer workspace privileges. Volunteers, independent reporters, donors, and non-members receive HTTP `403`.
3. **Organization & Branch Isolation:**
   - When `need_id` or `submission_id` is provided, `enforce_entity_scope(ctx, ...)` enforces exact organization and branch ownership (`403` on cross-NGO or cross-branch access).
   - When `branch_id` is provided directly, `resolve_branch_for_write(ctx, branch_id)` rejects branches outside `ctx.allowed_branch_ids` (`403`).
4. **Canonical User AI Preference:** `resolve_user_ai_assist_enabled(db, principal.user_id)` honors `worker_profiles.ai_assist_enabled`. When `False`, AI execution is skipped (`ai_availability_state = "user_preference_disabled"`, 0 gateway calls).

---

## 2. Privacy & Data Minimization

Before calling `UnifiedAIGateway`:
- **Excluded Source Fields:** Beneficiary contact names, phone numbers, email addresses, private street `address_line`, `beneficiary_family_info`, internal `review_notes`, identity documents, and attachment binaries are **never** included in `InventoryAssistanceInput`.
- **Restricted Marker Blocking (`_contains_privacy_restricted_content`):** Operational summaries or linked `FieldSubmission` records containing identity/medical markers (e.g., Aadhaar, passport, PAN, medical record number, HIV markers) trigger `InventoryAssistanceState.PRIVACY_BLOCKED` **before** gateway dispatch (0 AI calls).
- **Redaction:** Incidental phone numbers, email addresses, 12-digit IDs, and key prefixes are scrubbed via `redact_pii_and_secrets`.
- **PII-Free Auditing:** `NeedsOfficerService._record_audit` records `inventory.ai_assistance_evaluated` containing only non-PII metadata (`category`, `assistance_state`, `ai_availability_state`, `catalog_version`, `catalog_fingerprint`, `recommended_codes`, `stock_verified: False`).

---

## 3. Feature Flags & Zero-Billing Safeguards

Production defaults in `backend/app/core/config.py`:

```env
UNITECARE_AI_ENABLED=false
UNITECARE_AI_INVENTORY_ASSISTANCE_ENABLED=false
UNITECARE_AI_ALLOW_PAID_MODELS=false
UNITECARE_AI_ALLOW_BILLING_UPGRADE=false
UNITECARE_AI_ALLOW_AUTOMATIC_CREDIT_PURCHASE=false
UNITECARE_AI_ALLOW_MOCK_PROVIDER=false
```

Additional server-side guardrails:
- `ai_inventory_assistance_max_source_chars=8000`
- `ai_inventory_assistance_max_items=12`
- `ai_inventory_assistance_ttl_hours=168`
- `ai_inventory_assistance_regeneration_cooldown_seconds=10`
- Persistent PostgreSQL quota & circuit-breaker cooldowns (`ai_quota_counters`, `ai_provider_cooldowns`, `ai_usage_events`) protect against rate-limit/quota exhaustion and never switch to paid models.
- When AI is disabled, unavailable, rate-limited, or out of quota, officers can continue browsing the verified catalog and editing `required_resources` / Work Orders manually without disruption.

---

## 4. Human Authority & Non-Mutation Guarantees

Inventory assistance is strictly **recommendation-only** and **never** automatically:
- Reserves, transfers, dispatches, consumes, or adjusts physical inventory
- Modifies `CommunityNeed.required_resources`, `NeedCollaboration.contributed_resources`, or `FieldSubmission` records
- Approves, publishes, submits, or finalizes a Need or Work Order
- Updates or inserts entries into `catalog.py`
- Assigns volunteers or beneficiaries
