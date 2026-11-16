# Incident Report: WP6-A PostgreSQL Test Database Cleanup

**Incident Reference:** INC-20261115-WP6A-DB-CLEANUP  
**Date:** 2026-11-15  
**Severity:** Medium (Development & Integration Impact, Zero Production Impact)  
**Status:** Remediated & Safeguards Enforced  
**Reporter / Lead:** Sougata Ghosh (Integration Lead & WP6-D Owner)  

---

## 1. Executive Summary

During WP6-A development and migration test execution, an automated teardown or migration downgrade operation was executed against the local PostgreSQL test database. This operation deleted seven core database tables belonging to the WP5 authentication and identity foundation. While no production data was impacted, the action disrupted local testing across shared developer worktrees. Furthermore, while an incident notification to the WP6-B owner was drafted by the WP6-A developer, it was **not dispatched**. 

This report documents the confirmed facts, unknowns, architectural consequences, and the concrete test-safety safeguards implemented in WP6-D to prevent recurrence.

---

## 2. Confirmed Facts

1. **Target Environment:**
   - **Database Name:** `unitecare_test_db`
   - **Target Host:** `localhost` / `127.0.0.1`
   - **Target Port:** `5433` (configured via ADR 003)
   - **Schema:** `public`
   - **Environment Type:** Local shared developer test database (distinct from isolated GitHub Actions CI ephemeral service containers).

2. **Tables Dropped / Deleted (7 Tables):**
   The seven deleted tables belonged to the WP5 identity, credentials, OTP challenges, and session models:
   - `users` (WP5-A Identity Core)
   - `user_identifiers` (WP5-A Identity Core)
   - `user_role_grants` (WP5-A Identity Core)
   - `user_password_credentials` (WP5-B Password Credentials)
   - `user_mfa_credentials` (WP5-B MFA Credentials)
   - `otp_challenges` (WP5-C Mobile OTP)
   - `user_sessions` (WP5-D Sessions)

3. **Data Impact:**
   - **Production Data:** Zero impact. Production databases are strictly isolated and credentials are not present in development or test configurations.
   - **Test Data:** Seeded test fixtures and migration state on the shared local test database were destroyed, requiring manual re-migration (`alembic upgrade head`).

4. **Stakeholder Communication Status:**
   - **WP6-B Owner Notification:** A notification to the WP6-B developer was drafted by the WP6-A owner, but **was not dispatched**. No record or evidence of transmission exists in Git history or communication channels.
   - **WP6-C / WP6-D Owners:** Became aware through audit of repository history and test failure inspection.

---

## 3. Unknowns

1. **Exact Trigger Mechanism:**
   - Whether the deletion occurred via an automated `pytest` fixture executing an unconstrained `alembic downgrade base` / `Base.metadata.drop_all()`, or via a manual database management script execution.
2. **Concurrent Test Activity:**
   - Whether WP6-B or WP6-C developers had active test runs executing simultaneously against port 5433 at the exact moment of table deletion.

---

## 4. Consequences & Risks Identified

1. **Shared Database Contention:**
   - In local developer setups without containerized process isolation, multiple Git worktrees (`UniteCare-wp6-a`, `UniteCare-wp6-d`, etc.) share the same PostgreSQL port `5433` and database `unitecare_test_db`. Destructive teardown in one worktree invalidates the test fixtures of parallel worktrees.
2. **Silent Connection Fallback Risk:**
   - Risk of test harnesses falling back from missing `TEST_DATABASE_URL` to `DATABASE_URL`, potentially running test teardown against development or staging databases.
3. **Lack of Notification Dispatch:**
   - Undispatched communications leave peer engineers debugging unexpected missing-relation errors (`UndefinedTable: relation "users" does not exist`) without context.

---

## 5. Corrective Actions & WP6-D Safeguards (Phase 5)

To ensure robust database safety across all current and future work packages, the following safeguards are implemented and enforced:

1. **Strict No-Fallback Test Database URL Resolution:**
   - Tests requiring PostgreSQL must strictly read `TEST_DATABASE_URL`.
   - Never silently fall back to `DATABASE_URL` or `UNITECARE_DATABASE_URL`.
   - If `TEST_DATABASE_URL` is absent, live database tests must be skipped with an explicit reason (`pytest.skip("TEST_DATABASE_URL not configured")`).

2. **Database Target Whitelisting (`validate_test_database_url`):**
   - The target database name must be explicitly verified to be `unitecare_test_db`.
   - Host must be `localhost` or `127.0.0.1`.
   - Port must be `5433`.
   - Connections to any other database, host, or port are rejected immediately with a `ValueError`.

3. **Ban on Destructive Downgrades and Drops on Shared Databases:**
   - No test fixture or migration test may issue `DROP TABLE` or `alembic downgrade` against a shared `unitecare_test_db`.
   - SQLite in-memory (`sqlite:///:memory:`) must be used for schema verification, upgrade/downgrade validation, and repository isolation tests.
   - PostgreSQL concurrency, advisory locking, and partial index tests must operate using transactional rollbacks (`session.rollback()`) or table-isolated temporary schemas, rather than table destruction.

4. **Formal Communication Protocol:**
   - Ensure the drafted notification regarding WP6-A test database state is formally communicated to WP6-B and WP6-C developers.
   - Document shared migration heads and schema contracts before merging.
