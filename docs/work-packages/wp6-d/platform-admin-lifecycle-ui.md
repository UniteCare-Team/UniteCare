# Platform Admin Lifecycle Workspace — UI Integration Specification
## Work Package: WP6-D (Organization Lifecycle & Integration)
**Author:** Sougata Ghosh  
**Target Application:** `apps/platform-admin/`  
**Shared Foundation Dependency:** WP6-A (Krishnendu) Shared Web Foundation & Design System  

---

## 1. Overview & Purpose

The Platform Admin Lifecycle Workspace gives platform administrators end-to-end visibility and governance over NGO organization and branch operational standing. It enforces strict backend-authenticated role-scope checks (`RoleCode.PLATFORM_ADMIN`), confirmation modals for all state-changing lifecycle actions, and accessible UI feedback.

---

## 2. Navigation & View Hierarchy

The workspace is hosted under the route `/admin/lifecycle`:

```
/admin/lifecycle
├── /overview                     # Summary metrics, impending deactivations, requests
├── /organizations/:orgId         # Organization lifecycle details & actions
├── /branches/:branchId           # Branch lifecycle details, closure readiness
└── /audit                        # Cross-platform lifecycle audit event stream
```

---

## 3. Screen Specifications

### 3.1 Lifecycle Overview Screen (`/admin/lifecycle/overview`)
- **Metric Tiles:**
  - Active Organizations (count)
  - Organizations on Standby (count)
  - Inactive Organizations (count)
  - Suspended Organizations (count)
  - Branches on Standby / Closure Pending (count)
  - Impending Inactivity Warnings (count)
  - Pending Reactivation Requests (actionable count badge)
- **Impending Deactivation Table:**
  - Columns: Organization Name, HQ / Branch, Elapsed Days, Remaining Days, Next Milestone, Actions.
  - Highlights: Warning alerts for remaining days $\le 30, \le 14, \le 7, \le 1$.
- **Pending Reactivation Requests Queue:**
  - Table showing submitted reactivation requests awaiting review.
  - One-click trigger for Review Modal.
- **Standby Extension Requests Queue:**
  - Table of active standbys with extension requests pending review.

### 3.2 Organization Lifecycle Detail (`/admin/lifecycle/organizations/:orgId`)
- **Header:** Organization canonical name, verified registration number, current lifecycle badge (`ACTIVE`, `STANDBY`, `INACTIVE`, `SUSPENDED`, `CLOSED`).
- **Activity & Inactivity Monitor:**
  - Timestamp of Last Meaningful Activity.
  - Progress bar showing elapsed inactivity duration against the 180-day threshold.
  - Time remaining countdown (days/hours).
  - Standby pause duration accumulator.
- **Child Branches List:**
  - Tabular list of all child branches with current status and individual inactivity countdowns.
- **Lifecycle History Timeline:**
  - Chronological audit log of transitions, actors, and reasons.
- **Authorized Governance Actions:**
  - Place into Standby (dialog prompting duration $\le 90$ days and reason).
  - Resume from Standby.
  - Review Standby Extension (if pending).
  - Suspend Organization (requires confirmation and administrative reason).

### 3.3 Branch Lifecycle Detail (`/admin/lifecycle/branches/:branchId`)
- **Header:** Branch name, parent organization name, branch status badge.
- **Independent Inactivity Clock:** Displays branch-specific activity independent of HQ.
- **Closure Readiness Panel:**
  - Displays status of 3 mandatory obligations:
    1. Active Volunteer Assignments (Count, Status: `READY` or `BLOCKED`)
    2. Inventory Stock & Reservations (Count, Status: `READY` or `BLOCKED`)
    3. Active Assistance Commitments (Count, Status: `READY` or `BLOCKED`)
  - Overall status: `READY FOR CLOSURE` or `CLOSURE BLOCKED`.
  - Explanatory list of blocking reasons.
  - Action buttons: `Request Closure`, `Recheck Readiness`, `Complete Closure` (enabled only if `is_closure_ready === true`), `Cancel Closure`.

---

## 4. Consequential Action Workflows & Modals

1. **Standby Placement Modal:**
   - Input: Duration in days ($1 \le \text{days} \le 90$).
   - Input: Mandatory operational explanation.
   - Disclaimer: Explains that standby pauses inactivity countdown.
2. **Standby Extension Review Modal:**
   - Displays requested days and applicant explanation.
   - Options: `Approve Extension` (extends scheduled resume date) or `Reject Extension`.
3. **Reactivation Review Modal:**
   - Displays updated organizational details and document links.
   - Shows reverification completion status (from WP6-B).
   - Approval is disabled if reverification is incomplete.
   - Options: `Approve Reactivation` or `Reject Reactivation` (mandatory rejection notes).
4. **Branch Closure Confirmation Modal:**
   - Summarizes fail-closed check results.
   - Prompts confirmation: "Branch closure is permanent and terminal. Are you sure?"

---

## 5. Shared Foundation Blocker & Integration Handoff

- **Blocker:** `apps/platform-admin/` is currently an uninitialized package scaffold containing only a `README.md`. WP6-A (Krishnendu) owns the shared web foundation, application shell, navigation router, and design system.
- **WP6-D Delivery:**
  - Complete backend API with `/api/v1/lifecycle` endpoints.
  - Strongly-typed TypeScript client models in `packages/api-client/src/lifecycle.ts`.
  - Comprehensive UI specification (this document).
- **Handoff Step:** As soon as WP6-A's web foundation is merged, the UI components can be rendered within the Platform Admin shell without any backend modifications.
