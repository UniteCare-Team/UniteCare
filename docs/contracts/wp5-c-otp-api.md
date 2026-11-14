# WP5-C Mobile OTP Authentication API & Integration Contract

**Owner:** WP5-C (Akash — Mobile OTP Authentication)  
**Consumers:** Android Mobile App (`apps/android`), API Client (`packages/api-client`), WP5-D (Central Sessions & Authz), WP7 (Volunteers & Social Workers), WP6 (NGOs)  
**Module Path:** `backend/app/auth/otp/`  
**API Router Prefix:** `/api/v1/auth/otp`  

---

## 1. Overview & Ownership Boundaries

WP5-C manages the mobile OTP authentication lifecycle, SMS delivery provider abstraction, volunteer NGO membership validation boundaries, independent worker self-registration, phone re-verification, and secure account recovery integration.

### Strict WP5 Boundary Compliance
- **Identity Foundation (WP5-A):** WP5-C utilizes canonical tables (`users`, `user_identifiers`, `user_role_grants`) and services (`IdentityService`, `IdentityRepository`). It **never** creates duplicate user models or alternate phone identifier tables.
- **Password & Admin Auth (WP5-B):** Owned by Subhrangsu. WP5-C does not manage passwords or Platform Admin mandatory MFA.
- **Sessions & Authorization (WP5-D):** Owned by Sougata. WP5-C produces `AuthenticatedPrincipal` and delegates session issuance to WP5-D via the `SessionIssuer` interface. It **never** creates session tables, bearer tokens, or JWT issuance.
- **Volunteer Domain (WP7):** Volunteer role grants are validated for active NGO/branch membership via the `VolunteerEligibilityProvider` interface. Missing WP7 integration fails closed.

---

## 2. Cryptographic Security & Threat Model

1. **HMAC-SHA256 Challenge Binding:**
   - OTP codes are never stored in plaintext or reversible encryption.
   - Every OTP is hashed with a per-challenge cryptographic salt and HMAC-SHA256 secret key.
   - The digest calculation **binds the challenge ID**:
     $$\text{Digest} = \text{HMAC-SHA256}_{K}(\text{challenge\_id} \mathbin{\Vert} \text{salt} \mathbin{\Vert} \text{otp})$$
   - This cryptographic binding prevents cross-challenge replay attacks where a valid digest or salt is transplanted to another challenge record.
2. **Constant-Time Verification:** Verification uses `hmac.compare_digest` to prevent timing side-channel attacks.
3. **Attempt Limiting & Lockout:** Maximum 5 attempts per challenge. The 5th incorrect attempt transitions the challenge status to `locked` and sets `locked_at`.
4. **Expiration:** 300 seconds (5 minutes) default. Expired challenges cannot be verified.
5. **Replay & Consumption Protection:** Successfully verified challenges are marked `verified` with `consumed_at` recorded. Re-submitting a consumed challenge is rejected.
6. **Supersession:** Requesting a new OTP for the same phone and purpose supersedes prior pending challenges (`superseded_at` recorded).
7. **Anti-Enumeration:** Requesting a login OTP for an unverified or nonexistent phone returns a generic HTTP 200 response matching the success response structure while silently suppressing SMS transmission.
8. **PII Redaction in Logging:** OTP codes, HMAC digests, and complete phone numbers are never logged. ORM `__repr__` automatically masks phone numbers (e.g. `+91***3210`).

---

## 3. Configuration & Rate Limits

Configured via environment variables in `app.core.config.Settings`:

| Environment Variable | Default | Constraints | Description |
|---|---|---|---|
| `UNITECARE_OTP_LENGTH` | `6` | 4–10 digits | Length of numeric OTP |
| `UNITECARE_OTP_EXPIRY_SECONDS` | `300` | 60–3600 sec | Challenge validity window (5 min) |
| `UNITECARE_OTP_MAX_ATTEMPTS` | `5` | 1–10 | Lockout attempt threshold |
| `UNITECARE_OTP_RESEND_COOLDOWN_SECONDS`| `30` | 10–600 sec | Minimum interval between resends |
| `UNITECARE_OTP_RATE_LIMIT_PER_PHONE_WINDOW` | `5` | 1–100 | Max requests per phone window |
| `UNITECARE_OTP_RATE_LIMIT_WINDOW_MINUTES` | `15` | 1–1440 min | Rolling window duration |
| `UNITECARE_OTP_RATE_LIMIT_DAILY` | `10` | 1–200 | Max daily requests per phone |
| `UNITECARE_OTP_RATE_LIMIT_SOURCE_DAILY`| `30` | 1–500 | Max daily requests per client source |
| `UNITECARE_OTP_DELIVERY_PROVIDER` | `unavailable` | string | Active SMS provider adapter |
| `UNITECARE_OTP_DELIVERY_TIMEOUT_SECONDS` | `5.0` | 0.5–30.0 sec | SMS provider timeout |
| `UNITECARE_OTP_HMAC_SECRET` | *(required in prod)* | min 32 chars | Secret key for HMAC digest generation |

> [!IMPORTANT]
> In production environments (`ENVIRONMENT=production`), the backend validator rejects default or weak secrets shorter than 32 characters, preventing startup with insecure credentials.

---

## 4. API Endpoints

Base path: `/api/v1/auth/otp`

### 4.1. Request OTP Code
`POST /api/v1/auth/otp/request`

Generates an OTP challenge, computes the HMAC digest, and transmits the code via the configured SMS delivery provider.

**Request Body:**
```json
{
  "phone": "+919876543210",
  "purpose": "login",
  "request_source_fingerprint": "optional-device-fingerprint"
}
```

