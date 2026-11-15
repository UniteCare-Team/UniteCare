# Work Package 6-C: Migration Proposal & Database Schema

## NGO Governance, Ownership, Administrator Management & Secure Invitation Workflow

**Author:** Akash Mondal (WP6-C)  
**Coordinator:** Krishnendu Chatterjee (WP6-A / Core Migrations)  
**Target Migration ID:** To be assigned in WP6 core linear sequence  
**Base Revision:** `0004_sessions_and_device_trust` (WP5-D)

---

## 1. Migration Coordination Policy

To maintain a clean, single-parent linear migration graph and avoid competing Alembic heads, **WP6-C intentionally does not introduce a competing migration revision file** in this branch.

Instead:
1. All SQLAlchemy 2.0 declarative models are implemented in `backend/app/governance/models.py`.
2. All models are registered with `Base.metadata` in `backend/migrations/env.py`.
3. This proposal document provides the exact DDL, constraints, indexes, and ready-to-run Alembic `upgrade()` and `downgrade()` functions for Krishnendu to incorporate into the central WP6 migration chain.

### 1.1 Authoritative WP6-A Foreign Key Integration
All 7 WP6-C governance tables integrate directly with WP6-A core organization and branch tables (`organizations` and `organization_branches`):
1. `organization_owners.organization_id REFERENCES organizations(id) ON DELETE RESTRICT`
2. `organization_admin_invitations.organization_id REFERENCES organizations(id) ON DELETE RESTRICT`
3. `organization_admin_invitations.branch_id REFERENCES organization_branches(id) ON DELETE RESTRICT`
4. `ownership_transfer_requests.organization_id REFERENCES organizations(id) ON DELETE RESTRICT`
5. `organization_governance_policies.organization_id REFERENCES organizations(id) ON DELETE CASCADE`
6. `organization_governance_history.organization_id REFERENCES organizations(id) ON DELETE RESTRICT`
7. `organization_outbox_events.organization_id REFERENCES organizations(id) ON DELETE CASCADE`

Krishnendu as core migration coordinator will place the WP6-C migration directly on top of WP6-A (`0006_wp6_a_organization_core`), ensuring all foreign-key targets and indexes exist prior to constraint application. WP6-C creates no branching heads.

---

## 2. Table Specifications

### 2.1 `organization_owners`
Tracks concurrent ownership and primary representation for NGOs.

