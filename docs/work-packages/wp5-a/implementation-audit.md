# WP5-A Implementation Audit — Existing Backend & Database State

**Work Package:** WP5-A (Identity Core & Database Foundation)  
**Branch:** `feature/wp5-a-identity-core`  
**Worktree:** `/home/dev4/UniteCare-wp5-a`  
**Base Commit:** `6cef8e5` (`feat: establish UniteCare backend foundation`)

---

## 1. Existing Architecture & Conventions

The repository is structured as a unified monorepo with a **modular monolith** backend (`backend/`):

- **Runtime & Package Management:** Python `3.14.10` managed with `uv` (`UV_PROJECT_ENVIRONMENT` outside the repository per ADR 007).
- **Web Framework:** FastAPI (`app/main.py`) using an application factory `create_app(settings)`.
- **Configuration:** Pydantic Settings (`app/core/config.py`) reading `UNITECARE_*` environment variables and `DATABASE_URL`.
- **Logging & Exceptions:** Centralized logging with sensitive-data redaction (`app/core/logging.py`) and sanitized HTTP/validation/unhandled exception handlers (`app/core/exceptions.py`).
- **Database Layer:** Synchronous SQLAlchemy 2.1.x + Psycopg 3 (`app/database/base.py`, `app/database/engine.py`, `app/database/session.py`).
  - `get_db()` yields a `Session` with `autoflush=False`, `autocommit=False`, `expire_on_commit=False`, and closes it in `finally`.
  - **Transaction Ownership:** Explicitly belongs to the application/service layer, never to `get_db()` or repositories.
- **API Routing:** Versioned under `/api/v1` (`app/api/v1/router.py`), currently exposing `/api/v1/health/live` and `/api/v1/health/ready`.
- **Testing & Quality:** `pytest` (48 passed, 3 skipped because `TEST_DATABASE_URL` is unset), `ruff check .` (clean), `ruff format --check .` (clean).

---

## 2. Existing Identity-Related Implementation

There is **no existing identity, user, role, credential, or session implementation** in `backend/app/`:

- No `users`, `accounts`, `roles`, or `auth` packages or ORM models exist.
- `Base.metadata` is currently empty.
- No authentication endpoints or middleware exist.

---

## 3. Existing Database & Migration State (Alembic Audit)

An investigation of the reported Alembic discrepancy (`backend/alembic/` not present) confirmed the following:

1. **`script_location` in `backend/alembic.ini`:** Configured as `script_location = %(here)s/migrations` (line 5). Alembic is intentionally configured to use `backend/migrations/`, not `backend/alembic/`.
2. **Existing Alembic Environment:** `backend/migrations/env.py`, `backend/migrations/script.py.mako`, and `backend/migrations/versions/0001_initial_baseline.py` all exist and are tracked in Git (commit `6cef8e5`).
3. **Git Ignore Status:** `.gitignore` does not ignore `migrations/` or `versions/`.
4. **Baseline Revision:** `0001_initial_baseline` (`down_revision = None`) exists as an empty baseline migration. `uv run alembic history` runs cleanly and resolves `<base> -> 0001_initial_baseline (head)`.
5. **Live Database State:** PostgreSQL 18 is running on `localhost:5433`, but neither `DATABASE_URL` nor `TEST_DATABASE_URL` is configured in `dev4`'s environment (and no `.env` file exists in `backend/`). Live database credentials are intentionally isolated and not hardcoded.
6. **Gaps in Current Migration Setup:**
   - `backend/migrations/env.py` imports `Base` from `app.database.base`, but does not import domain model modules yet. Models must be imported before `target_metadata = Base.metadata` is evaluated so Alembic autogenerate and metadata checks discover them.
   - `backend/app/database/base.py` defines `Base(DeclarativeBase)` without a `MetaData(naming_convention=...)`, which should be added so indexes and constraints have consistent, deterministic names across all work packages.

**Conclusion:** Alembic is already initialized under `backend/migrations/` and does **not** need a second configuration or re-initialization. Only model discovery in `migrations/env.py` and naming conventions in `app/database/base.py` are needed before creating revision `0002`.

---

## 4. Missing Prerequisites & Required Changes

### Prerequisites
- Isolated test database URL (`TEST_DATABASE_URL` pointing to `localhost:5433/unitecare_test_db`) for live PostgreSQL migration execution and live integration tests. Without `TEST_DATABASE_URL`, live PostgreSQL tests follow the existing convention in `tests/test_database_integration.py` (skipping cleanly with reason) and migration SQL can be validated offline (`alembic upgrade head --sql`).

### Required Changes for WP5-A
1. **Shared Identity Contract (`docs/contracts/wp5-identity-contract.md`):** Canonical identity, login identifiers, account status lifecycle, role & scope vocabulary, authentication principal, cross-developer interfaces, and ownership boundaries for WP5-B, WP5-C, and WP5-D.
2. **SQLAlchemy `Base` Naming Convention (`backend/app/database/base.py`):** Add explicit PostgreSQL-friendly `naming_convention` to `Base.metadata`.
3. **Identity Module (`backend/app/identity/`):**
   - Domain enums, constants, value normalizers, exceptions, and shared principal/grant contracts.
   - SQLAlchemy 2.x ORM models (`UserAccount`, `UserIdentifier`, `UserRoleGrant`) with UUID PKs, constraints, partial unique indexes, and non-cascading history preservation rules.
   - Repository layer (`IdentityRepository`) accepting caller-managed `Session` without committing or opening new connections.
   - Lightweight identity domain/application service (`IdentityService`) for account lookup, identifier normalization/registration/verification state updates, status evaluation, and principal resolution.
4. **Alembic Model Discovery & Migration:** Import identity models in `backend/migrations/env.py` and add migration `0002_wp5_a_identity_core.py` (revises `0001_initial_baseline`).
5. **Tests & Documentation:** Unit, model, repository, offline DDL, and guarded PostgreSQL migration/integration tests.

---

## 5. Potential Integration Conflicts & Mitigations

| Potential Conflict | Mitigation |
| :--- | :--- |
| **WP5-B / WP5-C creating separate user tables** | Establish a single `users` (`UserAccount`) + `user_identifiers` (`UserIdentifier`) schema in WP5-A and expose typed repository/service interfaces in `app.identity`. |
| **Premature Foreign Keys to uncreated tables (NGOs, Branches, Jurisdictions)** | Store `scope_type` (`platform`, `organization`, `branch`, `government_jurisdiction`) and nullable `scope_id` / `jurisdiction_code` on `user_role_grants` without FK constraints to non-existent WP6/WP12 tables; document deferred FK or application-level validation strategy. |
| **Credentials or OTP/MFA/Session secrets leaking into `users`** | Explicitly forbid password hashes, OTP codes, MFA secrets, or session tokens in `users`. WP5-B/C/D own separate credential/challenge/session tables referencing `users.id`. |
| **Transaction ownership mismatch** | Repository methods only call `session.flush()` when needed to populate DB defaults/PKs; callers (services) own `commit()` and `rollback()`. |
| **Indian-only phone assumptions** | Normalize and validate all phone identifiers in E.164 international format (`+<country><number>`), supporting India (`+91...`) and international numbers. |

