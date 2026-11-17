# WP6-D: Organization Lifecycle & Integration — Architecture & Integration Guide
**Developer:** Sougata Ghosh  
**Branch:** `feature/wp6-d-organization-lifecycle`  

---

## 1. Executive Summary

This document specifies the technical architecture, domain policies, and integration contracts implemented in **WP6-D: Organization Lifecycle & Integration**.

WP6-D delivers:
1. **Organization and Branch State Machines**: Deterministic lifecycle policies with validation guards, approval prerequisites, and permanent terminal closed states.
2. **Meaningful Activity Tracking**: Independent activity clocks for Headquarters and child branches with idempotency guarantees and qualifying vs non-qualifying classification.
3. **180-Day Inactivity Engine**: Timezone-aware UTC calculations, standby pause subtraction, and 30/14/7/1/0-day reminders.
4. **Standby Management**: Temporary operational pause with configurable maximum duration (90 days), extension review workflows, and automatic scheduled resumption.
5. **Reactivation Workflow**: Multi-step flow requiring updated information, document reverification handoff, and Platform Admin approval.
6. **Branch Closure Readiness**: Fail-closed evaluation across volunteer memberships, inventory reservations, and active assistance commitments.
7. **Lifecycle Audit & Events**: Structured event publication matching canonical event naming conventions (`organization.lifecycle.*`, `organization.branch.lifecycle.*`).
8. **FastAPI Endpoints**: RESTful lifecycle API under `/api/v1/lifecycle` with backend-enforced role-scope authorization.
9. **Platform Admin UI Specification & TypeScript Client**: Complete contracts and workspace blueprints ready for integration with WP6-A's web foundation.

---

## 2. Cross-Work-Package Integration Contracts

```mermaid
flowchart TD
    subgraph WP6-A Core
        ORG[Canonical Organization]
        BRANCH[Child Branches]
    end

    subgraph WP6-D Lifecycle
        SM[State Machines]
        ACT[Activity Tracker]
        INACT[Inactivity Engine - 180 Days]
        SB[Standby Manager]
        REACT[Reactivation Manager]
        CLOSE[Closure Readiness Evaluator]
    end

    subgraph WP6-B Verification
        VERIF[Reverification Provider]
    end

    subgraph WP6-C Governance
        GOV[Role Grants & Ownership]
    end

    subgraph Downstream Modules
        VOL[WP7 Volunteers]
        INV[WP12 Inventory]
        ASST[Assistance Needs]
    end

    ORG -->|OrganizationCoreAdapter| SM
    BRANCH -->|OrganizationCoreAdapter| SM
    ACT -->|Resets Clock| INACT
    VERIF -->|ReverificationAdapter| REACT
    GOV -->|Principal Role Scope| SM
    VOL -->|VolunteerObligationChecker| CLOSE
    INV -->|InventoryObligationChecker| CLOSE
    ASST -->|AssistanceObligationChecker| CLOSE
```

### 2.1 WP6-A Core Models Integration
- **Ownership:** Krishnendu owns `Organization` and `Branch` ORM models and schema migrations.
- **WP6-D Protocol:** `OrganizationCoreAdapter` in `app/lifecycle/contracts.py`:
  - `organization_exists(org_id: UUID) -> bool`
  - `branch_exists(org_id: UUID, branch_id: UUID) -> bool`
  - `list_branch_ids(org_id: UUID) -> list[UUID]`
- **No Competing Models:** WP6-D did not introduce duplicate Organization/Branch ORM models or conflicting Alembic migrations.

### 2.2 WP6-B Document Verification Integration
- **Ownership:** Subhrangsu owns document handling, verification workflows, and review screens.
- **WP6-D Protocol:** `ReverificationAdapter` in `app/lifecycle/contracts.py`:
  - `trigger_reverification(request_id: UUID, entity_id: UUID, document_ids: list[str]) -> dict[str, Any]`
- When an inactive entity submits a reactivation request with document references, WP6-D registers the pending request and awaits reverification completion callback via `/api/v1/lifecycle/reactivations/:id/reverify`.

