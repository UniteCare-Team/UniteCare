# UNITECARE — WP6 COMPLETE CROSS-MODULE INTEGRATION, RUNTIME VERIFICATION & FINAL ACCEPTANCE REPORT

**Date:** November 17, 2026  
**Repository:** `https://github.com/UniteCare-Team/UniteCare`  
**Starting `origin/main` Baseline Commit:** `d3b89f2649ce93ad036e16a22fe4f574db6c81ed` (PR #12 merge commit from `e8866d48aa89918685d326872e92175eeac6c513`)  
**Acceptance Branch:** `integration/wp6-full-acceptance-sougata`  
**Isolated Worktree:** `/home/sougata_ghosh/worktrees/UniteCare-wp6-full-acceptance-sougata`  
**Unified Alembic Head:** `0009_wp6_d_lifecycle_persistence`

---

## 1. Executive Summary

Work Package 6 (WP6-A: Organization and Branch Core; WP6-B: NGO Registration, Onboarding, and Verification; WP6-C: Organization Governance, Ownership, and Administrator Invitations; WP6-D: Organization and Branch Lifecycle Management) has undergone a full source-code audit, cross-module business consistency hardening, disposable PostgreSQL 18.6 migration/downgrade/re-upgrade verification, end-to-end runtime verification across Journeys A–H, autonomous scheduler verification, and frontend production build verification.

Every WP6 component has been verified against real PostgreSQL 18.6 persistence (`localhost:5433`), real FastAPI dependency chains (`SqlAlchemyLifecycleRepository`, `AuthoritativeOrganizationCoreAdapter`, `AuthoritativeOrganizationValidator`, `WP6InvitationValidator`), and full frontend TypeScript and Next.js production builds.

### Component Classification Summary

| Component | Classification | Verification Evidence |
|---|---|---|
| **WP6-A: Organization & Branch Core** | `COMPLETE AND VERIFIED` | Canonical `Organization` and `OrganizationBranch` models, HQ partial unique index (`uq_org_branches_one_hq_per_org`), bidirectional lifecycle status synchronization, RBAC & tenant isolation verified in PostgreSQL and 638 backend + 37 frontend tests. |
| **WP6-B: NGO Onboarding & Verification** | `COMPLETE AND VERIFIED` | Applicant self-registration, SHA-256 email verification challenges, 6-step application draft & document validation, duplicate detection, correction/resubmission revisions, anti-self-approval conflict-of-interest checks, canonical Organization + HQ Branch + Lifecycle provisioning upon approval, and authoritative reverification checks verified end-to-end. |
| **WP6-C: Governance, Ownership & Invitations** | `COMPLETE AND VERIFIED` | Multi-owner governance, sole-owner protection, ownership transfer initiation & dual-level review (organization + platform admin), SHA-256 hashed single-use administrator invitations, strict email binding, WP5-B `/auth/invitation/setup-password` integration, and SQLAlchemy-backed `AuthoritativeOrganizationValidator` verified in PostgreSQL. |
| **WP6-D: Organization & Branch Lifecycle** | `COMPLETE AND VERIFIED` | Production `SqlAlchemyLifecycleRepository` across 8 tables (`0009_wp6_d_lifecycle_persistence`), independent org/branch 180-day inactivity clocks, qualifying vs non-qualifying activity ingestion, reminder milestones (`day_30`, `day_15`, `day_7`, `day_3`, `day_1`), standby placement/extension/auto-resumption, fail-closed WP6-B reverification enforcement on reactivation, fail-closed 3-point branch closure readiness, transactional outbox, and autonomous `LifecycleScheduler` verified against PostgreSQL 18.6. |
| **External Notification Delivery (SMTP / SMS / FCM)** | `BLOCKED BY DEPENDENCY` | Transactional outbox (`lifecycle_outbox_messages`, `organization_outbox_events`) and multi-channel formatters (`UnifiedLifecycleNotificationDispatcher`) are `COMPLETE AND VERIFIED` locally; live external SMTP/SMS/FCM provider credentials are not provisioned in local/CI environments. |

---

## 2. Starting `origin/main` Commit SHA & Baseline Verification

- **Repository URL:** `https://github.com/UniteCare-Team/UniteCare`
- **Verified `origin/main` SHA:** `d3b89f2649ce93ad036e16a22fe4f574db6c81ed`
- **PR #12 Ancestry Check:** `git merge-base --is-ancestor d3b89f2649ce93ad036e16a22fe4f574db6c81ed origin/main` exited with `0` (confirmed ancestor).
- **Existing Developer Worktrees Preserved:** All existing worktrees (`/workspace/UniteCare`, `/home/sougata_ghosh/worktrees/UniteCare-wp5-d`, `/home/sougata_ghosh/worktrees/UniteCare-wp6-d-sougata`, `/home/sougata_ghosh/worktrees/UniteCare-wp6-d-to-main`) were left completely untouched.

---

## 3. Acceptance Branch & Isolated Worktree Details

- **Branch Name:** `integration/wp6-full-acceptance-sougata`
- **Worktree Path:** `/home/sougata_ghosh/worktrees/UniteCare-wp6-full-acceptance-sougata`
- **Base Commit:** `d3b89f2649ce93ad036e16a22fe4f574db6c81ed`

---

## 4. Source-Code Audit Findings (WP6-A, WP6-B, WP6-C, WP6-D)

### 4.1 Cross-Module Gaps Identified & Resolved During Audit

1. **WP6-B Approval → Canonical WP6-A HQ Branch & WP6-D Lifecycle Initialization (`backend/app/onboarding/org_adapter.py`, `backend/app/onboarding/service.py`, `backend/app/onboarding/review_service.py`):**
   - **Finding:** While `AuthoritativeOrganizationCoreAdapter.create_draft_organization` created a pending `Organization` row on draft creation, `activate_organization` upon Platform Admin approval only flipped `Organization.status = 'active'` without syncing updated application fields (address, contact email/phone, mission statement, operating areas, jurisdiction), without provisioning the canonical Headquarters `OrganizationBranch` (`is_headquarters=True`, `branch_code='HQ'`), and without initializing WP6-D `LifecycleEntityState` rows for the organization and HQ branch. Furthermore, `activate_organization` previously caught and logged exceptions when granting `NGO_OWNER` or creating `OrganizationOwner`.
   - **Fix:** Updated `AuthoritativeOrganizationCoreAdapter.activate_organization` to transactionally sync all approved `OrganizationApplication` profile fields onto `Organization`, provision the canonical Headquarters `OrganizationBranch` (`is_headquarters=True`, `branch_code="HQ"`), initialize active `LifecycleEntityState` rows for both the organization and HQ branch, and fail closed without swallowing role-grant or ownership errors.

2. **Bidirectional Status Consistency Between WP6-A, WP6-B, and WP6-D (`backend/app/lifecycle/sql_repository.py`, `backend/app/organizations/service.py`, `backend/app/api/v1/branches.py`):**
   - **Finding:** WP6-A `Organization.status` (`active`, `pending`, `suspended`, `inactive`) and `OrganizationBranch.operational_status` (`active`, `standby`, `temporarily_closed`, `inactive`) were not automatically synchronized when WP6-D `LifecycleEntityState.current_state` transitioned (e.g., to `standby`, `inactive`, `closure_pending`, or `closed`), nor when organizations/branches were created or updated directly through WP6-A `OrganizationService`. Additionally, when an organization transitioned to `inactive` after 180 days of inactivity, `OrganizationApplication.verification_status` in WP6-B was not automatically marked `reverification_required`.
   - **Fix:** Implemented bidirectional status mapping and synchronization in `SqlAlchemyLifecycleRepository._sync_core_entity_status` and `OrganizationService._sync_org_lifecycle_state` / `_sync_branch_lifecycle_state`, lazy auto-initialization (`_auto_initialize_from_core`), and automatic transition of `OrganizationApplication.verification_status` to `reverification_required` when an organization becomes `inactive`. Also blocked status changes on permanently `closed` branches (`InvalidBranchOperationalStatusError` → HTTP 400).

3. **Mandatory WP6-B Reverification Enforcement Before Reactivation Approval (`backend/app/lifecycle/sql_repository.py`, `backend/app/lifecycle/service.py`, `backend/app/lifecycle/schemas.py`):**
   - **Finding:** `ReactivationSubmissionRequest` and `ReactivationReviewRequest` needed strict `extra="forbid"` validation so callers cannot inject `reverification_completed=True`, and `complete_reverification` / `review_reactivation` needed to verify and update the authoritative WP6-B `OrganizationApplication.verification_status` and `Organization.verification_status` records in PostgreSQL as well as enforce conflict-of-interest checks (`req.requested_by != reviewer_id`).
   - **Fix:** Added `ConfigDict(extra="forbid")` to reactivation request schemas, implemented `SqlAlchemyLifecycleRepository.complete_reverification_check` and `verify_reverification_satisfied` against `OrganizationApplication` and `Organization`, and enforced conflict-of-interest checks in `LifecycleService.complete_reverification` and `LifecycleService.review_reactivation`.

4. **SQLAlchemy UUID Compatibility in `AuthoritativeOrganizationValidator` (`backend/app/governance/org_adapter.py`) & Branch-Scoped Administrator Listing (`backend/app/governance/service.py`):**
   - **Finding:** `AuthoritativeOrganizationValidator` used raw SQL `text("SELECT ... WHERE id = :org_id")` which caused dialect type mismatches on SQLite `CHAR(32)` UUID columns when `get_invitation_validator` used the real `AuthoritativeOrganizationValidator`. In addition, `GovernanceService.list_administrators` and `revoke_administrator` only checked in-memory `_known_branches` when resolving branch-scoped role grants for an organization.
   - **Fix:** Converted `AuthoritativeOrganizationValidator` to use SQLAlchemy ORM `select(Organization)` and `select(OrganizationBranch)` queries, and updated `GovernanceService.list_administrators` / `revoke_administrator` to query `OrganizationBranch.id` from the database session.

5. **Frontend-Backend Contract Alignment (`packages/api-client`, `apps/platform-admin`, `apps/ngo-portal`, `backend/app/api/v1/governance.py`, `backend/app/api/v1/lifecycle.py`):**
   - **Finding:** Several route and schema shapes differed slightly between frontend callers and backend routers (e.g., `POST /owners/remove`, `/governance/transfers`, `/governance/policy`, `/governance/history`, `latest_reactivation` on `EntityLifecycleResponse`, CSRF cookie name `uc_csrf_token` in `apps/platform-admin/src/lib/admin-api.ts`, and flat vs nested `InvitationDetailsResponse` in `apps/ngo-portal/src/app/invitation/accept/page.tsx`).
   - **Fix:** Added backward-compatible route aliases and schema normalizers in `backend/app/api/v1/governance.py`, `backend/app/governance/schemas.py`, `backend/app/api/v1/lifecycle.py`, `packages/api-client/src/client.ts`, `apps/platform-admin/src/lib/admin-api.ts`, and `apps/ngo-portal/src/app/invitation/accept/page.tsx`, and added Standby Extension Review and Reactivation/Reverification Review controls to `apps/platform-admin/src/app/admin/lifecycle/organizations/[orgId]/page.tsx`.

---

## 5. Cross-Module Consistency Matrix

| Cross-Module Boundary | Authoritative Source of Truth | Synchronization & Enforcement Mechanism | Status |
|---|---|---|---|
| **6.1 Organization & Branch Status** | `Organization.status`, `OrganizationBranch.operational_status` (WP6-A) ↔ `LifecycleEntityState.current_state` (WP6-D) | Bidirectional mapping in `SqlAlchemyLifecycleRepository._sync_core_entity_status` and `OrganizationService._sync_org_lifecycle_state` / `_sync_branch_lifecycle_state`. Permanently `closed` branches reject operational status mutations. | `VERIFIED` |
| **6.2 Onboarding Approval → Org & HQ Provisioning** | `OrganizationApplication` (WP6-B) → `Organization` + `OrganizationBranch(is_headquarters=True)` (WP6-A) | `AuthoritativeOrganizationCoreAdapter.activate_organization` syncs profile fields, creates canonical HQ branch (`branch_code='HQ'`), initializes WP6-D lifecycle states, grants `NGO_OWNER`, and creates `OrganizationOwner`. | `VERIFIED` |
| **6.3 Governance & Ownership** | `OrganizationOwner`, `OwnershipTransferRequest`, `OrganizationGovernancePolicy` (WP6-C) | Operates directly on canonical `organizations.id` and `users.id`. Multi-owner appointment, sole-owner removal block, and dual-level ownership transfer review verified. | `VERIFIED` |
| **6.4 Invitations & WP5 Auth** | `OrganizationAdminInvitation` (WP6-C) ↔ `WP6InvitationValidator` ↔ `InvitationPasswordService` (WP5-B) | SHA-256 token hashing, strict normalized email binding, wrong-user claim rejection (HTTP 403), single-use consumption (`ACCEPTED`), and scoped `RoleCode` grant activation verified. | `VERIFIED` |
| **6.5 Lifecycle & Activity Clocks** | `LifecycleEntityState`, `LifecycleActivityEvent`, `LifecycleReminderLog` (WP6-D) | Independent 180-day inactivity clocks for organization HQ and each branch. Qualifying operational activities advance clocks and clear reminders; non-qualifying `user_login` events do not advance clocks. | `VERIFIED` |
| **6.6 Reactivation & WP6-B Reverification** | `LifecycleReactivationRequest` (WP6-D) ↔ `OrganizationApplication.verification_status` (WP6-B) | Inactivity sets `OrganizationApplication.verification_status = 'reverification_required'`. Reactivation review fails closed (HTTP 400) until `POST /reactivations/{id}/reverify` restores `verified` status and logs `REVERIFICATION_APPROVED`. | `VERIFIED` |

---

## 6. Alembic Migration Graph & Revision History

Single linear head verified via `uv run alembic heads` and `uv run alembic history --verbose`:

```text
0001_initial_baseline
  └──► 0002_wp5_a_identity_core
         ├──► 0003_wp5_b_password_credentials
         └──► 0003_wp5_c_otp_challenges
                └──► 0004_wp5_bc_auth_merge
                       └──► 0005_wp5_d_sessions
                              └──► 0006_wp6_a_organization_core
                                     └──► 0007_wp6_a_hq_hardening
                                            └──► 0007_wp6_b_onboarding
                                                   └──► 0008_wp6_c_governance_and_invitations
                                                          └──► 0009_wp6_d_lifecycle_persistence (head)
```

---

## 7. Disposable PostgreSQL Upgrade, Downgrade & Re-Upgrade Verification

Executed against PostgreSQL 18.6 on `localhost:5433` using an isolated disposable schema (`wp6_acceptance_sougata` inside `unitecare_test_db`, dropped upon completion):

1. **Upgrade to `head` (`0009_wp6_d_lifecycle_persistence`):**
   - Created all **36 tables** (`alembic_version`, 11 WP5 tables, 2 WP6-A tables, 6 WP6-B tables, 7 WP6-C tables, 8 WP6-D tables, plus rate-limit bucket table).
   - Verified all primary keys, foreign keys, check constraints, and partial unique indexes (`uq_org_branches_one_hq_per_org`, `uq_lifecycle_entity_states_organization`, `uq_lifecycle_entity_states_branch`, `uq_lifecycle_standby_active_organization`, `uq_lifecycle_standby_active_branch`, `uq_lifecycle_reminder_cycle_milestone`).
2. **Downgrade to `0008_wp6_c_governance_and_invitations`:**
   - Cleanly dropped all 8 WP6-D tables (`lifecycle_entity_states`, `lifecycle_activity_events`, `lifecycle_standby_records`, `lifecycle_reminder_logs`, `lifecycle_reactivation_requests`, `lifecycle_closure_assessments`, `lifecycle_audit_events`, `lifecycle_outbox_messages`) while leaving all 7 WP6-C tables, WP6-B tables, WP6-A tables, and WP5 tables intact.
3. **Downgrade to `0007_wp6_b_onboarding`:**
   - Cleanly dropped all 7 WP6-C tables (`organization_owners`, `ownership_transfer_requests`, `governance_approvals`, `organization_governance_policies`, `organization_governance_history`, `organization_admin_invitations`, `organization_outbox_events`) while leaving WP6-B, WP6-A, and WP5 tables intact.
4. **Re-upgrade to `head` (`0009_wp6_d_lifecycle_persistence`):**
   - Cleanly restored all 36 tables and constraints to exact parity with the initial `head` state.

---

## 8. Backend Runtime & OpenAPI Verification

- **Python Module Compilation:** `uv run python -m compileall app` compiled all 14 backend packages with zero errors.
- **Ruff Lint & Format:** `uv run ruff check .` (`All checks passed!`) and `uv run ruff format --check .` (`192 files already formatted`).
- **OpenAPI Route Families Registered (83 total paths):**
  - `/api/v1/health*`: 2 routes (`/api/v1/health/live`, `/api/v1/health/ready`)
  - `/api/v1/auth*`: 19 routes (including `/api/v1/auth/otp*` [7 routes] and `/api/v1/auth/session*` [1 route])
  - `/api/v1/organizations*`: 21 routes (WP6-A organization & branch creation + WP6-C owners, administrators, invitations, transfers, policy, history)
  - `/api/v1/branches*`: 4 routes (WP6-A branch directory, detail, capabilities, status update)
  - `/api/v1/onboarding*`: 16 routes (WP6-B applicant registration, email verification, applications, documents, revisions, admin verification workspace)
  - `/api/v1/invitations*`: 2 routes (WP6-C public invitation details inspection via POST body & authenticated acceptance)
  - `/api/v1/lifecycle*`: 19 routes (WP6-D org/branch lifecycle standing, activity ingestion, standby placement/extension/review/resumption, reactivation submission/reverification/review, branch closure request/readiness/completion/cancellation, audit history, platform admin overview & scheduler trigger)

---

## 9. Integrated Business Journeys (Journeys A–H) Executed & Verified

All 8 end-to-end business journeys were executed in `tests/test_wp6_integrated_journey.py` against both in-memory SQLite (`test_wp6_full_cross_module_e2e_journey`) and live PostgreSQL 18.6 (`test_wp6_postgresql_full_cross_module_journey`):

- **Journey A — NGO Onboarding to Canonical Organization & HQ Provisioning:**
  - Applicant registers (`POST /api/v1/onboarding/register`), verifies email (`POST /api/v1/onboarding/verify-email`), creates draft application (`POST /api/v1/onboarding/applications`), uploads PDF compliance certificate (`POST /api/v1/onboarding/applications/{id}/documents`), and submits (`POST /api/v1/onboarding/applications/{id}/submit`).
  - Platform Admin reviews queue, requests correction (`POST .../request-correction`), applicant resubmits (`POST .../resubmit`, revision 2), and Platform Admin approves (`POST .../approve`).
  - Confirmed in PostgreSQL: `Organization` is `active` and `verified` with synced profile fields; canonical Headquarters `OrganizationBranch` (`is_headquarters=True`, `branch_code="HQ"`, `operational_status="active"`) is provisioned; `NGO_OWNER` role grant and `OrganizationOwner(is_primary_representative=True)` are persisted; WP6-D `LifecycleEntityState` rows are `active` for both organization and HQ branch.
- **Journey B — Branch Creation & Management:**
  - NGO Owner creates operational branch `BR-NK-01` (`POST /api/v1/organizations/{id}/branches`). Verified HQ uniqueness (`uq_org_branches_one_hq_per_org`), branch code uniqueness (`uq_organization_branches_org_branch_code`), and automatic WP6-D `LifecycleEntityState` initialization.
- **Journey C — Governance, Multi-Owner & Administrator Invitation:**
  - NGO Owner issues `branch_admin` invitation (`POST /api/v1/organizations/{id}/invitations`), invitee inspects via `POST /api/v1/invitations/details`, wrong-email authenticated user is rejected with `403 Forbidden` on `POST /api/v1/invitations/accept`, invitee redeems and sets password via `POST /api/v1/auth/invitation/setup-password`, replay attempt is rejected with `400 Bad Request`, and `BRANCH_ADMIN` role grant is scoped exclusively to `branch_id`.
  - NGO Owner appoints co-owner (`POST /api/v1/organizations/{id}/owners`), co-owner initiates ownership transfer (`POST /api/v1/organizations/{id}/governance/transfers`), primary owner records organization-level approval, Platform Admin records platform-level approval (`status == "completed"`), and `GET /api/v1/organizations/{id}/governance/history` returns the immutable governance audit trail.
- **Journey D — Independent Inactivity Clocks & Reminder Milestones:**
  - Qualifying activity (`need_verification`) on `branch_id` advances the branch clock (`clock_updated == "true"`), duplicate `event_id` is idempotently ignored (`clock_updated == "false"`), and non-qualifying `user_login` activity on `organization_id` does not advance the organization clock (`clock_updated == "false"`).
  - Advancing evaluation to day 150 triggers `day_30` reminder milestone; advancing beyond day 180 transitions `organization_id` to `inactive` in WP6-D, `Organization.status = "inactive"` in WP6-A, and `OrganizationApplication.verification_status = "reverification_required"` in WP6-B.
- **Journey E — Planned Standby, Extension Review & Automatic Resumption:**
  - Branch is placed in standby for 14 days (`POST /api/v1/lifecycle/branches/{id}/standby`), synchronizing `OrganizationBranch.operational_status = "standby"`.
  - Extension of 7 days is requested (`POST /api/v1/lifecycle/standby/{id}/extension`); non-admin review is rejected (`403 Forbidden`); Platform Admin approves (`approved_duration_days == 21`); scheduler auto-resumes branch after expiry, restoring `OrganizationBranch.operational_status = "active"`.
- **Journey F — Reactivation & Mandatory WP6-B Reverification:**
  - Payload injection of `reverification_completed=True` on `POST /api/v1/lifecycle/reactivations` is rejected with `422 Unprocessable Entity` (`extra="forbid"`).
  - Premature Platform Admin approval before WP6-B reverification is rejected with `400 Bad Request`.
  - Completing `POST /api/v1/lifecycle/reactivations/{id}/reverify` restores `OrganizationApplication.verification_status = "verified"` and records `REVERIFICATION_APPROVED`. Subsequent reactivation approval transitions both WP6-D `LifecycleEntityState` and WP6-A `Organization.status` back to `active`.
- **Journey G — Branch Closure Readiness & Permanent Closure:**
  - Branch closure request (`POST /api/v1/lifecycle/branches/{id}/closure-request`) transitions branch to `closure_pending` (`OrganizationBranch.operational_status = "temporarily_closed"`).
  - Without ready volunteer/inventory/assistance providers, `GET .../closure-readiness` returns `is_closure_ready: false` and `POST .../closure-complete` fails closed with `409 Conflict`.
  - Once obligations are cleared, `POST .../closure-complete` transitions the branch to `closed` (`OrganizationBranch.operational_status = "inactive"`), and subsequent attempts to re-open the closed branch via `PATCH /api/v1/branches/{id}/status` are rejected (`403 Forbidden` for owner, `400 Bad Request` for Platform Admin).
- **Journey H — Autonomous Scheduler Execution, Outbox Delivery & Audit History:**
  - Verified `POST /api/v1/lifecycle/admin/scheduler/run`, `LifecycleScheduler.run_once()`, and CLI `uv run python -m app.lifecycle.scheduler` across consecutive runs (0 duplicate reminders or transitions on repeat runs), plus atomic `LifecycleOutboxService.process_outbox()` publication and `GET /api/v1/lifecycle/history/{entity_id}`.

---

## 10. Frontend Acceptance Results

All frontend packages and applications were verified in `/home/sougata_ghosh/worktrees/UniteCare-wp6-full-acceptance-sougata`:

| Package / App | Unit & Integration Tests | TypeScript (`tsc --noEmit`) | Production Build (`next build`) |
|---|---|---|---|
| `@unitecare/api-client` | **12 passed, 0 failed** | Passed (0 errors) | N/A (shared library) |
| `@unitecare/ngo-portal` | **18 passed, 0 failed** | Passed (0 errors) | **Succeeded** (17 routes compiled) |
| `@unitecare/platform-admin` | **7 passed, 0 failed** | Passed (0 errors) | **Succeeded** (12 routes compiled) |

---

## 11. Complete Test Counts & Security Verification Summary

- **Backend Pytest Suite (with PostgreSQL 18.6 `TEST_DATABASE_URL`):** **638 passed, 0 failed** in `93.85s`
- **Frontend Test Suite (`api-client` + `ngo-portal` + `platform-admin`):** **37 passed, 0 failed**
- **Total Automated Tests Executed & Verified:** **675 passed, 0 failed**
- **Security Invariants Verified:**
  - Argon2id password hashing and SHA-256 single-use token digests (raw tokens never persisted or returned in production responses).
  - Strict email identifier binding on invitation redemption (`403 Forbidden` on mismatched user/email).
  - Anti-self-approval conflict-of-interest enforcement on NGO onboarding review, WP6-B reverification, and WP6-D reactivation review.
  - Double-submit CSRF protection (`uc_csrf_token` cookie + `X-CSRF-Token` header) across state-mutating web requests.
  - Strict tenant and branch RBAC isolation across WP6-A, WP6-B, WP6-C, and WP6-D.