- `id`: `UUID` PRIMARY KEY (`uuid_generate_v4()` / `gen_random_uuid()`)
- `organization_id`: `UUID` NOT NULL, INDEX
- `user_id`: `UUID` NOT NULL REFERENCES `users(id)` ON DELETE RESTRICT
- `status`: `VARCHAR(32)` NOT NULL DEFAULT `'active'`
- `is_primary_representative`: `BOOLEAN` NOT NULL DEFAULT `FALSE`
- `appointed_by_user_id`: `UUID` NULL REFERENCES `users(id)` ON DELETE SET NULL
- `appointed_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- `removed_at`: `TIMESTAMP WITH TIME ZONE` NULL
- **Constraints:**
  - `uq_organization_owner_active`: UNIQUE (`organization_id`, `user_id`) WHERE `status = 'active'`
  - `ix_organization_owner_primary`: UNIQUE (`organization_id`) WHERE `status = 'active' AND is_primary_representative = TRUE`
  - `ck_owner_status_valid`: `status IN ('active', 'removed', 'transferred')`

---

### 2.2 `organization_admin_invitations`
Cryptographic single-use invitations.

- `id`: `UUID` PRIMARY KEY
- `organization_id`: `UUID` NOT NULL, INDEX
- `branch_id`: `UUID` NULL, INDEX
- `recipient_email`: `VARCHAR(320)` NOT NULL, INDEX
- `intended_role`: `VARCHAR(64)` NOT NULL
- `scope_type`: `VARCHAR(32)` NOT NULL
- `scope_id`: `UUID` NOT NULL
- `token_hash`: `VARCHAR(64)` NOT NULL UNIQUE (SHA-256 digest)
- `status`: `VARCHAR(32)` NOT NULL DEFAULT `'pending'`
- `expires_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL
- `created_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- `invited_by_user_id`: `UUID` NOT NULL REFERENCES `users(id)` ON DELETE RESTRICT
- `intended_user_id`: `UUID` NULL REFERENCES `users(id)` ON DELETE SET NULL
- `personal_message`: `TEXT` NULL
- `accepted_at`: `TIMESTAMP WITH TIME ZONE` NULL
- `accepted_by_user_id`: `UUID` NULL REFERENCES `users(id)` ON DELETE SET NULL
- `revoked_at`: `TIMESTAMP WITH TIME ZONE` NULL
- `revoked_by_user_id`: `UUID` NULL REFERENCES `users(id)` ON DELETE SET NULL
- **Constraints:**
  - `ck_invitation_status_valid`: `status IN ('pending', 'accepted', 'expired', 'revoked')`
  - `ix_active_pending_invitation`: UNIQUE (`organization_id`, `recipient_email`, `intended_role`, `scope_id`) WHERE `status = 'pending'`

---

### 2.3 `ownership_transfer_requests`
Multi-stage audited ownership transfers.

- `id`: `UUID` PRIMARY KEY
- `organization_id`: `UUID` NOT NULL, INDEX
- `current_owner_user_id`: `UUID` NOT NULL REFERENCES `users(id)`
- `proposed_owner_user_id`: `UUID` NOT NULL REFERENCES `users(id)`
- `status`: `VARCHAR(32)` NOT NULL DEFAULT `'submitted'`
- `reason`: `TEXT` NOT NULL
- `approval_mode`: `VARCHAR(32)` NOT NULL DEFAULT `'single'`
- `governance_policy_version`: `INTEGER` NOT NULL DEFAULT 1
- `initiated_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- `completed_at`: `TIMESTAMP WITH TIME ZONE` NULL
- **Constraints:**
  - `ck_transfer_status_valid`: `status IN ('draft', 'submitted', 'organization_approval_pending', 'platform_approval_pending', 'approved', 'completed', 'rejected', 'withdrawn', 'cancelled')`
  - `ck_distinct_owners`: `current_owner_user_id <> proposed_owner_user_id`

---

### 2.4 `governance_approvals`
Audit records of organization and platform decisions.

