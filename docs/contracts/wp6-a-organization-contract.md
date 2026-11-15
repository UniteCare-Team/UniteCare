# WP6-A Organization Core & Shared Web Foundation Contract

**Owner:** WP6-A (Krishnendu — Organization Core & Shared Web Foundation)
**Consumers:** WP6-B (Ownership & Governance), WP6-C (Verification & Documents), WP6-D (Lifecycle & Standby), WP7 (Volunteers & Social Workers), Platform Admin (`apps/platform-admin`), NGO Portal (`apps/ngo-portal`), API Client (`packages/api-client`)
**Backend Modules:** `backend/app/organizations/`, `backend/app/api/v1/organizations.py`, `backend/app/api/v1/branches.py`
**Frontend Modules:** `packages/api-client/`, `apps/ngo-portal/`
**Migration:** `0006_wp6_a_organization_core` (revises `0005_wp5_d_sessions`)

---

## 1. Domain Model & Hierarchy

UniteCare follows a strict organizational hierarchy:
- **One NGO = One Organization**: Central entity represented by a persistent row in `organizations`.
- **Zero or More Branches**: Operational offices represented by rows in `organization_branches`, each referencing exactly one parent organization via `organization_id` (`ON DELETE RESTRICT`).
- **Distinguishable Headquarters**: The organization headquarters can be represented by address details on `organizations` and/or a designated branch with `is_headquarters=True` (at most one HQ branch per organization).

---

## 2. Database Schema

### `organizations`
- `id` (`UUID`, PK)
- `name` (`VARCHAR(255)`, non-nullable): Legal or primary name.
- `display_name` (`VARCHAR(255)`, nullable): Common or trading name.
- `slug` (`VARCHAR(100)`, unique, indexed): URL-safe slug.
- `category` (`VARCHAR(64)`): Humanitarian domain category (`disaster_relief`, `healthcare`, `education`, `child_welfare`, `community_development`, `food_and_nutrition`, `housing_and_shelter`, `environment`, `other`).
- `description` (`TEXT`, nullable): Organization overview.
- `mission_statement` (`TEXT`, nullable): Mission statement.
- `registration_number` (`VARCHAR(100)`, nullable, indexed): Legal charity / registration ID.
- `tax_identifier` (`VARCHAR(100)`, nullable): Tax identification number.
- `registration_date` (`DATE`, nullable): Official registration date.
- `status` (`VARCHAR(32)`): `active`, `pending`, `suspended`, `inactive`.
- `verification_status` (`VARCHAR(32)`): `unverified`, `pending`, `verified`, `rejected`.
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
- `branch_code` (`VARCHAR(64)`): Unique identifier within parent organization (`uq_organization_branches_org_branch_code` on `organization_id, branch_code`).
- `is_headquarters` (`BOOLEAN`, default False): Designated HQ branch flag.
- `operational_status` (`VARCHAR(32)`): `active`, `standby`, `temporarily_closed`, `inactive`.
- Contact: `contact_email`, `contact_phone`.
- Address: `address_line1`, `address_line2`, `city`, `state_province`, `postal_code`, `country_code`.
- Coordinates: `latitude` (Float), `longitude` (Float), `coverage_area` (VARCHAR).
- Timestamps: `created_at`, `updated_at`.

---

## 3. Multi-Tenant Authorization & Boundaries

| Principal Role | Organization Scope | Branch Scope | Permitted Actions |
|---|---|---|---|
| `platform_admin` | Platform-wide | Platform-wide | Full read and write on all organizations and branches. |
| `ngo_owner` / `ngo_hq_admin` | Authorized `organization_id` | All branches of own organization | Read/update own organization permitted profile fields; create/update/status-change branches in own organization. |
| `branch_admin` | Parent `organization_id` (read-only) | Assigned `branch_id` | Read parent organization profile and summary; read and update assigned branch; change operational status of assigned branch. |
| `restricted` standing | Same as above | Same as above | **Read-only**: All state-modifying actions (`POST`, `PATCH`, `PUT`, `DELETE`) are strictly blocked (`RestrictedAccountMutationError` / HTTP 403). |
| Cross-tenant caller | Unauthorized | Unauthorized | **HTTP 403 Forbidden**: Cross-tenant data access is blocked. |

---

## 4. API Endpoints

### Organizations (`/api/v1/organizations`)
- `GET /me`: Retrieve authenticated administrator's organization profile.
- `GET /{organization_id}`: Retrieve organization profile (tenant-isolated).
- `PATCH /{organization_id}`: Update permitted profile fields (editable: name, display_name, category, description, mission, contact, address, operating areas; protected: status, verification_status, registration_number).
- `GET /{organization_id}/summary`: Retrieve operational summary (branch status counts, HQ status).
- `GET /{organization_id}/branches`: List branches for an organization.
- `POST /{organization_id}/branches`: Create a branch in an organization.
- `GET /`: List organizations (Platform Admins see all; NGO Admins see their assigned orgs).

### Branches (`/api/v1/branches`)
- `GET /`: List authorized branches for the caller.
- `GET /{branch_id}`: Retrieve detailed branch profile.
- `PATCH /{branch_id}`: Update permitted operational details.
- `PATCH /{branch_id}/status`: Change branch operational status (`active`, `standby`, `temporarily_closed`, `inactive`).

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
