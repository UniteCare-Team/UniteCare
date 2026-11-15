# UNITÉCARE — WORK PACKAGE 6 RECONCILED SHARED CONTRACTS
## Canonical Domain Models, Enumerations, Interfaces & Cross-Module Protocols

- **Integration Architect / QA Lead:** Senior Integration & Quality Assurance Lead
- **Target Branch:** `integration/wp6-foundation`
- **Worktree Directory:** `/home/dev2/.gemini/antigravity/worktrees/UniteCare/wp6_integration`
- **Baseline Git SHA:** `0ef589a63c799f0e82cf0749422fba2b1872ba34`
- **Date:** November 15, 2026

---

## 1. Organization & Headquarters Canonical Contract

### Architectural Axiom:
$$\text{ONE NGO} \equiv \text{ONE ORGANIZATION} \equiv \text{ONE HEADQUARTERS, WITH } \ge 0 \text{ BRANCHES}$$

The canonical `Organization` entity represents both the legal NGO entity and its authoritative headquarters identity.

### Structural Responsibilities:
1. **`Organization`**:
   - Owns the legal name, display name, category, legal registration number, tax identifier, and official contact credentials (official email, phone, website).
   - Owns the physical registered headquarters address directly (`address_line1`, `address_line2`, `city`, `state_province`, `postal_code`, `country_code`).
   - Owns the organization verification status reference and lifecycle status reference.
   - **No separate `OrganizationBranch` record is required for the headquarters.**
2. **`OrganizationBranch`**:
   - Represents subordinate operational offices and field distribution centers.
   - Every branch belongs to exactly one parent `organization_id` (foreign key constraint with `RESTRICT` on delete).
   - Owns local branch name, unique `branch_code` per organization, local operating location, coordinates (`latitude`, `longitude`), and branch contacts.
   - `is_headquarters`: An operational routing boolean indicating that this subordinate branch is physically co-located at or designated as the operational HQ service desk. It does **not** create a second authoritative organization identity.

---

## 2. Reconciled Domain Status Enumerations

The target contracts reconcile all differences between WP6-A, WP6-B, WP6-C, and WP6-D into clear, independent state spaces:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        INDEPENDENT STATE SPACES                        │
├──────────────────────────┬─────────────────────────────────────────────┤
│ State Space              │ Canonical Enumeration Values                │
├──────────────────────────┼─────────────────────────────────────────────┤
│ 1. ApplicationStatus     │ draft, submitted, under_review,             │
│                          │ correction_requested, approved, rejected,   │
│                          │ withdrawn                                   │
├──────────────────────────┼─────────────────────────────────────────────┤
│ 2. VerificationStatus    │ not_submitted, pending, verified,           │
│                          │ reverification_required, revoked            │
├──────────────────────────┼─────────────────────────────────────────────┤
│ 3. OrganizationLifecycle │ pending_activation, active, standby,        │
│                          │ inactive, suspended, closed                 │
├──────────────────────────┼─────────────────────────────────────────────┤
│ 4. BranchLifecycle       │ active, standby, inactive, suspended,       │
│                          │ closure_pending, closed                     │
└──────────────────────────┴─────────────────────────────────────────────┘
```

### Transition Integrity Rules:
1. **Application Independence**: An application rejection transitions `ApplicationStatus` to `rejected`, but does **not** suspend or alter the applicant's canonical `UserAccount`. A reapplication creates a linked `OrganizationApplication` record pointing to `previous_application_id`.
2. **Verification Independence**: An application rejection is an application determination, not an organization verification status. `VerificationStatus` remains `not_submitted` until an application is formally submitted (`pending`), and becomes `verified` upon administrative approval.
3. **Standby Semantics**: The legacy `temporarily_closed` status from WP6-A is mapped cleanly to `standby` to align with WP6-D's activity and standby requirements.

---

## 3. Trusted Organization Creation & Application Port

### Problem Reconciled:
WP6-A restricted `POST /api/v1/organizations` to Platform Admins, whereas WP6-B requires self-service applicants to initiate NGO registration.

### Reconciled Contract:
Instead of granting applicants unrestricted public access to `/organizations`, a trusted internal application service port (`OrganizationApplicationPort`) bridges the onboarding workflow to the organization core:

```python
from typing import Protocol, runtime_checkable
from uuid import UUID
from pydantic import BaseModel


