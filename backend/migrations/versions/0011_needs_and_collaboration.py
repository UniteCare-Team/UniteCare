"""Community Needs and Multi-NGO Collaboration schema.

Revision ID: 0011_needs_and_collaboration
Revises: 0010_unified_ngo_registration_and_membership
Create Date: 2026-12-04 16:00:00.000000

Purely additive and reversible migration:
1. Creates community_needs table (privacy-safe community needs without beneficiary PII).
2. Creates need_collaborations table supporting multi-NGO contributions, separate
   request vs accepted commitment lifecycles, and DB-level duplicate prevention.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011_needs_and_collaboration"
down_revision: str | Sequence[str] | None = (
    "0010_unified_ngo_registration_and_membership"
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create community_needs and need_collaborations tables."""
    op.create_table(
        "community_needs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "category",
            sa.String(length=64),
            server_default="other",
            nullable=False,
        ),
        sa.Column(
            "urgency",
            sa.String(length=16),
            server_default="medium",
            nullable=False,
        ),
        sa.Column("locality", sa.String(length=150), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=100), nullable=True),
        sa.Column("state_province", sa.String(length=100), nullable=False),
        sa.Column(
            "country_code",
            sa.String(length=2),
            server_default="IN",
            nullable=False,
        ),
        sa.Column("required_resources", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="open",
            nullable=False,
        ),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("submitting_organization_id", sa.Uuid(), nullable=True),
        sa.Column(
            "disclose_source",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("timeframe_label", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["submitted_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["submitting_organization_id"], ["organizations.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "category IN ('disaster_relief', 'healthcare', 'education', 'child_welfare', "
            "'community_development', 'food_and_nutrition', 'housing_and_shelter', 'environment', 'other')",
            name="community_needs_category_valid",
        ),
        sa.CheckConstraint(
            "urgency IN ('low', 'medium', 'high', 'critical')",
            name="community_needs_urgency_valid",
        ),
        sa.CheckConstraint(
            "status IN ('open', 'partially_committed', 'in_progress', 'fulfilled', 'closed', 'cancelled')",
            name="community_needs_status_valid",
        ),
        sa.CheckConstraint(
            "source_type IN ('ngo', 'volunteer', 'independent_social_worker', 'field_reporter', 'platform_admin')",
            name="community_needs_source_type_valid",
        ),
    )
    op.create_index("ix_community_needs_status", "community_needs", ["status"])
    op.create_index("ix_community_needs_category", "community_needs", ["category"])
    op.create_index("ix_community_needs_urgency", "community_needs", ["urgency"])
    op.create_index("ix_community_needs_city", "community_needs", ["city"])
    op.create_index(
        "ix_community_needs_state_province", "community_needs", ["state_province"]
    )
    op.create_index(
        "ix_community_needs_submitting_org_id",
        "community_needs",
        ["submitting_organization_id"],
    )
    op.create_index("ix_community_needs_created_at", "community_needs", ["created_at"])

    op.create_table(
        "need_collaborations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("need_id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            server_default="requested",
            nullable=False,
        ),
        sa.Column("proposed_contribution", sa.Text(), nullable=False),
        sa.Column("contributed_resources", sa.JSON(), nullable=False),
        sa.Column("progress_percent", sa.Integer(), nullable=True),
        sa.Column("progress_notes", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_reason", sa.Text(), nullable=True),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["need_id"], ["community_needs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["branch_id"], ["organization_branches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('requested', 'accepted', 'in_progress', 'completed', 'declined', 'withdrawn')",
            name="need_collaborations_status_valid",
        ),
        sa.CheckConstraint(
            "progress_percent IS NULL OR (progress_percent >= 0 AND progress_percent <= 100)",
            name="need_collaborations_progress_percent_valid",
        ),
    )
    op.create_index(
        "ix_need_collaborations_need_id", "need_collaborations", ["need_id"]
    )
    op.create_index(
        "ix_need_collaborations_organization_id",
        "need_collaborations",
        ["organization_id"],
    )
    op.create_index(
        "ix_need_collaborations_branch_id", "need_collaborations", ["branch_id"]
    )
    op.create_index("ix_need_collaborations_status", "need_collaborations", ["status"])
    op.create_index(
        "uq_need_collaborations_active_org_need",
        "need_collaborations",
        ["need_id", "organization_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('requested', 'accepted', 'in_progress')"),
        sqlite_where=sa.text("status IN ('requested', 'accepted', 'in_progress')"),
    )


def downgrade() -> None:
    """Drop need_collaborations and community_needs cleanly."""
    op.drop_index(
        "uq_need_collaborations_active_org_need",
        table_name="need_collaborations",
    )
    op.drop_index("ix_need_collaborations_status", table_name="need_collaborations")
    op.drop_index("ix_need_collaborations_branch_id", table_name="need_collaborations")
    op.drop_index(
        "ix_need_collaborations_organization_id", table_name="need_collaborations"
    )
    op.drop_index("ix_need_collaborations_need_id", table_name="need_collaborations")
    op.drop_table("need_collaborations")

    op.drop_index("ix_community_needs_created_at", table_name="community_needs")
    op.drop_index("ix_community_needs_submitting_org_id", table_name="community_needs")
    op.drop_index("ix_community_needs_state_province", table_name="community_needs")
    op.drop_index("ix_community_needs_city", table_name="community_needs")
    op.drop_index("ix_community_needs_urgency", table_name="community_needs")
    op.drop_index("ix_community_needs_category", table_name="community_needs")
    op.drop_index("ix_community_needs_status", table_name="community_needs")
    op.drop_table("community_needs")
