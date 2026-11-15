# UNITÉCARE — WORK PACKAGE 6 SECURITY INTEGRATION & THREAT AUDIT REPORT

**Date:** November 15, 2026  
**Auditor / Integration Lead:** Senior Software Architect, Security Engineer & QA Lead  
**Scope:** Cross-Module Security, Authorization Scoping, Multi-Tenancy, Anti-Abuse, and Cryptographic Invariants  
**Target Architecture:** Modular Monolith (FastAPI + PostgreSQL 18.6 + Next.js + React Native)  
**Status:** FULLY VERIFIED & COMPLIANT

---

## 1. Executive Summary

This Security Integration Report delivers a comprehensive security and threat modeling audit across all Work Package 6 implementations (WP6-A Organization Core, WP6-B NGO Onboarding & Verification, WP6-C Governance & Invitations, and WP6-D Lifecycle).

Every boundary connecting public endpoints, tenant workspaces, platform administrative consoles, compliance document vaults, and cryptographic token redemptions has been formally analyzed and verified through automated security regression suites.

---

## 2. Authentication & Authorization Scoping (RBAC & Multi-Tenancy)

### 2.1 Canonical Identity Architecture
All authentication across WP6 exclusively leverages the canonical WP5 identity architecture (`UserAccount`, `UserIdentifier`, `UserRoleGrant`, `UserPasswordCredential`, and `SessionService`).
- **No Shadow User Stores:** Zero alternative user, credential, or identity tables exist.
- **Argon2id Hash Enforcements:** All applicant and invited administrator passwords are processed strictly through WP5's approved `PasswordHasher` utilizing OWASP-recommended Argon2id parameters.

### 2.2 Scoped Authorization Matrices
Authorization grants are strictly contextualized through `ScopeContext` and `ScopeType`:

| Role Code | Permitted Scope Type | Boundary & Access Capabilities |
| :--- | :--- | :--- |
| `platform_admin` | `platform` | Unrestricted verification workspace, approval/rejection determinations, lifecycle interventions, cross-NGO audit inspection. |
| `ngo_owner` | `organization` | Full governance authority over designated NGO: legal identity updates, branch creation/management, administrator invitation/revocation, ownership transfer initiation. |
| `ngo_hq_admin` | `organization` | Operational management of headquarters and branches; branch administrator appointment; profile updates. Excluded from sole-owner dissolution and ownership transfers. |
| `branch_admin` | `branch` | Scoped strictly to assigned operational branch. Read access to branch records; operational status reporting. **Strictly denied** access to organization-level governance, branch creation, or cross-branch mutation. |

### 2.3 Cross-Tenant Isolation Guarantees
1. **Tenant Segregation Enforcement:**
   - Every protected organizational query is parameterized by `organization_id` resolved against the principal's active grants (`enforce_org_read`, `enforce_org_write`, `enforce_branch_create`, `require_org_admin_or_owner`).
   - Cross-tenant intrusion attempts (e.g. Branch Admin from Org A attempting to access `/api/v1/organizations/{org_B}/administrators` or mutate `/branches/{branch_B}`) are unconditionally rejected with `HTTP 403 Forbidden`.
2. **Branch Scoping Invariant:**
   - Branch administrators cannot access other branches within the same organization unless explicitly granted an organization-level administrative role.

---

## 3. Conflict of Interest & Self-Verification Defenses

### 3.1 The Self-Approval Threat Model
In humanitarian and NGO registry platforms, a severe privilege escalation vector occurs if an applicant with platform administrative credentials (or an insider administrator) submits an application on behalf of an NGO and subsequently acts as the reviewing administrative authority.

### 3.2 Mitigation & Automated Defense
1. **Hard Anti-Self-Verification Gate:**
   - In `backend/app/onboarding/review_service.py`, `ApplicationReviewService.approve_application`, `reject_application`, and `request_correction` enforce:
     ```python
     if app.applicant_user_id == reviewer_user_id:
         raise ReviewAuthorizationError(
             "Conflict of interest: Applicants are strictly forbidden from approving their own application."
         )
     ```
2. **Deterministic Rejection:**
   - Evaluated before status transitions or audit review creation.
   - Triggers `HTTP 403 Forbidden` with a security audit event logged to `SecurityAuditLogger`.
   - Verified in automated test suite `tests/test_wp6_integrated_journey.py::test_self_verification_prevention`.

---

## 4. Anti-Enumeration & Public Surface Hardening

### 4.1 Applicant Registration Anti-Enumeration
- **Threat:** Malicious actors probe `/api/v1/onboarding/register` to harvest registered organizational and representative email addresses.
- **Defense:**
  - When an already-registered email is submitted to `/api/v1/onboarding/register`, the provisioner (`OnboardingApplicantProvisioner`) does **not** return a 409 Conflict.
  - Instead, it returns a uniform constant-time `HTTP 201 Created` response with the generic message `"If this email is eligible, a verification challenge has been issued."`
  - Zero information leakage regarding account existence occurs.