class DraftOrganizationDTO(BaseModel):
    name: str
    display_name: str
    category: str
    registration_number: str
    official_email: str
    official_phone: str
    website_url: str | None = None
    address_line1: str
    address_line2: str | None = None
    city: str
    state_province: str
    postal_code: str
    country_code: str = "IN"
    mission_statement: str | None = None


@runtime_checkable
class OrganizationApplicationPort(Protocol):
    """Trusted internal port connecting NGO onboarding to Organization Core."""

    def create_draft_organization(
        self,
        draft_data: DraftOrganizationDTO,
        applicant_user_id: UUID,
    ) -> UUID:
        """Create a pending_activation organization record referenced by an application."""
        ...

    def activate_organization(
        self,
        organization_id: UUID,
        reviewer_user_id: UUID,
        decision_reason: str,
    ) -> None:
        """Activate organization upon administrative application approval.
        
        Transitions status to 'active', verification to 'verified', and activates
        applicant's provisional 'ngo_owner' technical role grant.
        """
        ...

    def get_organization(self, organization_id: UUID) -> object | None:
        """Retrieve organization core entity."""
        ...

    def get_verification_status(self, organization_id: UUID) -> str:
        """Retrieve authoritative verification status."""
        ...

    def update_verification_state(
        self,
        organization_id: UUID,
        new_status: str,
        reason: str,
    ) -> None:
        """Update verification status with audit history."""
        ...
```

---

## 4. Canonical Applicant Account Provisioning

### Security Guarantees:
1. **WP5 Canonical Reuse**: Reuses `UserAccount`, `UserIdentifier`, `UserPasswordCredential`, `IdentityService`, `PasswordHasher`, and `SessionService`. Zero duplicate user tables.
2. **Argon2id Passwords**: Passwords hashed exclusively through WP5's approved `PasswordHasher`.
3. **Digest-Only Token Storage**: Plaintext verification tokens are never stored; only SHA-256 token digests are persisted in `applicant_email_verification_challenges`.
4. **Anti-Enumeration**: If an existing email is submitted for registration, a constant-time generic success response is returned.
5. **Atomic Provisioning**: Account creation, verified email identifier attachment, and password credential initialization execute inside a single database transaction.

---

## 5. Authoritative Governance & Invitations Contract

### Key Principles:
1. **Ownership Separation**:
   - `OrganizationOwner`: Business-domain record of organizational ownership, legal stewardship, and representation.
   - `UserRoleGrant`: Technical authorization grant providing scoped access permissions (`ngo_owner`, `ngo_admin`, `branch_admin`).
2. **Multiple Concurrent Owners**: An NGO may have multiple concurrent owners with designated primary representation.
3. **Authoritative Validator**: WP6-C's `WP6InvitationValidator` serves as the authoritative implementation of WP5's `InvitationValidator` dependency in `backend/app/auth/dependencies.py`:
   - Validates invitation existence, single-use status, expiration, and organization standing.
   - Atomically consumes the invitation, creates password credentials (for new users), activates role grants, and logs audit events.
4. **Zero Replay**: Invitations are marked consumed and timestamped upon first acceptance.

---

## 6. Shared Storage & Document Management Contract

### Separation of Concerns:
- **Onboarding Module (`backend/app/onboarding`)**:
  - Owns document metadata, classification (`registration_certificate`, `pan_card`, `trust_deed`, `tax_exemption_12a_80g`, `fcra_certificate`), application linkage, checksum, scan status, and reviewer notes.
- **Shared Storage Layer (`LocalDiskFileStorage`)**:
  - Owns physical disk storage, directory sandboxing, and safe unique file paths.
  - Enforces 10 MB file size limit.
  - Verifies magic-byte signatures (PDF, PNG, JPEG).
  - Streamingly validates SHA-256 checksums.
  - Prevents path-traversal attacks via resolved path verification.

---

## 7. Multi-Signal Duplicate Detection Contract

### Architecture:
- Evaluates submitted applications against existing applications and organizations using multi-signal heuristic weighting:
  - Exact Registration Number: Weight 0.90
  - Normalized Legal Name: Weight 0.70
  - Official Email: Weight 0.60
  - Official Phone: Weight 0.50
- **Non-Destructive**: Heuristic match signals alert Platform Admins during verification review. The system **never** automatically merges or rejects applications. Reviewers retain complete determination authority.
