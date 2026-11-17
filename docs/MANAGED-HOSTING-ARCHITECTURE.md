# UniteCare — Managed Cloud Platform Architecture Specification
## Target Managed Infrastructure: Vercel + Render + Cloudflare R2

> [!NOTE]
> **Architecture Decision & Strategy:**
> UniteCare has officially adopted a 100% managed cloud infrastructure model. Self-managed VPS servers, manual systemd units, manual Nginx reverse proxies, host-bound local storage, and manual server administration are retired. The platform is operated natively across leading managed platforms with zero routine server maintenance.

---

## 1. Architectural Overview & Component Allocation

```
                                  [ Browser / Client Users ]
                                              │
                    ┌─────────────────────────┴─────────────────────────┐
                    ▼                                                   ▼
       ┌─────────────────────────┐                         ┌─────────────────────────┐
       │     Vercel Project 1    │                         │     Vercel Project 2    │
       │     `apps/ngo-portal`   │                         │ `apps/platform-admin`   │
       │   https://ngo.unitecare │                         │  https://admin.unitecare│
       └────────────┬────────────┘                         └────────────┬────────────┘
                    │                                                   │
                    │ Next.js Same-Origin Proxy (`/api/v1/*`)           │
                    │ or Direct CORS with Exact Allowed Origins         │
                    └─────────────────────────┬─────────────────────────┘
                                              │
                                              ▼
                                 ┌─────────────────────────┐
                                 │    Render Web Service   │
                                 │   `unitecare-backend`   │
                                 │     (Python/FastAPI)    │
                                 └────────────┬────────────┘
                                              │
                      ┌───────────────────────┴───────────────────────┐
                      ▼                                               ▼
         ┌─────────────────────────┐                     ┌─────────────────────────┐
         │ Render Managed Postgres │                     │   Cloudflare R2 Bucket  │
         │  (Alembic 0001-0009)    │                     │  (Private S3 Storage)   │
         │  Internal SSL Link      │                     │  Presigned URL Access   │
         └─────────────────────────┘                     └─────────────────────────┘
                      ▲
                      │ Internal Connection
         ┌────────────┴────────────┐
         │     Render Cron Job     │
         │`unitecare-lifecycle-cron`
         │ (Scheduler, Reminders,  │
         │    Outbox Processing)   │
         └─────────────────────────┘
```

### Component Responsibility Matrix

| Component | Platform | Runtime / Plan | Purpose & Responsibilities |
|---|---|---|---|
| **NGO Portal** | Vercel | Next.js 15 (Node 22) | Public NGO self-service registration, compliance document uploads, branch management, inventory governance. Root: `apps/ngo-portal`. |
| **Platform Admin** | Vercel | Next.js 15 (Node 22) | State & statutory administrative review, multi-factor authentication (TOTP), lifecycle overview, NGO application approval/rejection. Root: `apps/platform-admin`. |
| **FastAPI Backend** | Render | Python 3.14 (Starter Web Service) | Central REST API (`/api/v1`), Argon2id password hashing, AES-256-GCM MFA encryption, session issuance, CSRF protection, RBAC validation. Root: `backend`. |
| **Scheduled Processing**| Render | Python 3.14 (Cron Job `*/15 * * * *`) | Periodic standby resumption, 180-day inactivity evaluation, milestone reminders, outbox transactional dispatch. Command: `python -m app.lifecycle.scheduler`. |
| **Application Database**| Render | Managed PostgreSQL 16 (Starter/Standard) | ACID storage for users, identifiers, credentials, organizations, applications, branches, lifecycle entities, audit logs, outbox. |
| **Document Storage** | Cloudflare R2 | S3-compatible Private Object Storage | Encrypted, private compliance documents (registration certificates, PAN, 12A/80G, bylaws, address proofs). Direct browser access via short-lived presigned URLs. |
| **CI / Automated Testing** | GitHub Actions | Ubuntu Latest Runners | Ephemeral database testing, unit/integration suites, production builds, Playwright browser journeys A-H. |

---

## 2. Session, Authentication & Cross-Origin Security Model

### 2.1 Same-Origin Vercel Rewrites Architecture
Both Next.js frontends (`apps/ngo-portal/next.config.js` and `apps/platform-admin/next.config.js`) implement reverse-proxy rewrites:
```javascript
async rewrites() {
  return [
    {
      source: '/api/v1/:path*',
      destination: `${process.env.BACKEND_API_URL}/api/v1/:path*`,
    },
  ];
}
```

**Security Benefits:**
1. **1st-Party Cookie Scope:** Browser sessions (`uc_session`, `uc_csrf_token`) are issued as 1st-party cookies bound to the portal origin (`SameSite=Lax`, `Secure`, `HttpOnly`).
2. **Zero Third-Party Cookie Deprecation Vulnerability:** Immune to Safari ITP and Chrome third-party cookie restrictions.
3. **Zero Preflight Latency:** Standard requests do not require CORS `OPTIONS` round-trips.

### 2.2 Direct Cross-Origin API Compatibility
For scenarios where clients access the Render backend directly (e.g. mobile applications or preview micro-frontends):
- **CORS Allowlist:** Configured strictly via `UNITECARE_CORS_ALLOWED_ORIGINS` (never wildcard `*`).
- **Credentialed Transports:** `allow_credentials=True` enabled with exact origin matching.
- **CSRF Defense:** Double-submit cookie verification (`uc_csrf_token` cookie matching `X-CSRF-Token` header) with HMAC binding to the active session ID.

---

## 3. Private Document Storage (Cloudflare R2)

Compliance documents submitted by NGOs contain sensitive legal and statutory materials.
- **Zero Public Access:** The R2 bucket is strictly private. Public URL access is disabled at the bucket level.
- **PostgreSQL Reference Ownership:** Documents are tracked in the `organization_documents` table with columns `storage_path`, `checksum_sha256`, `mime_type`, and `file_size_bytes`.
- **Presigned URLs:**
  - **Upload:** Generated with restricted 15-minute validity, constrained MIME types, and 10MB file size limits.
  - **Download:** Generated with 15-minute validity, forcing `Content-Disposition: attachment`.
- **Local Fallback:** Development and test environments use `LocalDiskFileStorage` with path-traversal sanitization and identical validation logic.

---

## 4. Domain & DNS Routing Strategy

### Target Production Mappings
| Target Subdomain | Service | Provider Target | DNS Record Type |
|---|---|---|---|
| `ngo.unitecare.in` | NGO Portal | `cname.vercel-dns.com` | CNAME |
| `admin.unitecare.in` | Platform Admin | `cname.vercel-dns.com` | CNAME |
| `api.unitecare.in` | Backend API | `unitecare-backend.onrender.com` | CNAME |

> [!IMPORTANT]
> **Domain Control Status:**
> The domain `unitecare.in` currently resolves to an external server IP (`93.127.173.44`). Production DNS record creation must occur only after administrative registrar transfer or DNS delegation is verified. Until DNS verification is complete, the platform operates transparently on provider-assigned domains (`unitecare-ngo-portal.vercel.app`, `unitecare-platform-admin.vercel.app`, `unitecare-backend.onrender.com`).
