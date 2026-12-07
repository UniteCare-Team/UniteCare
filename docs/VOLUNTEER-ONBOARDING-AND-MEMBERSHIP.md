# UniteCare — Volunteer Onboarding, NGO Membership & OTP Integration Guide

## 1. Overview & Three Volunteer Entry Routes

UniteCare enforces **one canonical person identity (`users` + `user_identifiers`)** across all roles and entry paths. A volunteer never gets duplicate accounts across Volunteer, Independent Social Worker, or Field Reporter roles, and NGO administrators never create or see a volunteer's password.

| Route | Entry Point | Description |
| :--- | :--- | :--- |
| **Route A — Public Volunteer Application** | NGO Portal `/volunteer/apply` → `/volunteer/status` | Unauthenticated volunteer selects a verified active NGO, completes the 13-section multi-step application (personal info, contact + WhatsApp, West Bengal / global address, emergency contact, structured availability, interests, skills/qualifications, occupation, experience, encrypted Gov ID, safeguarding/minor guardian consent, versioned declarations), and tracks/resubmits status without requiring email+password signup. |
| **Route B — Direct NGO Registration** | NGO Portal `/members` → **Add Volunteer** | Authorized HQ or Branch admin registers a volunteer directly. Validates E.164 phone, reuses any existing canonical account without duplicating, creates/updates `WorkerProfile` and `OrganizationMembership` with backend-generated Member ID (`UC-MEM-...`), and notifies the volunteer. If the phone is not yet OTP-verified, membership remains `registration_pending` until first verified OTP login on Android. |
| **Route C — Volunteer Invitation** | NGO Portal `/members` → **Invite Volunteer** & `/volunteer/invite` | Authorized HQ or Branch admin invites a volunteer by mobile number (plus optional email & name) with expiry, resend rate limiting (60s cooldown, max 5 resends), and revocation. Volunteer inspects the code, verifies their mobile number via OTP, and accepts into pending NGO approval (never bypassing approval). |

---

## 2. Single Active Primary NGO Membership Policy

- **Rule:** A volunteer may hold **only one active primary NGO membership** at a time (`is_primary_ngo = true`, `role_code = 'volunteer'`, `status = 'active'`).
- **Enforcement:** Enforced transactionally in the backend (`SELECT ... FOR UPDATE` on PostgreSQL + partial unique index `uq_org_memberships_one_active_primary_volunteer` on `organization_memberships(user_id)`).
- **Leaving / Transferring:** Volunteers may formally resign via `POST /api/v1/me/memberships/{membership_id}/resign` (available in Android `ProfileScreen`), or NGO admins may deactivate/remove a membership with reason & audit trail. Historical membership records are **never deleted** (`status = 'deactivated'`).
- **Independent Roles Preserved:** Revoking or ending an NGO/branch-scoped `volunteer` role grant never revokes platform-scoped independent roles (`independent_social_worker`, `field_reporter`).

---

## 3. Safeguarding, Minor Policy & Document Security

