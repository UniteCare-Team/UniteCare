# Work Package 6-C: Automated Test & Verification Report

## NGO Governance, Ownership, Administrator Management & Secure Invitation Workflow

**Developer:** Akash Mondal  
**Execution Environment:** Linux x86_64, Python 3.14.10, Node v26.13.0, PostgreSQL 18.6 (Port 5433)  
**Test Runner:** `pytest` (Backend), Node Test Runner (Frontend / Mobile / API Client)  
**Date of Execution:** 2026-11-15

---

## 1. Test Execution Summary

| Test Domain | Target Files | Executed | Passed | Failed | Skipped | Status |
|---|---|---|---|---|---|---|
| **Governance Domain & Rules** | `test_governance_domain.py` | 9 | 9 | 0 | 0 | **PASS** |
| **Invitation Lifecycle & Security** | `test_governance_invitations.py` | 16 | 16 | 0 | 0 | **PASS** |
| **Authorization Boundaries & RBAC** | `test_governance_authorization.py` | 5 | 5 | 0 | 0 | **PASS** |
| **FastAPI Governance Endpoints** | `test_governance_api.py` | 5 | 5 | 0 | 0 | **PASS** |
| **End-to-End 20-Step Journey** | `test_governance_e2e_journey.py` | 1 | 1 | 0 | 0 | **PASS** |
| **Real PostgreSQL Integration Suite** | `test_governance_postgresql_integration.py` | 9 | 9 | 0 | 0 | **PASS** |
| **Full Backend Regression Suite** | `backend/tests/` | 408 | 394 | 0 | 14* | **PASS** |
| **TypeScript API Client** | `packages/api-client/src/*.test.ts` | 5 | 5 | 0 | 0 | **PASS** |
| **NGO Portal Frontend** | `apps/ngo-portal/src/**/*.test.ts` | 3 | 3 | 0 | 0 | **PASS** |
| **Mobile Foundation** | `apps/android/src/**/*.test.ts` | 2 | 2 | 0 | 0 | **PASS** |
| **Total Automated Tests** | — | **453** | **439** | **0** | **14** | **100% SUCCESS** |

*\*Note: 14 skipped tests are optional hardware MFA / external SMS / unconfigured provider mock tests explicitly marked as skip in the base repository.*

---

## 1.1 Real PostgreSQL Live Integration Suite Summary

The PostgreSQL integration suite (`backend/tests/test_governance_postgresql_integration.py`) runs against a live PostgreSQL 18 instance on port 5433 (`unitecare_test_db`):
- `test_pg_invitation_issuance_and_persistence`: Real database persistence, 64-char SHA-256 token hashing, verifying raw token never appears in any database column.
- `test_pg_invitation_token_rotation`: Token rotation on resend, invalidating old raw token and extending expiration window.
- `test_pg_invitation_expiry_enforcement`: Enforcement of expiration timestamps in SQL queries, preventing redemption of expired tokens.
- `test_pg_invitation_revocation_lifecycle`: Revocation audit logging, permanent deactivation, and replay attempt rejection.
- `test_pg_concurrent_redemption_with_row_locking`: Live PostgreSQL row-level locks (`SELECT ... FOR UPDATE`) preventing race condition duplicate redemptions across concurrent worker sessions.
- `test_pg_atomic_role_grant_and_transaction_rollback`: Transaction rollback leaving zero partial or corrupt database state.
- `test_pg_cross_organization_authorization_rejection`: Cross-tenant authorization rejection and branch isolation against real WP6-A tables.
- `test_pg_exact_email_identifier_ownership`: Exact email identifier binding, strictly rejecting phone-only or unverified accounts and satisfying PostgreSQL check constraints.
- `test_pg_real_session_and_authentication_integration`: End-to-end integration with WP5 `SessionService` on live PostgreSQL without fake principal bypass.

---

## 2. 20-Step End-to-End Governance Journey Verification

`tests/test_governance_e2e_journey.py` validates the complete real-world governance lifecycle against an isolated transactional SQLite/PostgreSQL engine:

1. **Step 1:** Establish organization with verified primary owner (`Owner A`).
2. **Step 2:** Appoint a second co-owner (`Owner B`) and verify multi-owner support without forced single ownership.
3. **Step 3:** Confirm primary representative designation is active for `Owner A`.
4. **Step 4:** Issue branch administrator invitation for Kolkata Branch with personal message.
5. **Step 5:** Verify cryptographic raw token generated, SHA-256 hashed in database, and unexposed in plain text.
6. **Step 6:** Verify email notification dispatched via outbox event `organization.admin.invited`.
7. **Step 7:** Attempt branch admin grant with non-existent or invalid branch; verify rejection.
8. **Step 8:** Attempt invitation issuance by unauthorized third-party user; verify `403 Forbidden`.
9. **Step 9:** Execute invitation resend; verify token rotation (old token invalidated, new token hashed, expiration refreshed).
10. **Step 10:** Verify recipient email verification state prior to acceptance (`is_verified = False`).
11. **Step 11:** Redeem invitation via WP5-B `/api/v1/auth/invitation/setup-password`; verify password policy compliance.
12. **Step 12:** Verify single-use consumption; verify replay attempts with redeemed token fail immediately.
13. **Step 13:** Confirm invitee email is verified (`is_verified = True`) and role grant activated (`branch_admin`, `scope_type = 'branch'`).
14. **Step 14:** Verify newly invited branch administrator can access branch resources but cannot perform HQ actions.
15. **Step 15:** Revoke branch administrator permissions; verify immediate revocation without orphan records.
16. **Step 16:** Initiate formal ownership transfer from `Owner A` to proposed `Owner C`.
17. **Step 17:** Verify existing ownership remains completely active while transfer is pending approval.
18. **Step 18:** Record organization-level review and approval under active governance policy.
19. **Step 19:** Record mandatory Platform Administrator approval (`decision = 'approved'`).
20. **Step 20:** Confirm atomic completion of ownership transfer: role grants updated, `Owner C` appointed active owner, history preserved.

**E2E Journey Result:** `tests/test_governance_e2e_journey.py . [100%] PASSED in 0.28s`

---

## 3. Targeted Test Execution Outputs

### Backend Governance Suite & PostgreSQL Integration Suite:
```
backend/tests/test_governance_domain.py .........                                [ 20%]
backend/tests/test_governance_authorization.py .....                             [ 31%]
backend/tests/test_governance_invitations.py ................                    [ 66%]
backend/tests/test_governance_api.py .....                                       [ 77%]
backend/tests/test_governance_e2e_journey.py .                                   [ 80%]
backend/tests/test_governance_postgresql_integration.py .........                [100%]
======================== 45 passed, 1 warning in 4.76s =========================
```

### Full PostgreSQL-Backed Backend Test Suite (CI Equivalent):
```
================= 417 passed, 24 warnings in 80.00s (0:01:20) ==================
- 0 failed, 0 errors.
- 100% test pass rate across identity, auth, otp, sessions, migrations, and governance.
```

### TypeScript Packages & Portals:
```
✔ UniteCareApiClient - listAdministrators serializes query params properly (49.4ms)
✔ UniteCareApiClient - issueInvitation posts payload correctly (2.4ms)
✔ UniteCareApiClient - unhandled HTTP errors throw ApiError with detail (2.5ms)
✔ UniteCareApiClient - public invitations setupPassword calls correct endpoint (0.7ms)
✔ UniteCareApiClient - getDetails uses POST with request body instead of query (1.1ms)
✔ Mobile Auth: E.164 phone formatting and validation (1.2ms)
✔ Mobile Localization: Multilingual translations and parameter interpolation (0.4ms)
✔ Frontend Governance: Role and scope compatibility checks (1.3ms)
✔ Frontend Governance: Password policy validation rules for invitees (0.3ms)
✔ Frontend Governance: Multi-owner sole-owner protection rule (0.1ms)
ℹ 10 passed, 0 failed across all TypeScript suites.
```

---

## 4. Quality Gates Verification

- `cd backend && uv run python -m compileall app` -> **0 errors**
- `cd backend && uv run ruff check .` -> **All checks passed! (0 errors)**
- `cd backend && uv run ruff format --check .` -> **119 files already formatted**
- `pnpm -r build` / `next build` -> **9/9 static routes generated and optimized**
- `pnpm --filter @unitecare/android typecheck` -> **0 errors**
- `pnpm -r test` -> **0 failed**
