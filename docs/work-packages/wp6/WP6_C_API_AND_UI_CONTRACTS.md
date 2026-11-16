# Work Package 6-C: API & UI Contracts

## NGO Governance, Ownership, Administrator Management & Secure Invitation Workflow

**Developer:** Akash Mondal  
**Module:** `backend/app/api/v1/governance.py`  
**Shared Client:** `packages/api-client`  
**Consumer Portals:** `apps/ngo-portal`, `apps/platform-admin`

---

## 1. REST API Specification

### 1.1 Organization Administrator Management

#### `GET /api/v1/organizations/{organization_id}/administrators`
Lists all active administrators for the specified organization.

- **Headers:** `Cookie: session_token=...` or `Authorization: Bearer ...`
- **Path Parameters:**
  - `organization_id` (UUID): Target organization ID.
- **Query Parameters:**
  - `status` (string, optional): Filter by status (default: `active`).
  - `scope_type` (string, optional): Filter by `organization` or `branch`.
- **Response (200 OK):**
```json
[
  {
    "grant_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "user_id": "4fa85f64-5717-4562-b3fc-2c963f66afa7",
    "role_code": "branch_admin",
    "scope_type": "branch",
    "scope_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
    "organization_id": "6fa85f64-5717-4562-b3fc-2c963f66afa9",
    "branch_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
    "granted_at": "2026-10-15T09:00:00Z",
    "granted_by_user_id": "7fa85f64-5717-4562-b3fc-2c963f66afb0",
    "is_owner": false,
    "email": "admin@ngo.org",
    "name": "Branch Admin Name"
  }
]
```

#### `POST /api/v1/organizations/{organization_id}/administrators/{user_id}/revoke`
Revokes an administrator's technical role grant.

- **Request Body:**
```json
{
  "role_code": "branch_admin",
  "scope_type": "branch",
  "scope_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8"
}
```
- **Response (200 OK):**
```json
{
  "success": true,
  "message": "Administrator role 'branch_admin' successfully revoked."
}
```

---

### 1.2 Secure Administrator Invitations

#### `POST /api/v1/organizations/{organization_id}/invitations`
Issues a new secure single-use invitation.

- **Request Body:**
```json
{
  "recipient_email": "new.admin@unitecare.org",
  "role_code": "branch_admin",
  "scope_type": "branch",
  "scope_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
  "branch_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
  "personal_message": "Welcome to the Kolkata branch team."
}
```
- **Response (201 Created):**
```json
{
  "invitation": {
    "id": "1fa85f64-5717-4562-b3fc-2c963f66afa1",
    "organization_id": "6fa85f64-5717-4562-b3fc-2c963f66afa9",
    "branch_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
    "recipient_email": "new.admin@unitecare.org",
    "intended_role": "branch_admin",
    "scope_type": "branch",
    "scope_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
    "status": "pending",
    "expires_at": "2026-10-22T09:00:00Z",
    "created_at": "2026-10-15T09:00:00Z",
    "invited_by_user_id": "7fa85f64-5717-4562-b3fc-2c963f66afb0",
    "personal_message": "Welcome to the Kolkata branch team."
  },
  "delivery_successful": true,
  "message": "Invitation issued and notification email transmitted."
}
```

#### `GET /api/v1/organizations/{organization_id}/invitations`
Lists invitations for the organization, with optional status filter.

- **Query Parameters:** `status` (`pending`, `accepted`, `expired`, `revoked`).

#### `POST /api/v1/organizations/{organization_id}/invitations/{invitation_id}/resend`
Rotates the cryptographic token, resets expiration, and re-dispatches notification.

- **Response (200 OK):**
```json
{
  "invitation": { ... },
  "delivery_successful": true,
  "message": "Invitation resent with newly rotated token."
}
```

#### `POST /api/v1/organizations/{organization_id}/invitations/{invitation_id}/revoke`
Revokes an outstanding invitation.

- **Request Body:** `{"reason": "Role requirements updated"}`

---

