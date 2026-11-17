# UniteCare — Rollback & Disaster Recovery Procedures
## Managed Cloud Platform Deployment Resilience Runbook

This document defines standardized, verified procedures for rolling back application versions, reverting database migrations, and recovering from failures across Vercel, Render, and Cloudflare R2.

---

## 1. Application Deployment Rollback

### 1.1 Vercel Frontend Rollback (Instant)
If a faulty deployment is promoted to production on either portal:
1. Navigate to **Vercel Dashboard** → Select Project (`unitecare-ngo-portal` or `unitecare-platform-admin`).
2. Go to the **Deployments** tab.
3. Locate the previous healthy deployment.
4. Click the three dots (`...`) → Select **Instant Rollback**.
5. Confirm the rollback. Vercel edge nodes will redirect traffic to the previous deployment within seconds without rebuilding.

### 1.2 Render Backend Rollback
If a backend deployment introduces runtime errors or regressions:
1. In the **Render Dashboard**, open the `unitecare-backend` Web Service.
2. Select the **Events** or **Deployments** tab.
3. Locate the last known good commit/deploy.
4. Click **Rollback to this deploy**.
5. Traffic will immediately route to the previous healthy container image.

---

## 2. Database Migration Rollback Procedures

Alembic tracks migration revisions sequentially. The current production migration head is `0009_wp6_d_lifecycle_persistence`.

> [!WARNING]
> **Data Loss Prevention:** Downgrading migrations that drop tables or columns can lead to irreversible data loss. Always verify existing data before executing a downgrade.

### Rollback Revision Map
| Current Revision | Previous Target Revision | Downgrade Command |
|---|---|---|
| `0009_wp6_d_lifecycle_persistence` | `0008_wp6_c_governance_and_invitations` | `alembic downgrade 0008_wp6_c_governance_and_invitations` |
| `0008_wp6_c_governance_and_invitations` | `0007_wp6_b_onboarding` | `alembic downgrade 0007_wp6_b_onboarding` |
| `0007_wp6_b_onboarding` | `0007_wp6_a_hq_hardening` | `alembic downgrade 0007_wp6_a_hq_hardening` |
| `0007_wp6_a_hq_hardening` | `0006_wp6_a_organization_core` | `alembic downgrade 0006_wp6_a_organization_core` |

### Safe Downgrade Protocol
1. **Export Snapshot:** Take an on-demand snapshot of Render Managed PostgreSQL before touching the schema.
2. **Maintenance Window:** Place the backend in maintenance mode or stop the Web Service to prevent concurrent writes.
3. **Execute Controlled Downgrade:** Run Alembic downgrade from a secure CLI with `DATABASE_URL` configured.
4. **Verify Health:** Verify that `/api/v1/health/live` and `/api/v1/health/ready` report healthy status.

---

## 3. Disaster Recovery & Backup Strategy

### 3.1 Render Managed PostgreSQL Backups
- **Continuous WAL Archiving:** Render Managed PostgreSQL includes continuous automated point-in-time recovery (PITR) on supported plans.
- **Daily Automated Snapshots:** Maintained automatically by Render with configurable retention (minimum 7 days on standard plans).
- **Manual Export Command:**
  ```bash
  pg_dump "$DATABASE_URL" --format=custom --file="unitecare_prod_$(date +%Y%m%d_%H%M%S).dump"
  ```

### 3.2 Cloudflare R2 Document Durability
- Cloudflare R2 automatically replicates object data across multiple geographic regions with 99.999999999% (11 9's) annual durability.
- Enable **Object Versioning** on the `unitecare-documents-production` bucket to protect against accidental deletions or overwrites.