### 2.3 WP6-C Governance & Ownership Integration
- **Ownership:** Akash owns NGO ownership transfers, HQ/branch administrators, and role grants.
- **WP6-D Authorization:** Reuses WP5 `AuthenticatedPrincipal`, `RoleCode`, and `ScopeType`. Enforces strict scoping:
  - `RoleCode.PLATFORM_ADMIN`: platform-wide access and approval power.
  - `RoleCode.NGO_OWNER` & `RoleCode.NGO_HQ_ADMIN`: organization-scoped authority over HQ and child branches.
  - `RoleCode.BRANCH_ADMIN`: strictly branch-scoped authority over their own branch (`scope_id == branch_id`).

### 2.4 Downstream Obligation Checks (Fail-Closed)
- `VolunteerObligationChecker`: checks active assignments.
- `InventoryObligationChecker`: checks reserved stock.
- `AssistanceObligationChecker`: checks open distribution workflows.
- If any checker is unconfigured, missing, or throws an exception, branch closure is **strictly blocked** (`fail-closed`).

---

## 3. Inactivity Engine Specification

| Milestone | Elapsed Time | Remaining Days | Action Triggered |
|---|---|---|---|
| Initial | Day 0 | 180 days | Normal standing |
| First Warning | Day 150 | 30 days | `DAY_30` reminder dispatched & audit event emitted |
| Second Warning | Day 166 | 14 days | `DAY_14` reminder dispatched & audit event emitted |
| Third Warning | Day 173 | 7 days | `DAY_7` reminder dispatched & audit event emitted |
| Final Warning | Day 179 | 1 day | `DAY_1` reminder dispatched & audit event emitted |
| Threshold Reached | Day 180 | 0 days | Entity automatically transitioned to `INACTIVE` standing |

### Standby Pause Interaction
If an entity enters `STANDBY`, the inactivity clock is paused:
$$\text{Effective Elapsed} = (\text{Current Time} - \text{Last Activity}) - \text{Standby Duration}$$
Remaining days are frozen until operations resume either manually or automatically upon expiration.

---

## 4. API Route Index (`/api/v1/lifecycle`)

| Method | Path | Summary | Minimum Authorized Role |
|---|---|---|---|
| `GET` | `/organizations/{id}` | Organization lifecycle standing | HQ Admin / Platform Admin |
| `GET` | `/branches/{id}` | Branch lifecycle standing | Branch Admin / Platform Admin |
| `POST` | `/activity` | Ingest operational activity event | Authenticated Service / Principal |
| `POST` | `/organizations/{id}/standby` | Place HQ into standby | HQ Admin / Platform Admin |
| `POST` | `/organizations/{id}/standby/resume` | Resume HQ from standby | HQ Admin / Platform Admin |
| `POST` | `/branches/{id}/standby` | Place branch into standby | Branch Admin (own branch) |
| `POST` | `/branches/{id}/standby/resume` | Resume branch from standby | Branch Admin (own branch) |
| `POST` | `/standby/{id}/extension` | Request standby extension | HQ / Branch Admin |
| `POST` | `/standby/{id}/review-extension` | Approve/reject standby extension | Platform Admin |
| `POST` | `/reactivations` | Submit reactivation request | HQ / Branch Admin |
| `POST` | `/reactivations/{id}/reverify` | Complete document reverification | Platform Admin / System |
| `POST` | `/reactivations/{id}/review` | Approve/reject reactivation | Platform Admin |
| `POST` | `/branches/{id}/closure-request` | Request branch closure | HQ Admin / Platform Admin |
| `GET` | `/branches/{id}/closure-readiness` | Evaluate fail-closed closure checks | Branch Admin / Platform Admin |
| `POST` | `/branches/{id}/closure-complete` | Complete branch closure | HQ Admin / Platform Admin |
| `POST` | `/branches/{id}/closure-cancel` | Cancel branch closure | HQ Admin / Platform Admin |
| `GET` | `/history/{id}` | Lifecycle audit event history | Authorized Admin |
| `GET` | `/admin/overview` | Platform admin dashboard metrics | Platform Admin |
| `POST` | `/admin/scheduler/run` | Trigger periodic engine evaluation | Platform Admin |

---

## 5. Verification Results

- **Unit and Integration Tests:** 148 passed (`tests/test_lifecycle*.py`).
- **Full Backend Test Suite:** 506 passed, 14 skipped, 0 failures.
- **Ruff Linting:** All checks passed with zero errors or warnings.
- **Git Worktree Status:** Clean, isolated on `feature/wp6-d-organization-lifecycle`.
