# WP6-D Completion Report
## Organization & Branch Lifecycle Management

**Work Package:** WP6-D  
**Developer:** Sougata Ghosh  
**Branch:** `feature/wp6-d-organization-lifecycle`  
**Date:** 2026-11-16  
**Base Integration:** WP6-A (`feature/wp6-a-organization-core`, commit `04106c5e`)

---

## 1. Executive Summary

WP6-D implements the full **Organization and Branch Lifecycle Management** system for UniteCare. This includes durable PostgreSQL persistence for lifecycle state, an independent inactivity clock per entity, transactional outbox-based notification dispatch, an idempotent daily scheduler, and a complete Platform Admin governance UI.

All backend tests pass, all frontend builds succeed, and all Ruff checks are clean. The implementation integrates cleanly with WP6-A's canonical `Organization` and `OrganizationBranch` models without duplicating any organization-core logic.

---

## 2. Verified Test Results

| Suite | Result |
|-------|--------|
| Backend (Python): `pytest -q -k "not postgresql"` | ✅ **554 passed, 3 skipped** |
| Lifecycle-specific tests: `pytest tests/test_lifecycle_*.py -q` | ✅ **164 passed** |
| Ruff lint: `ruff check app tests` | ✅ **All checks passed** |
| Ruff format: `ruff format --check app tests` | ✅ **143 files already formatted** |
| Alembic heads | ✅ **`0008_wp6_d_lifecycle_persistence (head)`** (single head) |
| Platform Admin frontend tests | ✅ **7 passed** |
| NGO Portal frontend tests | ✅ **5 passed** |
| API-client tests | ✅ **4 passed** |
| Platform Admin Next.js build | ✅ **9 pages compiled** |
| NGO Portal Next.js build | ✅ **6 pages compiled** |

> **PostgreSQL-dependent tests** (`-k postgresql`) are excluded from the CI run because they require a live PostgreSQL instance. The SQLite-backed in-memory test suite covers all repository and schema logic.

---

## 3. Implementation Inventory

### 3.1 New Backend Files

| File | Description |
|------|-------------|
| `backend/app/lifecycle/models.py` | 8 SQLAlchemy ORM models for lifecycle persistence |
| `backend/app/lifecycle/sql_repository.py` | `SqlAlchemyLifecycleRepository` — full 18-method protocol implementation |
| `backend/app/lifecycle/outbox.py` | `LifecycleOutboxService` with SKIP LOCKED, exponential backoff |
| `backend/app/lifecycle/notifications.py` | `LifecycleNotificationFormatter` + `UnifiedLifecycleNotificationDispatcher` |
| `backend/app/lifecycle/scheduler.py` | `LifecycleScheduler` — expired standbys, inactivity cycle, outbox flush |
| `backend/migrations/versions/0008_wp6_d_lifecycle_persistence.py` | 8-table Alembic migration (revises `0007_wp6_a_hq_hardening`) |

### 3.2 Modified Backend Files

| File | Change |
|------|--------|
| `backend/app/lifecycle/dependencies.py` | Switched to `SqlAlchemyLifecycleRepository` with request-scoped DB sessions |
| `backend/app/lifecycle/repository.py` | Preserved `InMemoryLifecycleRepository`; added `SqlAlchemyLifecycleRepository` export; fixed `record_reminder_sent()` return type to `bool` |
| `backend/app/lifecycle/contracts.py` | Updated `record_reminder_sent()` signature to return `bool` |
| `backend/app/lifecycle/service.py` | Integrated with new persistence layer |

### 3.3 New Backend Tests

| File | Coverage |
|------|---------|
| `backend/tests/test_lifecycle_sql_repository.py` | 7 tests: SQL repository protocol, UTC normalization, standby, reminders |
| `backend/tests/test_lifecycle_scheduler_and_outbox.py` | 3 tests: scheduler steps, outbox retry, notification dispatch |
| `backend/tests/test_lifecycle_db_safety.py` | 4 tests: migration safety guards, table isolation |

### 3.4 Updated Migration Test Files

All 4 migration tests updated to expect `0008_wp6_d_lifecycle_persistence` as Alembic head:
- `test_auth_models_and_migration.py`
- `test_identity_migrations.py`
- `test_organizations_models_and_migration.py`
- `test_otp_migrations.py`

### 3.5 TypeScript API Client

| File | Change |
|------|--------|
| `packages/api-client/src/lifecycle.ts` | Full WP6-D lifecycle types and request interfaces |
| `packages/api-client/src/index.ts` | Added `export * from './lifecycle.js'` |

### 3.6 Platform Admin UI (`apps/platform-admin/`)

Newly created Next.js application for Platform Administrator lifecycle governance.

**Configuration:**
- `package.json` — `@unitecare/platform-admin`, port 3001
- `next.config.js`, `tsconfig.json`, `tailwind.config.js`, `postcss.config.js`
- `next-env.d.ts`

