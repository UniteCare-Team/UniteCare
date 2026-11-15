# UNITÉCARE — WORK PACKAGE 6 DATABASE INTEGRATION REPORT
## Unified Schema Architecture, Constraints, Referential Integrity & Alembic Migration Chain

- **Database Architect / QA Lead:** Senior Integration & Quality Assurance Lead
- **Target Branch:** `integration/wp6-foundation`
- **Worktree Directory:** `/home/dev2/.gemini/antigravity/worktrees/UniteCare/wp6_integration`
- **Linear Migration Head:** `0009_wp6_d_lifecycle_and_activity`
- **Database Engine Target:** PostgreSQL 18.6 (Psycopg 3, SQLAlchemy 2.0)
- **Date:** November 15, 2026

---

## 1. Executive Summary & Migration Topology

Work Package 6 integrates models across four domain modules into a single, unified database schema.

To guarantee deterministic database upgrades, eliminate merge conflicts, and prevent competing heads, the integration establishes a single linear Alembic migration chain:

```
[0001_initial_baseline]
         │
[0002_wp5_a_identity_core] (Users, UserIdentifiers, RBAC)
         │
    ┌────┴──────────────────────────┐
    │                               │
[0003_wp5_b_passwords]    [0003_wp5_c_otp_challenges]
    │                               │
    └────┬──────────────────────────┘
         │
[0004_wp5_bc_auth_merge]
         │
[0005_wp5_d_sessions] (Sessions, Device Trust)
         │
[0006_wp6_a_organization_core] (Organizations, Branches)
         │
[0007_wp6_b_onboarding_and_verification] (Applications, Revisions, Documents, Reviews)
         │
[0008_wp6_c_governance_and_invitations] (Owners, Admin Invitations, Transfers, Policies)
         │
[0009_wp6_d_lifecycle_and_activity] (HEAD: Activity Logs, Standby, Closure Readiness)
```

### Verification Result:
`uv run alembic heads` confirms exactly **ONE** head: `0009_wp6_d_lifecycle_and_activity`.

---

## 2. Integrated Table Catalog

The integrated WP6 schema introduces 19 tables across the four functional streams:

| Table Name | Owning Workstream | Primary Key | Key Foreign Keys & Target | Indexes & Constraints |
|---|---|---|---|---|
| `organizations` | WP6-A (Org Core) | `id UUID` | None (Root Entity) | Unique `slug`; Indexes on `status`, `verification_status`, `category`, `registration_number` |
| `organization_branches` | WP6-A (Org Core) | `id UUID` | `organization_id → organizations(id)` (`RESTRICT`) | Unique `(organization_id, branch_code)`; Index on `operational_status`, `is_headquarters` |
| `applicant_email_verification_challenges` | WP6-B (Onboarding) | `id UUID` | None | Unique `token_hash`; Index on `email` |
| `organization_applications` | WP6-B (Onboarding) | `id UUID` | `applicant_user_id → users(id)`, `organization_id → organizations(id)`, `previous_application_id → organization_applications(id)` | Indexes on `applicant_user_id`, `status`, `registration_number`, `district` |
| `application_revisions` | WP6-B (Onboarding) | `id UUID` | `application_id → organization_applications(id)` (`CASCADE`), `submitted_by_user_id → users(id)` | Unique `(application_id, revision_number)`; Index on `application_id` |
| `organization_documents` | WP6-B (Onboarding) | `id UUID` | `application_id → organization_applications(id)` (`CASCADE`) | Indexes on `application_id`, `document_type` |
| `organization_verification_reviews` | WP6-B (Onboarding) | `id UUID` | `application_id → organization_applications(id)` (`CASCADE`), `reviewer_user_id → users(id)` | Index on `application_id` |
| `application_correction_requests` | WP6-B (Onboarding) | `id UUID` | `application_id → organization_applications(id)` (`CASCADE`), `reviewer_user_id → users(id)` | Index on `application_id` |
| `duplicate_organization_candidates` | WP6-B (Onboarding) | `id UUID` | `target_application_id → organization_applications(id)` (`CASCADE`), `matched_application_id → organization_applications(id)`, `matched_organization_id → organizations(id)` | Index on `target_application_id` |
| `organization_owners` | WP6-C (Governance) | `id UUID` | `organization_id → organizations(id)` (`RESTRICT`), `user_id → users(id)` (`RESTRICT`), `appointed_by_user_id → users(id)` | Unique partial index `(organization_id, user_id)` where `status = 'active'`; Unique partial index on `(organization_id)` where `is_primary_representative = TRUE` |
| `organization_admin_invitations` | WP6-C (Governance) | `id UUID` | `organization_id → organizations(id)` (`RESTRICT`), `branch_id → organization_branches(id)` (`RESTRICT`), `invited_by_user_id → users(id)` | Unique `token_hash`; Indexes on `organization_id`, `recipient_email` |
| `ownership_transfer_requests` | WP6-C (Governance) | `id UUID` | `organization_id → organizations(id)`, `current_owner_user_id → users(id)`, `proposed_owner_user_id → users(id)` | Check `current_owner_user_id <> proposed_owner_user_id` |
| `governance_approvals` | WP6-C (Governance) | `id UUID` | `transfer_request_id → ownership_transfer_requests(id)` (`CASCADE`), `approver_user_id → users(id)` | Unique `(transfer_request_id, approver_user_id, approval_type)` |
| `organization_governance_policies` | WP6-C (Governance) | `id UUID` | `organization_id → organizations(id)` (`CASCADE`) | Unique `(organization_id, version)` |
| `organization_governance_history` | WP6-C (Governance) | `id UUID` | `organization_id → organizations(id)` (`RESTRICT`), `actor_user_id → users(id)` | Audit trail table |
| `organization_outbox_events` | WP6-C (Governance) | `id UUID` | `organization_id → organizations(id)` (`CASCADE`), `branch_id → organization_branches(id)` | Outbox table for transactional event publishing |
| `organization_activity_logs` | WP6-D (Lifecycle) | `id UUID` | `organization_id → organizations(id)` (`CASCADE`), `branch_id → organization_branches(id)`, `actor_user_id → users(id)` | Indexes on `organization_id`, `branch_id`, `recorded_at` |
| `organization_standby_periods` | WP6-D (Lifecycle) | `id UUID` | `organization_id → organizations(id)` (`CASCADE`), `branch_id → organization_branches(id)`, `declared_by_user_id → users(id)` | Indexes on `organization_id`, `status` |
| `branch_closure_readiness_checks` | WP6-D (Lifecycle) | `id UUID` | `branch_id → organization_branches(id)` (`CASCADE`), `organization_id → organizations(id)`, `requested_by_user_id → users(id)` | Index on `branch_id` |

---

## 3. Referential Integrity & Deletion Policies

1. **`RESTRICT` Deletion Protection**:
   - `users.id` referenced by `organization_owners`, `organization_applications`, and `organization_admin_invitations` uses `ON DELETE RESTRICT`. A user account cannot be dropped if it owns an active organization or submitted an application under review.
   - `organizations.id` referenced by `organization_branches` and `organization_owners` uses `ON DELETE RESTRICT`. A legal organization identity cannot be deleted if active branches or ownership records exist.
2. **`CASCADE` for Subordinate Operational Records**:
   - `application_revisions`, `organization_documents`, `organization_verification_reviews`, and `application_correction_requests` cascade on deletion of their parent `organization_applications` record.
   - `governance_approvals` cascade on deletion of `ownership_transfer_requests`.
3. **`SET NULL` for Optional/Historical Targets**:
   - `intended_user_id` and `accepted_by_user_id` in `organization_admin_invitations` set to `NULL` if a user is purged.
   - `organization_id` in `organization_applications` sets to `NULL` if an unlinked organization draft is deleted prior to approval.

---

## 4. Constraint Validation & Migration Upgrades

### Automated Test Verification:
1. `tests/test_organizations_models_and_migration.py` passed all 7 tests.
2. `tests/test_identity_migrations.py` passed all linear ancestry tests.
3. `tests/test_otp_migrations.py` passed merged auth head tests.
4. `tests/test_auth_models_and_migration.py` passed all credential tests.
5. `tests/test_governance_domain.py` and `test_governance_invitations.py` passed all 25 tests verifying constraint enforcement.