**Response (HTTP 200 OK):**
```json
{
  "status": "ok",
  "message": "If the phone number is eligible, an OTP has been sent.",
  "challenge_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "resend_cooldown_seconds": 30,
  "expires_in_seconds": 300
}
```

**Errors:**
- `400 Bad Request`: Invalid international phone format (missing `+` or invalid numbering plan).
- `403 Forbidden`: Account status blocked (`suspended`, `deactivated`, `banned`).
- `409 Conflict`: Phone already registered (when purpose is `registration`).
- `429 Too Many Requests`: Resend cooldown active or hourly/daily rate limit exceeded (`Retry-After` header included).
- `502 Bad Gateway`: SMS delivery provider failure or timeout.

---

### 4.2. Login with OTP
`POST /api/v1/auth/otp/login`

Verifies the challenge OTP, validates account status and volunteer eligibility, constructs the canonical `AuthenticatedPrincipal`, and delegates session creation to WP5-D.

**Request Body:**
```json
{
  "challenge_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "otp_code": "481920",
  "active_scope_type": "organization",
  "active_scope_id": "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
}
```

**Response (HTTP 200 OK):**
```json
{
  "status": "ok",
  "user_id": "d3b07384-d113-4001-9a70-8b1732e796e6",
  "auth_method": "otp",
  "assurance_level": "aal1",
  "mfa_verified": false,
  "is_restricted": false,
  "roles": ["volunteer"],
  "session": {
    "session_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "auth_method": "otp",
    "original_auth_method": "otp",
    "assurance_level": "aal1",
    "mfa_verified": false
  }
}
```

**Errors:**
- `400 Bad Request`: Incorrect OTP code (returns remaining attempts) or expired challenge.
- `403 Forbidden`: Blocked account or volunteer lacking active NGO membership (`InactiveNGOMembershipError`).
- `404 Not Found`: Challenge UUID not found.
- `409 Conflict`: Challenge already verified, consumed, or superseded.
- `423 Locked`: Challenge locked after 5 failed attempts.
- `503 Service Unavailable`: WP5-D session service or WP7 volunteer membership service unconfigured (fail closed).

---

### 4.3. Register with OTP
`POST /api/v1/auth/otp/register`

Self-registers independent worker capabilities (`independent_social_worker`, `field_reporter`, `volunteer`, `donor`). Preserves canonical identity if the user already holds another role under the same phone.

**Request Body:**
```json
{
  "challenge_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "otp_code": "481920",
  "role_code": "independent_social_worker",
  "scope_type": "platform"
}
```

**Response (HTTP 201 Created):**
```json
{
  "status": "ok",
  "user_id": "d3b07384-d113-4001-9a70-8b1732e796e6",
  "identifier_id": "e2a1b3c4-d5e6-7890-abcd-ef1234567890",
  "phone": "+919876543210",
  "role_code": "independent_social_worker",
  "scope_type": "platform",
  "session": {
    "session_id": "f47ac10b-58cc-4372-a567-0e02b2c3d479",
    "auth_method": "otp",
    "original_auth_method": "otp",
    "assurance_level": "aal1",
    "mfa_verified": false
  }
}
```

**Security Rules:**
- Clients cannot self-assign privileged roles (`platform_admin`, `ngo_owner`, etc.) -> `403 Forbidden`.
- Independent worker roles are restricted to `platform` scope -> `400 Bad Request` if scoped to organization/branch.

---

### 4.4. Phone Change (Authenticated)
1. `POST /api/v1/auth/otp/phone-change/request`:
   - Requires authenticated session context.
   - Registers new phone as `is_verified=False, is_primary=False`.
   - Sends OTP to the new phone.
2. `POST /api/v1/auth/otp/phone-change/verify`:
   - Verifies OTP for the new phone.
   - Promotes new identifier to `is_primary=True`.
   - Demotes previous primary phone while retaining history.

---

### 4.5. Account Recovery (Lost Phone)
1. `POST /api/v1/auth/otp/recovery/request`:
   - Requires `user_id`, `new_phone`, and `recovery_token`.
   - Validated against `RecoveryAuthorizer` (e.g. NGO-assisted verification or WP5-B recovery).
   - Fails closed (`503 Service Unavailable`) if recovery authorizer is unconfigured.
2. `POST /api/v1/auth/otp/recovery/verify`:
   - Verifies OTP and recovery authorization.
   - Rotates account phone to the verified new identifier, preserving all user history and grants.

---

## 5. Integration Contracts for Partner WPs

### 5.1. WP5-D Session Handoff Contract
WP5-C hands off the canonical `AuthenticatedPrincipal`:
```python
class SessionIssuer(Protocol):
    def issue_session(self, principal: AuthenticatedPrincipal) -> SessionHandoffResult:
        ...
```
WP5-D session middleware must preserve:
- `auth_method` (`otp`)
- `original_auth_method` (`otp`)
- `assurance_level` (`aal1`)
- `mfa_verified` (`False`)
- `verified_identifier_id` & `verified_identifier_type`

### 5.2. WP7 Volunteer Eligibility Contract
WP7 must implement:
```python
class VolunteerEligibilityProvider(Protocol):
    def verify_active_membership(self, user_id: UUID, scope: ScopeContext) -> bool:
        ...
```
Fails closed when unconfigured.

### 5.3. Android Mobile Integration Requirements
- The mobile app must prompt for international calling code and validate E.164 phone numbers with explicit `+`.
- Resend cooldown timer (30 seconds) must be enforced in the UI.
- Never store plaintext OTPs or session secrets in unencrypted device storage.

