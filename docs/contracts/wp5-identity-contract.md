# WP5 Shared Identity Contract

**Owner:** WP5-A (Identity Core & Database Foundation)  
**Consumers:** WP5-B (Password & MFA Auth), WP5-C (Mobile OTP Auth), WP5-D (Sessions & Centralized Authorization), WP6 (NGOs), WP7 (Volunteers & Social Workers), WP12 (Government Coordination)  
**Module Path:** `backend/app/identity/`

---

## 1. Purpose & Ownership Boundaries

UniteCare enforces **one canonical user identity per human account**. Users must never be duplicated across separate auth tables merely because they act as a volunteer, donor, field reporter, NGO staff member, or government official.

### Strict WP5 Ownership Matrix

| Work Package | Owner | Responsibilities | Explicitly Out of Scope |
| :--- | :--- | :--- | :--- |
| **WP5-A** | Krishnendu | Canonical `users`, `user_identifiers`, `user_role_grants` tables; account status & role/scope vocabularies; identifier normalization; `IdentityRepository`; `IdentityService`; `AuthenticatedPrincipal` contract | Passwords, MFA secrets, OTP codes/rate limits, session tokens, authorization middleware, NGO/volunteer business tables |
| **WP5-B** | Subhrangsu | Email/password credentials table (FK → `users.id`), password hashing/verification, Platform Admin mandatory MFA, NGO admin password login, password recovery | Creating competing user/role tables; modifying `users` to add password/MFA columns |
| **WP5-C** | Akash | Mobile OTP challenges/delivery/rate limits (referencing `users.id` / `user_identifiers.id`), volunteer NGO membership eligibility checks, independent worker OTP login, phone re-verification | Creating competing user/role tables; assuming Indian-only (`+91`) phone numbers |
| **WP5-D** | Sougata | Sessions table (FK → `users.id`), session lifecycle/revocation, authorization middleware, RBAC/scope permission enforcement, security audit integration | Creating competing user/role/principal schemas; mutating account status outside documented interfaces |
| **WP6 / WP7 / WP12** | Future WPs | NGO & Branch domain tables (WP6), Volunteer & Social Worker profiles/memberships (WP7), Government jurisdiction tables (WP12) | Adding premature FKs before target tables exist |

---

## 2. Canonical Identity (`users` / `UserAccount`)

Every human account is represented by exactly one row in `users`:

- **`id` (`UUID`, PK):** Internally generated UUIDv4 primary key. Never expose sequential integer IDs.
- **`status` (`AccountStatus`):** Current lifecycle state (`active`, `restricted`, `suspended`, `deactivated`, `banned`). Defaults to `active`.
- **`status_changed_at` (`TIMESTAMPTZ`):** UTC timestamp of the most recent status transition.
- **`status_reason` (`VARCHAR(255)`, nullable):** Optional non-PII administrative reason code/note.
- **`created_at` (`TIMESTAMPTZ`):** UTC creation timestamp.
- **`updated_at` (`TIMESTAMPTZ`):** UTC last-update timestamp.

### Hard Rules
1. **No credentials or tokens on `users`:** Password hashes, MFA secrets, OTP codes, and session tokens are strictly forbidden on `users`.
2. **No business profile data on `users`:** Names, addresses, skills, NGO registrations, or volunteer logs belong in WP6/WP7/WP11/WP12 profile tables referencing `users.id`.
3. **History preservation:** Identity records are **never** hard-deleted via cascading deletes (`ON DELETE RESTRICT` on all child tables). Account retirement uses `deactivated` or `banned`.

---

## 3. Login Identifiers (`user_identifiers` / `UserIdentifier`)

Authentication identifiers are stored in `user_identifiers` with a `MANY-TO-ONE` relationship to `users`.

### Fields
- **`id` (`UUID`, PK)**
- **`user_id` (`UUID`, FK → `users.id`, `ON DELETE RESTRICT`)**
- **`identifier_type` (`IdentifierType`):** `email` | `phone`
- **`normalized_value` (`VARCHAR(320)`):** Canonical normalized value.
- **`is_verified` (`BOOLEAN`):** Whether ownership has been cryptographically/OTP verified.
- **`verified_at` (`TIMESTAMPTZ`, nullable):** UTC timestamp of verification (`NULL` iff `is_verified = False`).
- **`is_primary` (`BOOLEAN`):** Primary identifier flag per `(user_id, identifier_type)`.
- **`created_at` / `updated_at` (`TIMESTAMPTZ`)**

