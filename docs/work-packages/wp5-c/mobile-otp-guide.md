# WP5-C Mobile OTP Authentication Implementation & Architecture Guide

**Component:** UniteCare Backend Authentication  
**Work Package:** WP5-C (Akash)  
**Branch:** `feature/wp5-c-mobile-otp`  
**Base Revision:** `0002_wp5_a_identity_core` (Merge `d6ce5be`)  
**New Revision:** `0003_wp5_c_otp_challenges`  

---

## 1. Architectural Summary

WP5-C delivers an extensible, cryptographically hardened mobile OTP authentication subsystem designed for high abuse resistance and strict adherence to UniteCare's canonical identity architecture.

```
                    ┌──────────────────────────────┐
                    │     Client / Android App     │
                    └──────────────┬───────────────┘
                                   │ /api/v1/auth/otp/*
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│                          FastAPI Router                          │
│                     (app.api.v1.auth_otp)                        │
└──────────────────────────────────┬───────────────────────────────┘
                                   │
                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│                            OTPService                            │
│                    (app.auth.otp.service)                        │
├─────────────────┬────────────────┬───────────────┬──────────────┤
│  Rate Limiting  │ Challenge Lock │ Security/HMAC │ Token Replay │
│  & Cooldown     │ & Attempts     │ Digest Binding│ Prevention   │
└────────┬────────┴────────┬───────┴───────┬───────┴──────┬───────┘
         │                 │               │              │
         ▼                 ▼               ▼              ▼
┌─────────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│ SMSDelivery     │ │ Volunteer   │ │ Identity    │ │ Session     │
│ Provider        │ │ Eligibility │ │ Service     │ │ Issuer      │
│ (app.auth.otp.  │ │ Provider    │ │ (app.       │ │ (app.auth.  │
│  delivery)      │ │ (WP7        │ │  identity.  │ │  otp.       │
│                 │ │  boundary)  │ │  service)   │ │  session)   │
└─────────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
```

---

## 2. Database Schema (`otp_challenges`)

Table `otp_challenges` stores challenge lifecycle state, HMAC digests, and rate-limiting metadata:

| Column | Type | Constraints / Default | Description |
|---|---|---|---|
| `id` | `UUID` | PK, default `uuid4()` | Challenge primary key |
| `phone` | `VARCHAR(32)` | NOT NULL, indexed | Normalized E.164 phone number |
| `user_id` | `UUID` | FK → `users.id` (`ON DELETE RESTRICT`) | Optional user reference |
| `identifier_id` | `UUID` | FK → `user_identifiers.id` (`ON DELETE RESTRICT`) | Target login identifier |
| `purpose` | `VARCHAR(32)` | NOT NULL, `DEFAULT 'login'` | `login`, `registration`, `phone_change`, `recovery` |
| `otp_digest` | `VARCHAR(128)` | NOT NULL | Keyed HMAC-SHA256 digest bound to challenge ID |
| `salt` | `VARCHAR(64)` | NOT NULL | Per-challenge 16-byte cryptographic hex salt |
| `status` | `VARCHAR(32)` | NOT NULL, `DEFAULT 'pending'` | `pending`, `verified`, `failed`, `locked`, `expired`, `superseded` |
| `delivery_status` | `VARCHAR(32)` | NOT NULL, `DEFAULT 'pending'` | `pending`, `sent`, `failed` |
| `attempts_count` | `INTEGER` | NOT NULL, `DEFAULT 0` | Current failed verification attempts |
| `max_attempts` | `INTEGER` | NOT NULL, `DEFAULT 5` | Maximum attempts before locking |
| `resend_cooldown_until` | `TIMESTAMPTZ` | NOT NULL | Timestamp when resend cooldown expires |
| `expires_at` | `TIMESTAMPTZ` | NOT NULL, indexed | Challenge expiration timestamp (300s default) |
| `verified_at` | `TIMESTAMPTZ` | NULL | Verification completion timestamp |
| `consumed_at` | `TIMESTAMPTZ` | NULL | Timestamp when challenge was consumed |
| `locked_at` | `TIMESTAMPTZ` | NULL | Timestamp when challenge was locked |
| `superseded_at` | `TIMESTAMPTZ` | NULL | Timestamp when challenge was superseded |
| `sent_at` | `TIMESTAMPTZ` | NULL | Transmission timestamp from delivery provider |
| `request_source_fingerprint` | `VARCHAR(128)` | NULL, indexed | Request source / client IP fingerprint |
| `created_at` | `TIMESTAMPTZ` | NOT NULL, `DEFAULT NOW()` | Challenge creation timestamp |
| `updated_at` | `TIMESTAMPTZ` | NOT NULL, `DEFAULT NOW()` | Record update timestamp |

---

## 3. Concurrency & Isolation Strategy

1. **Row-Level Locking:** During verification (`verify_otp`), the challenge row is fetched using `SELECT ... FOR UPDATE` on supported engines (PostgreSQL) to serialize simultaneous verification attempts and prevent race-condition double-consumption.
2. **Atomic Verification State:** Setting status to `verified` and populating `consumed_at` occurs within the same transaction as identity verification.
3. **Transaction Boundaries:** `OTPService` flushes state to the active session. Commit or rollback ownership belongs to the calling API route or application transaction boundary.