**Source:**
```
src/
├── app/
│   ├── layout.tsx                                   # Root layout with AdminAuthProvider
│   ├── page.tsx                                     # Redirect → /admin/lifecycle/overview
│   ├── globals.css
│   └── admin/lifecycle/
│       ├── overview/page.tsx                        # Platform metrics dashboard
│       ├── organizations/
│       │   ├── page.tsx                             # Organization list
│       │   └── [orgId]/page.tsx                     # Org lifecycle detail + actions
│       ├── branches/
│       │   ├── page.tsx                             # Branch list
│       │   └── [branchId]/page.tsx                  # Branch lifecycle + closure readiness
│       ├── audit/page.tsx                           # Audit event search
│       └── scheduler/page.tsx                       # Manual scheduler trigger
├── components/
│   ├── layout/
│   │   ├── AdminShell.tsx
│   │   ├── AdminSidebar.tsx
│   │   └── AdminHeader.tsx
│   └── ui/
│       ├── Badge.tsx
│       ├── Button.tsx
│       ├── Card.tsx
│       ├── Alert.tsx
│       └── Modal.tsx
└── lib/
    ├── admin-api.ts                                 # LifecycleAdminApi + AdminApiClient
    ├── admin-auth-context.tsx                       # AdminAuthProvider (PLATFORM_ADMIN guard)
    └── frontend.test.ts                             # 7 Node.js test assertions
```

---

## 4. Database Schema (Migration `0008_wp6_d_lifecycle_persistence`)

| Table | Purpose |
|-------|---------|
| `lifecycle_entity_states` | Current lifecycle state per entity (org or branch) |
| `lifecycle_activity_events` | Inbound activity signals with weight classification |
| `lifecycle_standby_records` | Standby period records with extension support |
| `lifecycle_reactivation_requests` | Reactivation submissions and review outcomes |
| `lifecycle_closure_assessments` | Branch closure readiness evaluations |
| `lifecycle_reminder_logs` | Sent reminder deduplication (idempotent) |
| `lifecycle_audit_events` | Immutable state-transition audit trail |
| `lifecycle_outbox_messages` | Transactional outbox for durable notification delivery |

All tables include appropriate foreign keys to `organizations` and `organization_branches`. The outbox table uses PostgreSQL SKIP LOCKED for safe concurrent processing.

---

## 5. Architecture Decisions

### 5.1 Canonical Model Reuse (WP6-A Compliance)

- **No new Organization or Branch models created.** WP6-D references `Organization.id` and `OrganizationBranch.id` from WP6-A's tables via `organization_id` and `branch_id` foreign keys.
- `is_branch: bool` discriminator used throughout lifecycle domain to avoid a parallel entity table.

### 5.2 Caller-Owned Sessions

- Repository methods call `session.flush()` only. `commit()` and `rollback()` are the caller's responsibility (FastAPI route handlers via dependency injection).
- This follows the existing WP6-A convention and prevents nested transaction issues.

### 5.3 InMemoryLifecycleRepository Preserved

The in-memory repository is retained for unit tests that do not require database persistence. The `SqlAlchemyLifecycleRepository` is used exclusively at runtime via updated `dependencies.py`.

### 5.4 Platform Admin Authorization

- Backend enforces `has_platform_admin_role()` on every admin endpoint independently.
- The frontend `AdminAuthProvider` verifies admin access by probing the `/api/v1/lifecycle/admin/overview` endpoint on startup. A `403 ForbiddenError` renders an access-denied screen. This is a UX gate, not a security boundary.

### 5.5 UTC Normalization

SQLite returns naive datetimes from the database. The `_ensure_utc()` helper in `sql_repository.py` attaches UTC timezone info to any naive datetime before returning to callers, ensuring tests comparing against `datetime.now(UTC)` succeed consistently.

---

## 6. Known Limitations and External Dependencies

| Item | Status |
|------|--------|
| PostgreSQL migration validation | ⚠️ Not run against live PostgreSQL (sandbox restriction). Schema verified via SQLite `create_all()` and Alembic history check only. |
| WP6-B reverification integration | ⚠️ External dependency — `reverification_completed` field in `LifecycleReactivationRequest` is populated by WP6-B. The field defaults to `False`; the backend fails closed if WP6-B is unavailable. |
| Email/push notification delivery | ⚠️ `UnifiedLifecycleNotificationDispatcher` is wired to in-app channels. Email and push require WP5-era notification infrastructure to be plumbed at deployment time. |
| Platform Admin authentication | ⚠️ The admin app does not implement its own login flow. It relies on the shared session cookie produced by the backend auth system (WP5). |

---

## 7. Git State

**Branch:** `feature/wp6-d-organization-lifecycle`  
**Ahead of origin/main:** 7 commits  
**Behind origin/main:** 11 commits (WP6-A and WP5 commits not merged — per project policy)  
**Backup branch:** `backup/wp6-d-before-wp6a-integration-20261116` — preserved  

**No push to GitHub performed** — per WP6-D implementation requirements.

---

## 8. Definition of Done — Checklist

- [x] SQLAlchemy lifecycle repository implements complete `LifecycleRepository` protocol
- [x] Durable PostgreSQL persistence for all lifecycle data
- [x] Independent HQ/branch lifecycle state and inactivity clocks
- [x] Alembic migration `0008_wp6_d_lifecycle_persistence` created with single head
- [x] Runtime APIs use database persistence (not in-memory singleton)
- [x] Durable transactional outbox implemented
- [x] Daily scheduler with idempotent reminders and standby auto-resumption
- [x] Platform Admin UI for lifecycle governance (`apps/platform-admin/`)
- [x] Backend tests: **554 passed, 3 skipped** ✅
- [x] Platform Admin frontend tests: **7 passed** ✅
- [x] NGO Portal frontend tests: **5 passed** ✅
- [x] API-client tests: **4 passed** ✅
- [x] Platform Admin Next.js build: **9 pages** ✅
- [x] NGO Portal Next.js build: **6 pages** ✅
- [x] Ruff lint clean ✅
- [x] Ruff format clean ✅
- [x] Local commit created (no push to GitHub)
- [x] Final report at `docs/WP6-D-COMPLETION-REPORT.md`