### Normalization & Format Rules
- **Email (`IdentifierType.EMAIL`):** Trimmed, validated for `local@domain.tld` structure (max 254 chars, no whitespace/control chars), and lowercased (`normalize_email()`).
- **Phone (`IdentifierType.PHONE`):** Validated and normalized using Google's libphonenumber port (`phonenumbers` library via `normalize_phone()`):
  - **Explicit international `+` prefix required:** Numbers must begin with `+` followed by the country calling code. Local numbers without `+` (e.g., `9876543210`, `4155552671`) **MUST be rejected**—never silently assume `+91` or any default country.
  - **Assigned calling codes & numbering-plan validity:** Verifies that the international country calling code is officially assigned and that the number satisfies national numbering-plan constraints (length and valid prefix ranges).
  - **Normalized E.164 output:** Formatted to canonical international E.164 format (e.g., `+919876543210`).

### Constraints & Lifecycle Rules
1. **Global Uniqueness:** `(identifier_type, normalized_value)` is globally unique across all accounts. Duplicate identifiers raise `DuplicateIdentifierError`.
2. **Primary Identifier Integrity:**
   - An unverified identifier **cannot** be marked `is_primary = True` (`CHECK (NOT is_primary OR is_verified)`).
   - Each user may have **at most one** primary `email` and **at most one** primary `phone` (enforced via partial unique index on `(user_id, identifier_type) WHERE is_primary IS TRUE`).
3. **Login Eligibility:** Normal login flows in WP5-B and WP5-C **must** require `is_verified = True` (`require_verified=True`). Unverified identifiers may only be queried during initial verification/onboarding or phone re-verification flows.
4. **Identifier Changes & Recovery:** Adding a new email/phone creates an unverified record (`is_verified=False, is_primary=False`). Promoting it to primary happens atomically upon verification, demoting any previous primary identifier of the same type. Unverified pending identifiers may be removed; verified identifiers should be retained or rotated only through verified workflows.

---

## 4. Account Status Vocabulary (`AccountStatus`)

| Status Code | Meaning | Authentication (WP5-B / WP5-C) | Authorization & Sessions (WP5-D) |
| :--- | :--- | :--- | :--- |
| `active` | Normal standing account | **Allowed** | Full role/scope authorization applies |
| `restricted` | Account under capability limits (e.g., review/compliance hold) | **Allowed** (`principal.is_restricted == True`) | Restricted access per WP5-D policy: read-only or self-service remediation only; privileged/unrestricted mutations blocked |
| `suspended` | Temporary administrative suspension | **Denied** (`AccountStatusBlockedError`) | Existing sessions rejected/revoked; all API access denied |
| `deactivated` | Account voluntarily or administratively deactivated (reversible) | **Denied** (`AccountStatusBlockedError`) | Existing sessions rejected/revoked; all API access denied |
| `banned` | Permanent platform ban | **Denied** (`AccountStatusBlockedError`) | Existing sessions rejected/revoked permanently; identifiers remain reserved to prevent re-registration |

### Restricted Account Policy (Unambiguous Specification)
1. **Authentication Allowed:** Accounts in `restricted` status may authenticate (e.g. to sign in, view status, complete identity verification, or upload required compliance documents).
2. **Access Not Unrestricted:** Restricted accounts do **not** automatically receive unrestricted access. Downstream authorization (WP5-D) must enforce agreed read-only and self-service remediation constraints, preventing state-modifying actions on organizations, branches, or financial records.
3. **Blocked Statuses:** Accounts with status `suspended`, `deactivated`, or `banned` are blocked from authentication at login time (`ensure_account_can_authenticate(user)` raises `AccountStatusBlockedError`).
4. **Session Invalidation:** WP5-D session middleware must reject or revoke existing active sessions whenever an account transitions into `suspended`, `deactivated`, or `banned` status.
5. **Separation of Concerns:** WP5-A defines the canonical status vocabulary and signals restriction state via `principal.is_restricted`; WP5-D owns session storage, middleware, and request authorization enforcement. WP5-A does not implement middleware.

Status checks are centralized in `IdentityService.ensure_account_can_authenticate(user)` and `AccountStatus.allows_authentication`.

---

## 5. Role & Scope Vocabulary

Roles are **capabilities**, not mutually exclusive account types. One user can hold multiple roles across multiple scopes simultaneously.

### Approved Stable Role Codes (`RoleCode`)

| Role Code | Display Name | Allowed Scope Types |
| :--- | :--- | :--- |
| `platform_admin` | Platform Admin | `platform` |
| `ngo_owner` | NGO Owner | `organization` |
| `ngo_hq_admin` | NGO HQ Admin | `organization` |
| `branch_admin` | Branch Admin | `branch` |
| `department_operations_manager` | Department/Operations Manager | `organization`, `branch` |
| `finance_manager` | Finance Manager | `organization`, `branch` |
| `volunteer` | Volunteer | `organization`, `branch`, `platform` |
| `independent_social_worker` | Independent Social Worker | `platform` |
| `field_reporter` | Field Reporter | `platform` |
| `donor` | Donor | `platform` |
| `government_district` | Government District | `government_jurisdiction` |
| `government_state` | Government State | `government_jurisdiction` |
| `government_central` | Government Central | `government_jurisdiction` |

