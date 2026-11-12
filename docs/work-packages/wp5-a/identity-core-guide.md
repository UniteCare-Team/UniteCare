# WP5-A Identity Core & Database Guide

**Package:** `backend/app/identity/`  
**Migration:** `backend/migrations/versions/0002_wp5_a_identity_core.py`  
**Contract:** [wp5-identity-contract.md](../../contracts/wp5-identity-contract.md)

---

## 1. Architecture & File Layout

```text
backend/app/identity/
├── __init__.py       # Public exports for WP5-B, WP5-C, WP5-D, and domain WPs
├── enums.py          # AccountStatus, IdentifierType, RoleCode, ScopeType, AuthMethod, AuthAssuranceLevel
├── exceptions.py     # Framework-agnostic IdentityError hierarchy
├── normalizers.py    # Email, E.164 phone, jurisdiction code, and scope key normalization
├── contracts.py      # Immutable ScopeContext, RoleGrantDTO, AuthenticatedPrincipal
├── models.py         # SQLAlchemy 2.x ORM models (UserAccount, UserIdentifier, UserRoleGrant)
├── repository.py     # Synchronous SQLAlchemy repository (caller-owned transactions)
└── service.py        # IdentityService orchestrating account lifecycle, identifiers, roles & principals
```

---

## 2. Database Tables

### `users` (`UserAccount`)
- Stores one canonical row per human account (`id` UUID PK, `status`, `status_changed_at`, `status_reason`, `created_at`, `updated_at`).
- Valid statuses enforced by `ck_users_status_valid`: `active`, `restricted`, `suspended`, `deactivated`, `banned`.
- **Zero credentials/secrets/business profiles** live in this table.

### `user_identifiers` (`UserIdentifier`)
- Stores normalized `email` and international E.164 `phone` login identifiers (`user_id` FK → `users.id` with `ON DELETE RESTRICT`).
- Uniqueness across the platform: `uq_user_identifiers_type_value` on `(identifier_type, normalized_value)`.
- Integrity checks:
  - `ck_user_identifiers_primary_verified`: an unverified identifier cannot be primary.
  - `ck_user_identifiers_verified_timestamp`: `is_verified` and `verified_at` must stay consistent.
  - `ix_user_identifiers_primary`: partial unique index ensuring at most one primary identifier per `(user_id, identifier_type)`.

### `user_role_grants` (`UserRoleGrant`)
- Stores capability assignments (`role_code`, `scope_type`, `scope_id`, `jurisdiction_code`, `scope_key`, `granted_at`, `granted_by_user_id`, `revoked_at`, `revoked_by_user_id`).
- `ck_user_role_grants_role_code_valid` locks `role_code` to the 13 approved platform role codes.
- `ix_user_role_grants_unique_active` prevents duplicate active (non-revoked) grants for `(user_id, role_code, scope_key)` while preserving historical revoked rows.

---

## 3. Repository & Transaction Usage

`IdentityRepository` and `IdentityService` **never** call `session.commit()` or `session.rollback()`. Callers (API routes or WP5-B/C/D auth services) own the database transaction:

```python
from app.database.session import get_db
from app.identity import AuthMethod, IdentifierType, IdentityService

def example_login_lookup(session, raw_email: str):
    identity = IdentityService(session)
    found = identity.find_user_by_identifier(
        IdentifierType.EMAIL,
        raw_email,
        require_verified=True,
    )
    if found is None:
        return None
    user, identifier = found
    principal = identity.build_authenticated_principal(
        user.id,
        auth_method=AuthMethod.PASSWORD,
        verified_identifier=identifier,
    )
    return principal
```

---

## 4. Migration Process

1. Ensure `DATABASE_URL` points to your isolated target PostgreSQL database (never a shared/production database).
2. Inspect revision history:
   ```bash
   cd backend && uv run alembic history
   ```
3. Preview SQL offline before applying:
   ```bash
   cd backend && uv run alembic upgrade head --sql
   ```
4. Apply or roll back on an isolated database:
   ```bash
   cd backend && uv run alembic upgrade head
   cd backend && uv run alembic downgrade 0001_initial_baseline
   ```

---

## 5. Known Limitations & Deferred Integrations

- **Deferred Foreign Keys on `user_role_grants.scope_id`:** `organizations` (WP6), `organization_branches` (WP6), and `government_jurisdictions` (WP12) tables do not exist yet. WP6 and WP12 must validate target entities before calling `IdentityService.grant_role()`.
- **Authentication & Sessions:** Password hashing/MFA (WP5-B), OTP generation/rate limits (WP5-C), and sessions/RBAC middleware (WP5-D) are intentionally excluded from WP5-A.
- **Live PostgreSQL Integration Verification:** In `dev4`'s environment, `TEST_DATABASE_URL` is not configured, so PostgreSQL-specific live migration and connectivity tests skip cleanly until `TEST_DATABASE_URL` is supplied.