### 1.3 Organization Ownership Management

#### `GET /api/v1/organizations/{organization_id}/owners`
Lists all appointed owners and primary representatives.

#### `POST /api/v1/organizations/{organization_id}/owners`
Appoints an active co-owner.
- **Request Body:** `{"user_id": "UUID", "is_primary_representative": false}`

#### `POST /api/v1/organizations/{organization_id}/owners/remove`
Removes an owner. Enforces sole-owner protection.
- **Request Body:** `{"user_id": "UUID", "reason": "Retirement"}`

#### `POST /api/v1/organizations/{organization_id}/owners/primary`
Designates primary representative.
- **Request Body:** `{"user_id": "UUID"}`

---

### 1.4 Ownership Transfer Workflows

#### `POST /api/v1/organizations/{organization_id}/governance/transfers`
Initiates an ownership transfer.
- **Request Body:** `{"proposed_owner_user_id": "UUID", "reason": "Board succession"}`

#### `POST /api/v1/organizations/{organization_id}/governance/transfers/{transfer_id}/review`
Submits organization-level approval decision.
- **Request Body:** `{"decision": "approved", "decision_reason": "Approved by unanimous board"}`

#### `POST /api/v1/platform/governance/transfers/{transfer_id}/review`
Platform administrator review. Mandatory before ownership transfer completes.
- **Request Body:** `{"decision": "approved", "decision_reason": "Verified legal documentation"}`

---

### 1.5 Public Invitation Endpoints

#### `POST /api/v1/invitations/details`
Inspects public invitation details (organization name, role, scope, expiration, account existence) securely without leaking credentials into URLs, query parameters, web server access logs, or referer headers.

- **Request Body:**
```json
{
  "token": "raw-invitation-token-string"
}
```
- **Response (200 OK):**
```json
{
  "is_valid": true,
  "is_expired": false,
  "recipient_email": "invited.admin@unitecare.org",
  "intended_role": "branch_admin",
  "scope_type": "branch",
  "scope_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
  "organization_id": "6fa85f64-5717-4562-b3fc-2c963f66afa9",
  "branch_id": "5fa85f64-5717-4562-b3fc-2c963f66afa8",
  "expires_at": "2026-10-22T09:00:00Z",
  "has_existing_account": false,
  "requires_password_setup": true
}
```
- *Note:* A deprecated fallback `GET /api/v1/invitations/details?token=...` returns HTTP 400 Bad Request with a clear error payload informing callers that credential transport in query strings is prohibited.

#### `POST /api/v1/invitations/accept`
Accepts invitation for an authenticated existing account. Verifies recipient email ownership (must match authenticated account's verified email identifier).

- **Request Body:**
```json
{
  "token": "raw-invitation-token-string"
}
```

#### `POST /api/v1/auth/invitation/setup-password`
Redeems token for first-time recipient, validates password policy, initializes Argon2id credentials, verifies email, and activates role grant atomically.

- **Request Body:**
```json
{
  "token": "raw-invitation-token-string",
  "password": "SecurePassword123!"
}
```

---

## 2. UI Contracts & Component Mapping

| Screen / Feature | Route / Component | Primary Actions |
|---|---|---|
| **Overview** | `/` | Governance metrics, quick action triggers |
| **Administrators Directory** | `/administrators` | Scope filter (Org vs Branch), search, revoke administrator |
| **Invite Administrator Dialog** | `InviteAdministratorDialog.tsx` | Role picker, branch picker, message, confirmation step, delivery status |
| **Invitations Management** | `/invitations` | Tabs (`all`, `pending`, `accepted`, `expired`, `revoked`), resend (rotate), revoke, audit modal |
| **Ownership Workspace** | `/ownership` | Active owners, primary rep badge, appoint co-owner, remove owner, transfer tracker |
| **Governance Policy** | `/governance/policy` | Approval mode selector (single, parallel, quorum, sequential), quorum input |
| **Public Invitation Acceptance** | `/invitation/accept` | Password setup form or existing-account claim button |