### Approved Scope Types (`ScopeType`)

| Scope Type | `scope_id` (UUID) | `jurisdiction_code` (str) | Canonical `scope_key` | Deferred Target Module |
| :--- | :--- | :--- | :--- | :--- |
| `platform` | `NULL` | `NULL` | `"platform"` | Platform-wide (WP5) |
| `organization` | Required (NGO UUID) | `NULL` | `"org:<uuid>"` | WP6 (`organizations`) |
| `branch` | Required (Branch UUID) | `NULL` | `"branch:<uuid>"` | WP6 (`organization_branches`) |
| `government_jurisdiction` | Optional (Jurisdiction UUID) | Optional/Recommended (e.g., `"IN"`, `"IN-WB"`, `"IN-WB-KOL"`) | `"gov:<jurisdiction_code>"` (or `"gov:id:<uuid>"` if code omitted) | WP12 (`government_jurisdictions`) |

### Government Scope Handling & Determinism
When granting or querying a `government_jurisdiction` scope:
- **Deterministic Scope Key:** When both `jurisdiction_code` and `scope_id` are supplied, the canonical `scope_key` is deterministically derived from the normalized `jurisdiction_code` (`gov:<normalized_code>`). This eliminates ambiguous or conflicting representations across active grants.
- **WP12 Entity Verification:** Downstream WP12 is responsible for verifying that the supplied `scope_id` UUID and `jurisdiction_code` refer to the same underlying government jurisdiction record before calling `IdentityService.grant_role()`.
- **Database Consistency:** Both service-level validation (`validate_role_scope()`) and database CHECK constraints (`ck_user_role_grants_role_scope_valid` and `ck_user_role_grants_gov_scope_shape`) strictly enforce allowed role-to-scope pairings.

### Distinction Between Identity, Roles, Memberships & Resource Authz
1. **Identity (`users`):** Who the human is (`user_id`).
2. **Role Grant (`user_role_grants`):** What capability (`role_code`) the user holds within a `ScopeType` boundary (`platform`, `organization`, `branch`, `government_jurisdiction`).
3. **Organization Membership / Branch Association (WP6/WP7):** Operational business records (onboarding status, volunteer shifts, branch assignment). WP6/WP7 must validate NGO/Branch existence before calling `IdentityService.grant_role()`.
4. **Government Jurisdiction (WP12):** Official administrative hierarchy records. WP12 validates jurisdiction codes/UUIDs before granting `government_*` roles.
5. **Resource-Specific Authorization (WP5-D + Domain WPs):** Evaluated at request time using `AuthenticatedPrincipal` + target resource ownership/scope.

### Cross-Module Reference Strategy (Deferred FKs)
Because WP6 (`organizations`, `branches`) and WP12 (`government_jurisdictions`) do not yet exist in the database, `user_role_grants.scope_id` intentionally **does not define a PostgreSQL foreign key constraint** in WP5-A. When WP6 and WP12 introduce those tables, those work packages may validate references at the domain boundary or add optional FK/trigger enforcement without altering WP5-A's core schema shape.

---

## 6. Authentication Principal Contract (`AuthenticatedPrincipal`)

Both WP5-B (password/MFA) and WP5-C (OTP) produce—and WP5-D consumes—the same immutable `AuthenticatedPrincipal` dataclass (`app.identity.contracts.AuthenticatedPrincipal`):

```python
@dataclass(frozen=True, slots=True)
class ScopeContext:
    scope_type: ScopeType
    scope_id: UUID | None = None
    jurisdiction_code: str | None = None

@dataclass(frozen=True, slots=True)
class RoleGrantDTO:
    grant_id: UUID
    role_code: RoleCode
    scope: ScopeContext
    granted_at: datetime

@dataclass(frozen=True, slots=True)
class AuthenticatedPrincipal:
    user_id: UUID
    status: AccountStatus
    auth_method: AuthMethod              # "password" | "otp" | "session"
    assurance_level: AuthAssuranceLevel  # "aal1" | "aal2"
    mfa_verified: bool
    verified_identifier_id: UUID | None
    verified_identifier_type: IdentifierType | None
    grants: tuple[RoleGrantDTO, ...]
    active_scope: ScopeContext | None
    authenticated_at: datetime
    original_auth_method: AuthMethod | None = None
```

