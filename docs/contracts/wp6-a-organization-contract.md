# WP6-A Organization Core & Shared Web Foundation Contract

**Owner:** WP6-A (Krishnendu — Organization Core & Shared Web Foundation)
**Consumers:** WP6-B (Ownership & Governance), WP6-C (Verification & Documents), WP6-D (Lifecycle & Standby), WP7 (Volunteers & Social Workers), Platform Admin (`apps/platform-admin`), NGO Portal (`apps/ngo-portal`), API Client (`packages/api-client`)
**Backend Modules:** `backend/app/organizations/`, `backend/app/api/v1/organizations.py`, `backend/app/api/v1/branches.py`
**Frontend Modules:** `packages/api-client/`, `apps/ngo-portal/`
**Migration:** `0006_wp6_a_organization_core` -> `0007_wp6_a_hq_hardening` (revises `0005_wp5_d_sessions`)

---

## 1. Domain Model & Hierarchy

UniteCare follows a strict organizational hierarchy:
- **One NGO = One Organization**: Central entity represented by a persistent row in `organizations`.
- **Zero or More Branches**: Operational offices represented by rows in `organization_branches`, each referencing exactly one parent organization via `organization_id` (`ON DELETE RESTRICT`).
- **Distinguishable Headquarters**: The organization headquarters is represented by address details on `organizations` and/or a designated branch with `is_headquarters=True` (guaranteed at most one operational HQ branch per organization via database partial unique index `uq_org_branches_one_hq_per_org`).

---

## 2. Database Schema & Hardening

### `organizations`
- `id` (`UUID`, PK)
- `name` (`VARCHAR(255)`, non-nullable): Verified legal entity name (immutable through routine operational updates).
- `display_name` (`VARCHAR(255)`, nullable): Common or trading name (editable).
- `slug` (`VARCHAR(100)`, unique, indexed): URL-safe slug with deterministic suffix collision resolution.
- `category` (`VARCHAR(64)`): Humanitarian domain category.
- `description` (`TEXT`, nullable): Organization overview.
- `mission_statement` (`TEXT`, nullable): Mission statement.
- `registration_number` (`VARCHAR(100)`, nullable, indexed): Legal charity / registration ID (advisory duplicate detection on creation; legal verification governed by WP6-C).
- `tax_identifier` (`VARCHAR(100)`, nullable): Tax identification number (protected).
- `registration_date` (`DATE`, nullable): Official registration date.
- `status` (`VARCHAR(32)`): `active`, `pending`, `suspended`, `inactive` (validated by check constraint).
- `verification_status` (`VARCHAR(32)`): `unverified`, `pending`, `verified`, `rejected` (validated by check constraint).
- `verified_at` (`TIMESTAMPTZ`, nullable): Verification timestamp.
- `contact_email` (`VARCHAR(320)`, nullable): Official contact email.
- `contact_phone` (`VARCHAR(32)`, nullable): Official contact phone.
- `website_url` (`VARCHAR(512)`, nullable): Website link.
- Headquarters address: `address_line1`, `address_line2`, `city`, `state_province`, `postal_code`, `country_code` (ISO 2-letter).
- Operational scope: `operating_areas`, `jurisdiction`.
- Timestamps: `created_at`, `updated_at`.

### `organization_branches`
- `id` (`UUID`, PK)
- `organization_id` (`UUID`, FK → `organizations.id` `ON DELETE RESTRICT`)
- `name` (`VARCHAR(255)`): Branch office name.
- `branch_code` (`VARCHAR(64)`): Unique identifier within parent organization (`uq_organization_branches_org_branch_code` on `organization_id, branch_code`). Immutable for branch administrators.
- `is_headquarters` (`BOOLEAN`, default False): Designated HQ branch flag. Enforced at the database level by partial unique index `uq_org_branches_one_hq_per_org` on `(organization_id) WHERE is_headquarters = TRUE`.
- `operational_status` (`VARCHAR(32)`): `active`, `standby`, `temporarily_closed`, `inactive`.
- Contact: `contact_email`, `contact_phone`.
- Address: `address_line1`, `address_line2`, `city`, `state_province`, `postal_code`, `country_code`.
- Coordinates: `latitude` (Float, checked in `[-90, 90]`), `longitude` (Float, checked in `[-180, 180]`), `coverage_area` (VARCHAR).
- Timestamps: `created_at`, `updated_at`.

---

## 3. Multi-Tenant Authorization, Role Boundaries & Data Exposure