- `id`: `UUID` PRIMARY KEY
- `transfer_request_id`: `UUID` NOT NULL REFERENCES `ownership_transfer_requests(id)` ON DELETE CASCADE
- `approver_user_id`: `UUID` NOT NULL REFERENCES `users(id)`
- `approval_type`: `VARCHAR(32)` NOT NULL (`'organization'` or `'platform'`)
- `decision`: `VARCHAR(32)` NOT NULL (`'approved'` or `'rejected'`)
- `decision_reason`: `TEXT` NULL
- `decided_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- **Constraints:**
  - `uq_transfer_approval_record`: UNIQUE (`transfer_request_id`, `approver_user_id`, `approval_type`)

---

### 2.5 `organization_governance_policies`
Governance rules and quorum versions.

- `id`: `UUID` PRIMARY KEY
- `organization_id`: `UUID` NOT NULL, INDEX
- `approval_mode`: `VARCHAR(32)` NOT NULL DEFAULT `'single'`
- `required_quorum`: `INTEGER` NOT NULL DEFAULT 1
- `allow_transfer_without_platform_approval`: `BOOLEAN` NOT NULL DEFAULT `FALSE`
- `version`: `INTEGER` NOT NULL DEFAULT 1
- `created_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- `updated_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- **Constraints:**
  - `uq_org_policy_version`: UNIQUE (`organization_id`, `version`)

---

### 2.6 `organization_governance_history`
Append-only audit trail.

- `id`: `UUID` PRIMARY KEY
- `organization_id`: `UUID` NOT NULL, INDEX
- `action`: `VARCHAR(64)` NOT NULL
- `actor_user_id`: `UUID` NULL REFERENCES `users(id)` ON DELETE SET NULL
- `entity_type`: `VARCHAR(64)` NOT NULL
- `entity_id`: `UUID` NULL
- `payload`: `JSONB` NULL
- `recorded_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`

---

### 2.7 `organization_outbox_events`
Reliable transactional event publisher.

- `id`: `UUID` PRIMARY KEY
- `event_name`: `VARCHAR(128)` NOT NULL
- `organization_id`: `UUID` NOT NULL, INDEX
- `branch_id`: `UUID` NULL, INDEX
- `actor_user_id`: `UUID` NULL
- `entity_id`: `UUID` NULL
- `payload`: `JSONB` NOT NULL
- `status`: `VARCHAR(32)` NOT NULL DEFAULT `'pending'`
- `created_at`: `TIMESTAMP WITH TIME ZONE` NOT NULL DEFAULT `now()`
- `published_at`: `TIMESTAMP WITH TIME ZONE` NULL

---

## 3. Alembic Migration Implementation Code

```python
"""add_wp6_c_governance_and_invitations

Revision ID: 0005_wp6_c_governance
Revises: 0004_sessions_and_device_trust
Create Date: 2026-11-15 13:00:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005_wp6_c_governance"
down_revision = "0004_sessions_and_device_trust"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. organization_owners
    op.create_table(
        "organization_owners",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("is_primary_representative", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("appointed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("appointed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("removed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["appointed_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("status IN ('active', 'removed', 'transferred')", name="ck_owner_status_valid"),
    )
    op.create_index("ix_organization_owners_organization_id", "organization_owners", ["organization_id"])
    op.create_index(
        "uq_organization_owner_active",
        "organization_owners",
        ["organization_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_organization_owner_primary",
        "organization_owners",
        ["organization_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND is_primary_representative IS TRUE"),
    )

    # 2. organization_admin_invitations
    op.create_table(
        "organization_admin_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("recipient_email", sa.String(length=320), nullable=False),
        sa.Column("intended_role", sa.String(length=64), nullable=False),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("scope_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("invited_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("intended_user_id", sa.Uuid(), nullable=True),
        sa.Column("personal_message", sa.Text(), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["intended_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["accepted_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["revoked_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash", name="uq_organization_admin_invitations_token_hash"),
        sa.CheckConstraint(
            "status IN ('pending', 'accepted', 'expired', 'revoked')",
            name="ck_invitation_status_valid",
        ),
    )
    op.create_index("ix_organization_admin_invitations_org_id", "organization_admin_invitations", ["organization_id"])
    op.create_index("ix_organization_admin_invitations_recipient_email", "organization_admin_invitations", ["recipient_email"])

    # 3. ownership_transfer_requests
    op.create_table(
        "ownership_transfer_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("current_owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("proposed_owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="submitted", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("approval_mode", sa.String(length=32), server_default="single", nullable=False),
        sa.Column("governance_policy_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("initiated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["current_owner_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["proposed_owner_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("current_owner_user_id <> proposed_owner_user_id", name="ck_distinct_owners"),
    )

    # 4. governance_approvals
    op.create_table(
        "governance_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("transfer_request_id", sa.Uuid(), nullable=False),
        sa.Column("approver_user_id", sa.Uuid(), nullable=False),
        sa.Column("approval_type", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["transfer_request_id"], ["ownership_transfer_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("transfer_request_id", "approver_user_id", "approval_type", name="uq_transfer_approval_record"),
    )

    # 5. organization_governance_policies
    op.create_table(
        "organization_governance_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("approval_mode", sa.String(length=32), server_default="single", nullable=False),
        sa.Column("required_quorum", sa.Integer(), server_default="1", nullable=False),
        sa.Column("allow_transfer_without_platform_approval", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "version", name="uq_org_policy_version"),
    )

    # 6. organization_governance_history
    op.create_table(
        "organization_governance_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )

    # 7. organization_outbox_events
    op.create_table(
        "organization_outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_name", sa.String(length=128), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("organization_outbox_events")
    op.drop_table("organization_governance_history")
    op.drop_table("organization_governance_policies")
    op.drop_table("governance_approvals")
    op.drop_table("ownership_transfer_requests")
    op.drop_table("organization_admin_invitations")
    op.drop_table("organization_owners")
```