### Preservation of Session Assurance Information (WP5-D Contract)
WP5-D owns session storage, cookie/token persistence, and request validation middleware. When issuing and validating sessions, WP5-D **must preserve all primary authentication assurance metadata**:
1. **Original authentication method (`original_auth_method`):** The primary mechanism used to authenticate (e.g., `PASSWORD` or `OTP`).
2. **Authentication assurance level (`assurance_level`):** The level achieved during initial factor verification (`AAL1` for single-factor password/OTP, `AAL2` for password + MFA).
3. **MFA verification state (`mfa_verified`):** `True` if multi-factor authentication was completed.
4. **Verified identifier reference (`verified_identifier_id`, `verified_identifier_type`):** The validated login identifier used during initial authentication.
5. **Original authentication timestamp (`authenticated_at`):** The timestamp when primary authentication occurred.

**Assurance Preservation Rule:** A session-backed principal must **not** lose its original authentication assurance merely because its current request authentication method is `SESSION`. When WP5-D reconstructs an `AuthenticatedPrincipal` on subsequent requests, it must supply the session's preserved `assurance_level`, `mfa_verified`, and `original_auth_method` (with `auth_method=AuthMethod.SESSION`). Session storage implementation remains strictly owned by WP5-D.

### Handoff Flow Across WP5
1. **WP5-B / WP5-C (Verify Identity):**
   - Look up user & verified identifier via `IdentityService.find_user_by_identifier(...)`.
   - Enforce account eligibility via `IdentityService.ensure_account_can_authenticate(user)`.
   - Verify password (+ mandatory MFA for `platform_admin` in WP5-B) or OTP (+ volunteer NGO eligibility in WP5-C).
   - Construct principal via `IdentityService.build_authenticated_principal(...)`.
2. **WP5-B / WP5-C → WP5-D (Issue Session):**
   - Hand `AuthenticatedPrincipal` to WP5-D's session service to create an authenticated session record tied to `principal.user_id`, `auth_method`, `assurance_level`, `mfa_verified`, and optional `active_scope`.
3. **WP5-D (Request Authorization):**
   - On each request, validate session, re-check `AccountStatus` and current `RoleGrantDTO`s via `IdentityService.build_authenticated_principal(user_id, auth_method=AuthMethod.SESSION, ...)`, and enforce RBAC/scope rules.

---

## 7. Cross-Developer Python Interfaces (`app.identity`)

### Public Imports for WP5-B, WP5-C, WP5-D
Import from `app.identity`:
- **Enums / Vocabularies:** `AccountStatus`, `IdentifierType`, `RoleCode`, `ScopeType`, `AuthMethod`, `AuthAssuranceLevel`
- **Contracts:** `ScopeContext`, `RoleGrantDTO`, `AuthenticatedPrincipal`
- **Normalizers:** `normalize_email`, `normalize_phone`, `normalize_identifier`, `normalize_jurisdiction_code`, `build_scope_key`
- **Exceptions:** `IdentityError`, `UserNotFoundError`, `IdentifierNotFoundError`, `DuplicateIdentifierError`, `InvalidIdentifierError`, `IdentifierNotVerifiedError`, `InvalidAccountStatusError`, `AccountStatusBlockedError`, `InvalidRoleGrantError`, `DuplicateRoleGrantError`, `InvalidAuthMethodError`
- **Service & Repository:** `IdentityService`, `IdentityRepository`
- **ORM Models (for FK definitions only):** `UserAccount`, `UserIdentifier`, `UserRoleGrant`

### Transaction Ownership Rule
`IdentityRepository` and `IdentityService` **never** call `session.commit()` or `session.rollback()`. Application/API/auth services calling them own transaction boundaries around `get_db()` sessions.

### Standard Error Semantics (Mapping Guide for API Layers)
| Domain Exception | Recommended HTTP Mapping | Notes |
| :--- | :--- | :--- |
| `InvalidIdentifierError`, `InvalidAccountStatusError`, `InvalidRoleGrantError`, `InvalidAuthMethodError` | `400 Bad Request` / `422` | Input/domain constraint violation |
| `UserNotFoundError`, `IdentifierNotFoundError` | `404 Not Found` (or generic `401` in login flows) | Never leak account existence on login/recovery endpoints |
| `IdentifierNotVerifiedError` | `403 Forbidden` (or generic `401` in login) | Identifier exists but ownership is unverified |
| `AccountStatusBlockedError` | `403 Forbidden` | Account is `suspended`, `deactivated`, or `banned` |
| `DuplicateIdentifierError`, `DuplicateRoleGrantError` | `409 Conflict` | Uniqueness constraint violation |

