# UniteCare — Needs Officer Workflow Simplification, Assessment Deletion & Sensitivity Approval Update

**Branch:** `feat/needs-officer-workflow-simplification`  
**Base Commit (`main`):** `e444856ac5c04bed7274562dc084f384ffc17501` (post-PR #69 merge)  
**Alembic Migration Head:** `0022_ai_cluster_context_verification` (unchanged — zero database migrations required)  
**AI & Billing Posture:** `UNITECARE_AI_ENABLED=false`, all Phase 3–8 AI flags disabled, `UNITECARE_AI_ENABLED_PROVIDERS=[]`, zero API keys configured, zero live external AI calls, zero paid services.

> **MT-05 Staging Acceptance Notice:** This document does **not** mark MT-05 as accepted. Live staging manual acceptance for MT-05 (Subsections A–G and authenticated `GET /api/v1/ai/status`) still requires execution by an authorized team member using an authenticated browser session on staging.

---

## 1. Change 1 — Safe Assessment Group Deletion

- **Backend Endpoint:** `DELETE /api/v1/needs-officer/groups/{group_id}` (optional `?reason=...` query parameter, up to 500 chars).
- **Authorization:** Restricted to active, unrestricted Needs Officers within the group's authorized organization and branch scope (`403 Forbidden` for cross-NGO or unauthorized callers).
- **Association & Record Preservation Rules:**
  - Removes the `AssessmentGroup` record and all `AssessmentGroupSubmission` membership links.
  - Clears `SubmissionSimilarityMatch.target_group_id` pointers cleanly.
  - Detaches any non-operational draft/returned/rejected `CommunityNeed.assessment_group_id` pointers without deleting the draft or its source links.
  - **Never deletes** underlying `FieldSubmission` records, attachments, contact logs, or `CommunityNeed` records.
  - Detached submissions that are not linked to a Need or in terminal statuses (`processed`/`rejected`/`duplicate_linked`) automatically reappear in the active incoming Field Submissions queue and may be assigned to another valid group.
- **Operational Traceability Safeguard:** If the Assessment Group has already produced an `APPROVED`, `PENDING_APPROVAL`, or `AWAITING_ADDITIONAL_APPROVAL` Community Need, deletion is rejected with `409 Conflict` explaining the traceability restriction.
- **Auditability:** Records `group.deleted` in `needs_officer_audit_logs` with actor, timestamp, group reference, optional reason, and detached submission/need IDs.
- **NGO Portal UI:** Accessible **Delete** action with explicit confirmation modal on both `/officer/groups` and `/officer/groups/[id]` explaining that only membership associations are removed and original records remain intact.

---

## 2. Change 2 — Sensitivity-Only Approval Policy

- **Authoritative Backend Rule (`NeedsOfficerService._evaluate_policy_for_need`):**

| Current Need Classification | Required Approvals | Exact Policy Label |
| :--- | :--- | :--- |
| **Not sensitive** — any urgency (`low`, `medium`, `high`, `critical`) | **1 authorized officer** | `Standard verification — one officer approval required.` |
| **Sensitive** — any urgency (`low`, `medium`, `high`, `critical`) | **2 distinct authorized officers** | `Sensitive need — two independent officer approvals required.` |

- **Critical Urgency Fix:** Critical urgency alone never triggers the two-officer requirement.
- **Dynamic Recalculation Before Final Approval:**
  - `create_need_draft`, `update_need_draft`, `submit_need_for_approval`, `list_approval_queue`, and `decide_need_approval` always evaluate and persist `required_approvals_count` from the current `is_sensitive_or_high_impact` value (removing the previous `max(need.required_approvals_count, req_count)` lock-in bug).
  - Added `PATCH /api/v1/needs-officer/approvals/{need_id}/sensitivity` allowing authorized officers to update sensitivity before final approval (`PENDING_APPROVAL` / `AWAITING_ADDITIONAL_APPROVAL`; blocked with `409 Conflict` after approval/rejection) without erasing historical `NeedApprovalRecord` rows.
  - Same officer is strictly blocked from satisfying both approvals (`403 Forbidden`).
- **NGO Portal UI:** Displays Urgency and Sensitivity separately on `NeedDraftEditor`, `/officer/approvals`, and `/officer/approvals/[id]`, with clear live policy messaging and inline sensitivity recalculation before approval.

---

## 3. Change 3 — Direct Return for Correction into Existing Need Draft

- **Backend (`decide_need_approval`):** `decision="returned_for_correction"` no longer requires a mandatory 5+ character reason to open the draft. If a reason is provided, it is preserved; if omitted, an audit-safe default (`"Returned for officer review and correction."`) is written to `NeedApprovalRecord` and `NeedsOfficerAuditLog`. (`decision="rejected"` continues to require an explicit reason.)
- **NGO Portal UI (`/officer/approvals/[id]` → `/officer/drafts/[id]`):**
  - Clicking **Return for Correction** transitions the existing Need immediately without a blocking reason modal and navigates straight to `/officer/drafts/{id}`.
  - `NeedDraftEditor` hydrates the exact existing Need ID, all fields, officer edits, attachments/source links, and PIN code (zero duplicate Needs created) and displays the compact status banner: `Returned for correction — review and update the highlighted information.` (plus any reviewer note when present).

---

## 4. Change 4 — Active Incoming Field Submissions Queue vs Progressed History

- **Backend (`GET /api/v1/needs-officer/submissions?queue_scope=active|progressed|all`):**
  - Defaults to `queue_scope="active"` when no explicit `status` filter is supplied.
  - A submission leaves the **Incoming Queue** only after a successful, persisted downstream progression:
    1. Assignment to an officer-created or officer-reviewed non-closed `AssessmentGroup` (automatic background `system_suggested` clusters do **not** hide incoming reports before officer review), OR
    2. Conversion/linking to a non-rejected `CommunityNeed` (`linked_need_id` or `NeedSourceSubmission`), OR
    3. Transition to `processed`, `rejected`, or `duplicate_linked`.
  - Opening a submission detail page or encountering a failed downstream operation never removes it from the active queue.
  - All original submissions, attachments, source text, and audit history remain preserved and accessible via `queue_scope=progressed` and direct detail routes.
- **NGO Portal UI (`/officer/submissions`):** Defaults to **Incoming Queue** with a clean one-click toggle to **Progressed / History**.

---

## 5. Change 5 — Simplified, Action-Oriented Need Officer Workspace

- **NeedInvestigationWorkspace & `/officer/submissions/[id]`:**
  - Action-oriented top summary header displaying Title, Reference ID, Category, Location (including PIN code), Urgency, Workflow Status, Verification State, and Reporter.
  - Prominent state-appropriate primary next actions (**Mark Under Review** / **Resume Review**, **Create / Continue Need Draft**, **Assign to Assessment Group**) separated cleanly from secondary actions (**Link to Existing Need**, **Request Clarification**, **Mark Duplicate**, **Reject**) inside an accessible progressive-disclosure section (`More actions`).
  - Location details and related similarity matches use progressive disclosure (`<details>`) so routine submissions stay scannable while automatically expanding when suggested matches require review.
  - All existing capabilities, tabs, attachments, translation/manual entry, PIN code, audit timeline, and permissions are fully preserved.

---

## 6. Regression Test Matrix Added

| Area | Suite | Coverage |
| :--- | :--- | :--- |
| **Backend + 17-Step Cross-Workflow E2E** | `backend/tests/test_needs_officer_workflow_simplification.py` | Group deletion & traceability safeguard (`409`), cross-NGO `403`, full 4-cell urgency × sensitivity approval matrix, dynamic bidirectional recalculation, distinct two-officer enforcement, direct return-for-correction without blocking reason, active vs progressed submission queue rules, and complete 17-step cross-workflow integrity test. |
| **Shared API Client** | `packages/api-client/src/client.test.ts` | `deleteGroup`, `updateApprovalSensitivity`, `listSubmissions({ queue_scope })`. |
| **NGO Portal UI** | `apps/ngo-portal/src/needs-officer-workflow-simplification.test.tsx` | Delete Group confirmation modal & list refresh, sensitivity-only policy & inline toggle, direct Return for Correction navigation & draft hydration, Incoming vs Progressed queue toggle, and simplified `NeedInvestigationWorkspace` hierarchy + preserved secondary actions. |