| Principal Role | Organization Scope | Branch Scope | Permitted Actions & Data Visibility |
|---|---|---|---|
| `platform_admin` | Platform-wide | Platform-wide | Full read and write on all organizations and branches; full visibility of sensitive legal/tax identifiers; full organizational summary aggregates. |
| `ngo_owner` / `ngo_hq_admin` | Authorized `organization_id` | All branches of own organization | Read/update own organization permitted profile fields; access sensitive legal/tax profile; full organizational summary aggregates; create branches; change branch codes and HQ status; manage branch operational transitions (`active`, `standby`, `temporarily_closed`). |
| `branch_admin` | Parent `organization_id` (read-only) | Assigned `branch_id`(s) | Read sanitized parent organization profile (sensitive fields `registration_number`, `tax_identifier`, etc. are stripped); branch directory listing strictly scoped at database level to assigned branches only (`total` reflects assigned count only; sibling branches never returned); branch-scoped operational summary (sibling branches excluded from counts); read and update operational details of assigned branch. **Status Transitions:** Only self-service `active -> standby` on assigned branch; reactivation (`standby -> active`) or closure requires HQ authorization. **Prohibited** from altering `branch_code`, `is_headquarters`, or parent organization profile. |
| `volunteer` / other non-admin | Assigned scope | Assigned scope | **No administrative privileges**: Blocked from accessing `/api/v1/organizations/me`, `/api/v1/organizations/{id}/summary`, or organizational branch directories (HTTP 403 Forbidden). |
| `restricted` standing | Same as above | Same as above | **Read-only**: All state-modifying actions (`POST`, `PATCH`, `PUT`, `DELETE`) are strictly blocked (`RestrictedAccountMutationError` / HTTP 403). |
| Cross-tenant caller | Unauthorized | Unauthorized | **HTTP 403 Forbidden**: Cross-tenant data access is blocked. |

### Registration Number Duplicate Policy
- Organization legal registration numbers are subject to an **advisory duplicate check** at repository creation.
- Formats and namespaces vary across jurisdictions; therefore, no hard database-level global unique constraint is imposed on `registration_number`.
- When an existing organization with the same registration number is identified, an advisory compliance warning is recorded in the audit log (referencing entity IDs only, without exposing raw registration numbers or tax identifiers) while permitting organization creation to proceed.

---

## 4. API Endpoints

### Organizations (`/api/v1/organizations`)
- `GET /me`: Retrieve authenticated administrator's primary organization profile (role-aware sanitization). Requires administrative role.
- `GET /{organization_id}`: Retrieve organization profile (role-aware sanitization; sensitive fields visible only to Platform Admin and own NGO HQ Admin / Owner).
- `PATCH /{organization_id}`: Update permitted operational profile fields (`extra="forbid"`, legal name `name` is immutable; editable: display_name, category, description, mission, contact, address, operating areas; protected: status, verification_status, registration_number, tax_identifier).
- `GET /{organization_id}/summary`: Retrieve operational summary. Platform Admin and HQ Admin receive full organizational metrics. Branch Admin receives a branch-limited summary scoped strictly to their assigned branch(es), ensuring sibling operational numbers are not leaked. Non-administrative roles receive 403 Forbidden.
- `GET /{organization_id}/branches`: List branches for an organization. Platform Admin and HQ Admin view all organization branches. Branch Admin views only their explicitly assigned branch(es) via database-level filtering (`total` reflects assigned branches only; sibling branches are not returned). Non-administrative roles receive 403 Forbidden.
- `POST /{organization_id}/branches`: Create a branch in an organization (HQ Admin / Platform Admin only).
- `GET /`: List organizations (Platform Admins see all; NGO Admins see their assigned orgs with role-aware sanitization).

### Branches (`/api/v1/branches`)
- `GET /`: List authorized branches for the caller.
- `GET /{branch_id}`: Retrieve detailed branch profile.
- `PATCH /{branch_id}`: Update permitted operational details (`extra="forbid"`). Modifying `branch_code` or `is_headquarters` requires elevated privileges (NGO Owner / HQ Admin / Platform Admin; forbidden for Branch Admin).
- `PATCH /{branch_id}/status`: Change branch operational status governed by role transition matrix:
  - **Branch Admin**: Self-service `active -> standby` only on assigned branch. Reactivation or closure returns 403 Forbidden.
  - **NGO HQ Admin / Owner**: Transitions between `active`, `standby`, and `temporarily_closed`. Transition to `inactive` (permanent deactivation) is reserved for WP6-D lifecycle governance.
  - **Platform Admin**: Full status transition authority.

---

## 5. Shared Web Foundation & NGO Portal

### Package `@unitecare/api-client` (`packages/api-client/`)
- Strongly typed TypeScript client wrapping all backend endpoints.
- Error mapping: `UnauthorizedError` (401), `ForbiddenError` (403), `NotFoundError` (404), `ConflictError` (409), `ValidationError` (422).
- Automatic cookie and CSRF token propagation (`X-CSRF-Token`).

### App `@unitecare/ngo-portal` (`apps/ngo-portal/`)
- Next.js App Router application with React 19, TypeScript, and Tailwind CSS.
- **Visual Design**: Professional humanitarian coordination palette (navy sidebar `#0f172a`, teal primary action `#0d9488`, amber accents `#d97706`, slate-50 workspace).
- **Responsive AppShell**: Collapsible/mobile drawer sidebar, top header with live organization context pill, user account info, breadcrumbs, and logout action.
- **HQ Dashboard (`/`)**: Real backend data summary cards, branch capacity breakdown, quick actions, and audit telemetry placeholder.
- **Branch Directory (`/branches`)**: Search, operational status filter, branch cards, "Add Branch" modal dialog with validation.
- **Branch Details (`/branches/[id]`)**: Full branch operational view, instant status switcher, and "Edit Branch" dialog.
- **Organization Profile (`/profile`)**: Clear separation of read-only protected legal records and editable operational information with live update form.
