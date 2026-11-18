# UniteCare — Rollback & Disaster Recovery Procedures ($0/Month Free Tier)
## Managed Cloud Platform Deployment Resilience Runbook for Vercel + Render + Neon + R2

This document defines standardized, verified procedures for rolling back application versions, reverting database migrations, and recovering from failures across Vercel Hobby, Render Free, Neon Free, and Cloudflare R2 Free.

---

## 1. Application Deployment Rollback

### 1.1 Vercel Frontend Rollback (Instant)
If a faulty deployment is promoted on either portal:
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
1. **Create Neon Branch:** In Neon Console, create an instant copy-on-write database branch (e.g. `pre-downgrade-backup`) before touching the schema.
2. **Execute Controlled Downgrade:** Run Alembic downgrade from a secure CLI using the Neon direct connection string:
   ```bash
   MIGRATION_DATABASE_URL="<NeonDirectPostgresURL>" alembic downgrade <target_revision>
   ```
3. **Verify Health:** Verify that `/api/v1/health/live` and `/api/v1/health/ready` report healthy status.

---

## 3. Disaster Recovery & Backup Strategy

### 3.1 Neon Free PostgreSQL Backups & Branching
- **Instant Branching:** Neon supports instant copy-on-write branching without extra storage cost if data changes are small.
- **Manual Export Command:**
  ```bash
  pg_dump "$DATABASE_URL" --format=custom --file="unitecare_backup_$(date +%Y%m%d_%H%M%S).dump"
  ```

### 3.2 Cloudflare R2 Document Durability
- Cloudflare R2 automatically replicates object data across multiple geographic regions with 99.999999999% (11 9's) annual durability.
- Objects in `unitecare-documents-free` can be backed up locally using `rclone` or AWS CLI:
  ```bash
  aws s3 sync s3://unitecare-documents-free ./backup_docs --endpoint-url="https://<account-id>.r2.cloudflarestorage.com"
  ```

### 3.3 GitHub Actions Scheduler Incident Response
If the scheduled workflow encounters an error or database issue:
1. Navigate to **Actions** → **Lifecycle Scheduler** in GitHub.
2. If necessary, click **Disable workflow** to pause scheduled runs while troubleshooting.
3. The PostgreSQL advisory lock (`849204820`) ensures no hung or stale process holds the lock indefinitely across restarts.