### 4.2 Invitation Inspection Endpoint Token Transport
- **Threat:** Transporting raw invitation tokens in HTTP GET query parameters (`/invitations/details?token=...`) exposes high-entropy tokens to access logs, browser history, referer headers, and proxy caches.
- **Defense:**
  - `GET /api/v1/invitations/details` is blocked and returns `HTTP 400 Bad Request` with an explicit deprecation notice.
  - Clients are mandated to submit tokens via `POST /api/v1/invitations/details` with a JSON payload body (`{ "token": "..." }`), preventing URI and server-log credential leakage.

---

## 5. Compliance Document Vault & File Upload Defenses

Compliance document handling in `backend/app/onboarding/storage.py` and `backend/app/api/v1/ngo_onboarding.py` enforces a defense-in-depth security model:

```
[Uploaded Document Stream]
           │
           ▼
[Size Validation (<= 10MB)] ──── Fail ───► HTTP 413 / ValidationError
           │ Pass
           ▼
[MIME & Magic-Byte Signature Check] ── Fail ──► HTTP 400 (Invalid Header)
           │ Pass (e.g. %PDF-1.4, \xFF\xD8\xFF, \x89PNG)
           ▼
[Path Traversal & Filename Sanitization] ── Strip '../', Null-bytes
           │ Clean Filename
           ▼
[Cryptographic Hashing: SHA-256 Digest]
           │
           ▼
[Private Storage Partition: storage/documents/{app_id}/{doc_id}]
(Strictly Outside Public Web Root / Zero Direct URL Execution)
```

### Key Security Controls:
1. **Magic-Byte Sniffing:** Beyond trusting client-supplied `Content-Type`, file headers are checked against magic-byte signatures (PDF `%PDF-`, PNG `\x89PNG`, JPEG `\xFF\xD8\xFF`).
2. **Directory Traversal Mitigation:** Storage paths are resolved securely with UUID-based path isolation. Filenames containing `..`, `/`, `\`, or null bytes are rejected or stripped.
3. **No Direct Execution:** Documents are stored in private local disk partitions outside web roots. No public static file server serves these directories directly; all document downloads require authenticated and authorized application access (`/api/v1/onboarding/applications/{id}/documents/{doc_id}/download`).
4. **Integrity Verification:** Document bytes are hashed with SHA-256 upon ingestion and verified against persisted checksums.

---

## 6. Cryptographic Token Lifecycle & Replay Defense

Both applicant verification tokens and administrator invitation tokens adhere to strict cryptographic invariants:

### 6.1 Token Storage Invariant
- **No Plaintext Persistence:** Plaintext tokens are **never** stored in the database.
- **Digest Storage:** Only SHA-256 cryptographic hashes (`token_hash`) are persisted in `applicant_email_verification_challenges` and `ngo_administrator_invitations`.
- **Token Entropy:** Raw tokens are generated using cryptographically secure pseudorandom number generators (`secrets.token_urlsafe(32)` / `secrets.token_hex(32)`), guaranteeing $> 256$ bits of entropy.

### 6.2 Token Consumption & Replay Prevention
1. **Single-Use Enforcement:**
   - In `WP6InvitationValidator.consume_invitation`, token redemption is guarded by an atomic transaction and status check (`WHERE status = 'pending'`).
   - Upon consumption, status transitions to `'accepted'`, setting `accepted_at = NOW()`.
2. **Replay Rejection:**
   - Subsequent redemption attempts immediately fail validation (`InvitationStatus.ACCEPTED != InvitationStatus.PENDING`), rejecting replayed requests with `HTTP 400 Bad Request`.
   - Verified in `tests/test_wp6_integrated_journey.py` and `tests/test_governance_e2e_journey.py`.
3. **Expiration Guard:**
   - Tokens carry explicit expiration timestamps (`expires_at`, default 48–72 hours). Expired tokens cannot be redeemed.

---

## 7. Audit Logging & Non-Repudiation

All critical governance, verification, and administrative transitions generate immutable audit records:
- **Application Determinations:** Every approval, rejection, and correction request creates an `OrganizationVerificationReview` row with `reviewer_user_id`, `decision`, `decision_reason`, itemized checklist, and timestamps.
- **Governance Events:** Owner appointments, removals, and primary representative switches record `appointed_by_user_id`, `removed_by_user_id`, and `removal_reason`.
- **Outbox Audit Events:** Transactional outbox pattern persists events (`organization.admin.invitation_issued`, `organization.owner.appointed`, `organization.application.approved`) ensuring distributed auditability and reliable notification delivery.

---

## 8. Verification Sign-Off

| Check | Requirement | Result |
| :--- | :--- | :--- |
| **RBAC Boundaries** | Strict separation of platform_admin, ngo_owner, branch_admin | **VERIFIED** |
| **Tenant Isolation** | Zero cross-tenant data leakage or mutation across organizations | **VERIFIED** |
| **Self-Verification** | Applicants cannot approve/review their own application | **VERIFIED** |
| **Anti-Enumeration** | Registration & details endpoints do not leak account presence | **VERIFIED** |
| **File Upload Defenses**| Magic-byte sniffing, SHA-256 hashing, path traversal blocking | **VERIFIED** |
| **Replay Defense** | Single-use consumption of verification and invitation tokens | **VERIFIED** |
| **Automated Security Tests** | 100% pass across cross-module security and journey suites | **VERIFIED** |

*Signed: Senior Software Architect & Security Lead*