- **Age Calculation:** Age is always calculated server-side from `date_of_birth`; client-supplied age values are never trusted.
- **Under-18 Safeguarding:** Minimum age is 14 (configurable). Applicants aged 14–17 (`is_minor = true`) require parent/guardian contact details and explicit `guardian_consent`, and are flagged for NGO safeguarding restrictions from hazardous field deployments. Formal regional legal policy decisions remain configurable via `/api/v1/volunteers/config`.
- **Medical Safety Information:** Optional, restricted, and requires explicit consent (`medical_info_consent_given = true`).
- **Background Checks:** Controlled statuses (`not_required`, `not_started`, `pending`, `submitted`, `under_review`, `verified`, `rejected`, `expired`) may only be updated by authorized NGO/branch admins via `PATCH /api/v1/organizations/{org_id}/volunteers/applications/{app_id}/background-check`. Volunteers can never self-verify.
- **Private Encrypted Documents:** Government IDs (`government_id_documents`) and supporting qualification/guardian documents (`volunteer_application_documents`) are encrypted at rest via `PrivateGovernmentIDStore` (AES-256-GCM) and streamed only through authorized endpoints with `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Public tracking endpoints never expose Gov IDs, emergency contacts, or medical notes.

---

## 4. API Endpoints Summary

| Method & Path | Access | Purpose |
| :--- | :--- | :--- |
| `GET /api/v1/volunteers/config` | Public | Configurable WB districts, skills, interests, consent versions, safeguarding policy |
| `GET /api/v1/volunteers/eligible-ngos` | Public | Verified, active NGOs and operational branches eligible for volunteer applications |
| `POST /api/v1/volunteers/applications` | Public / Auth | Submit or save draft of 13-section volunteer application |
| `POST /api/v1/volunteers/applications/track` | Public | Sanitized status tracking by `application_code` + `primary_phone` |
| `GET /api/v1/volunteers/applications/mine` | Auth | Authenticated user's volunteer applications |
| `GET / PATCH /api/v1/volunteers/applications/{id}` | Owner / Token | View detail, edit permitted fields, and resubmit when `additional_info_requested` |
| `POST /api/v1/volunteers/applications/{id}/withdraw` | Owner / Token | Withdraw open volunteer application |
| `POST /api/v1/volunteers/applications/{id}/documents` | Owner / Token | Upload encrypted supporting document |
| `GET /api/v1/volunteers/applications/{id}/documents/{doc_id}/file` | Owner / NGO Admin | Authorized decrypted document preview/download stream |
| `GET /api/v1/volunteers/invitations/lookup` | Public | Safe invitation inspection (masked phone, NGO/branch, expiry) |
| `POST /api/v1/volunteers/invitations/accept` | Public + OTP | Verify OTP and accept volunteer invitation |
| `POST /api/v1/me/memberships/{id}/resign` | Auth Volunteer | Formally leave active primary NGO membership |
| `GET /api/v1/organizations/{org_id}/volunteers/dashboard` | HQ / Branch Admin | Real backend volunteer metrics scoped to NGO/branch |
| `GET /api/v1/organizations/{org_id}/volunteers/applications` | HQ / Branch Admin | Search, filter, sort, paginate volunteer applications |
| `GET /api/v1/organizations/{org_id}/volunteers/applications/{id}` | HQ / Branch Admin | Full application review dossier |
| `POST /api/v1/organizations/{org_id}/volunteers/applications/{id}/review` | HQ / Branch Admin | Transition to `under_review`, `additional_info_requested`, `approved`, or `rejected` |
| `PATCH /api/v1/organizations/{org_id}/volunteers/applications/{id}/background-check` | HQ / Branch Admin | Update background/safeguarding check status |
| `POST /api/v1/organizations/{org_id}/volunteers/direct-register` | HQ / Branch Admin | Route B direct volunteer registration (no password) |

---

## 5. Database Migrations & Verification Commands

- **Migration:** `0014_volunteer_onboarding_applications` (revises `0013_mobile_otp_members_kyc_and_idempotency`, single head).
- **SMS / OTP Environment Variables (unchanged, reuse existing TextBee setup):** `OTP_DELIVERY_PROVIDER`, `TEXTBEE_API_KEY`, optional `TEXTBEE_DEVICE_ID`.

### Running Tests & Checks
```bash
# Backend
cd backend
uv run alembic heads
uv run ruff check app/ tests/
uv run pytest tests/test_volunteer_onboarding_e2e.py -v

# NGO Portal, API Client & Android
pnpm --filter @unitecare/api-client typecheck && pnpm --filter @unitecare/api-client test
pnpm --filter @unitecare/ngo-portal typecheck && pnpm --filter @unitecare/ngo-portal test && pnpm --filter @unitecare/ngo-portal build
pnpm --filter @unitecare/android typecheck && pnpm --filter @unitecare/android test
```
