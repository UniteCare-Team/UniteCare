"""MT-07 Increment 2: Volunteer Assignment Coordination, Cancellation & Reassignment Lineage.

Revision ID: 0024_mt07_volunteer_assignment_coordination
Revises: 0023_mt07_multi_ngo_contribution_lifecycle
Create Date: 2026-12-10 14:15:00.000000

Additive and reversible migration extending `volunteer_assignments` with:
- `collaboration_id` linking to `need_collaborations`
- `cancelled_at`, `cancelled_by_user_id`, `cancellation_reason`
- `reassigned_from_assignment_id`, `reassignment_reason`
- Partial unique index `uq_vol_assignments_active_need_user` preventing duplicate
  active/pending assignments for the same volunteer on the same Need within an NGO.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0024_mt07_volunteer_assignment_coordination"
down_revision: str | Sequence[str] | None = "0023_mt07_multi_ngo_contribution_lifecycle"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_offline_mode() -> bool:
    try:
        return context.is_offline_mode()
    except NameError, AttributeError:
        return False


def _is_postgresql() -> bool:
    if _is_offline_mode():
        try:
            return context.get_context().dialect.name == "postgresql"
        except NameError, AttributeError:
            return False
    return op.get_bind().dialect.name == "postgresql"


def _existing_columns(table_name: str) -> set[str]:
    if _is_offline_mode():
        return set()
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return set()
    return {col["name"] for col in inspector.get_columns(table_name)}


def _existing_indexes(table_name: str) -> set[str]:
    if _is_offline_mode():
        return set()
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return set()
    return {idx["name"] for idx in inspector.get_indexes(table_name) if idx.get("name")}


def _foreign_key_names_for_column(
    table_name: str, column_name: str, default_name: str
) -> list[str]:
    if _is_offline_mode():
        return [default_name]
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table_name):
        return []
    return [
        fk["name"]
        for fk in inspector.get_foreign_keys(table_name)
        if fk.get("name") and column_name in (fk.get("constrained_columns") or [])
    ]


def upgrade() -> None:
    existing = _existing_columns("volunteer_assignments")
    indexes = _existing_indexes("volunteer_assignments")
    is_pg = _is_postgresql()

    if is_pg:
        if "collaboration_id" not in existing:
            op.add_column(
                "volunteer_assignments",
                sa.Column("collaboration_id", sa.Uuid(), nullable=True),
            )
            op.create_foreign_key(
                "fk_vol_assignments_collaboration_id",
                "volunteer_assignments",
                "need_collaborations",
                ["collaboration_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "cancelled_at" not in existing:
            op.add_column(
                "volunteer_assignments",
                sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
            )
        if "cancelled_by_user_id" not in existing:
            op.add_column(
                "volunteer_assignments",
                sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
            )
            op.create_foreign_key(
                "fk_vol_assignments_cancelled_by_user_id",
                "volunteer_assignments",
                "users",
                ["cancelled_by_user_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "cancellation_reason" not in existing:
            op.add_column(
                "volunteer_assignments",
                sa.Column("cancellation_reason", sa.Text(), nullable=True),
            )
        if "reassigned_from_assignment_id" not in existing:
            op.add_column(
                "volunteer_assignments",
                sa.Column("reassigned_from_assignment_id", sa.Uuid(), nullable=True),
            )
            op.create_foreign_key(
                "fk_vol_assignments_reassigned_from_id",
                "volunteer_assignments",
                "volunteer_assignments",
                ["reassigned_from_assignment_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "reassignment_reason" not in existing:
            op.add_column(
                "volunteer_assignments",
                sa.Column("reassignment_reason", sa.Text(), nullable=True),
            )
    else:
        with op.batch_alter_table("volunteer_assignments") as batch_op:
            if "collaboration_id" not in existing:
                batch_op.add_column(
                    sa.Column("collaboration_id", sa.Uuid(), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_vol_assignments_collaboration_id",
                    "need_collaborations",
                    ["collaboration_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if "cancelled_at" not in existing:
                batch_op.add_column(
                    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True)
                )
            if "cancelled_by_user_id" not in existing:
                batch_op.add_column(
                    sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_vol_assignments_cancelled_by_user_id",
                    "users",
                    ["cancelled_by_user_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if "cancellation_reason" not in existing:
                batch_op.add_column(
                    sa.Column("cancellation_reason", sa.Text(), nullable=True)
                )
            if "reassigned_from_assignment_id" not in existing:
                batch_op.add_column(
                    sa.Column("reassigned_from_assignment_id", sa.Uuid(), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_vol_assignments_reassigned_from_id",
                    "volunteer_assignments",
                    ["reassigned_from_assignment_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if "reassignment_reason" not in existing:
                batch_op.add_column(
                    sa.Column("reassignment_reason", sa.Text(), nullable=True)
                )

    if "ix_vol_assignments_collaboration_id" not in indexes:
        op.create_index(
            "ix_vol_assignments_collaboration_id",
            "volunteer_assignments",
            ["collaboration_id"],
        )
    if "uq_vol_assignments_active_need_user" not in indexes:
        op.create_index(
            "uq_vol_assignments_active_need_user",
            "volunteer_assignments",
            ["organization_id", "need_id", "assigned_user_id"],
            unique=True,
            postgresql_where=sa.text(
                "need_id IS NOT NULL AND status IN ('pending_acceptance', 'accepted', 'in_progress')"
            ),
            sqlite_where=sa.text(
                "need_id IS NOT NULL AND status IN ('pending_acceptance', 'accepted', 'in_progress')"
            ),
        )


def downgrade() -> None:
    existing = _existing_columns("volunteer_assignments")
    indexes = _existing_indexes("volunteer_assignments")
    is_pg = _is_postgresql()
    fk_reassigned_from = _foreign_key_names_for_column(
        "volunteer_assignments",
        "reassigned_from_assignment_id",
        "fk_vol_assignments_reassigned_from_id",
    )
    fk_cancelled_by = _foreign_key_names_for_column(
        "volunteer_assignments",
        "cancelled_by_user_id",
        "fk_vol_assignments_cancelled_by_user_id",
    )
    fk_collaboration = _foreign_key_names_for_column(
        "volunteer_assignments",
        "collaboration_id",
        "fk_vol_assignments_collaboration_id",
    )

    if "uq_vol_assignments_active_need_user" in indexes:
        op.drop_index(
            "uq_vol_assignments_active_need_user",
            table_name="volunteer_assignments",
        )
    if "ix_vol_assignments_collaboration_id" in indexes:
        op.drop_index(
            "ix_vol_assignments_collaboration_id",
            table_name="volunteer_assignments",
        )

    if is_pg:
        if "reassignment_reason" in existing:
            op.drop_column("volunteer_assignments", "reassignment_reason")
        if "reassigned_from_assignment_id" in existing:
            for fk_name in fk_reassigned_from:
                op.drop_constraint(
                    fk_name,
                    "volunteer_assignments",
                    type_="foreignkey",
                )
            op.drop_column("volunteer_assignments", "reassigned_from_assignment_id")
        if "cancellation_reason" in existing:
            op.drop_column("volunteer_assignments", "cancellation_reason")
        if "cancelled_by_user_id" in existing:
            for fk_name in fk_cancelled_by:
                op.drop_constraint(
                    fk_name,
                    "volunteer_assignments",
                    type_="foreignkey",
                )
            op.drop_column("volunteer_assignments", "cancelled_by_user_id")
        if "cancelled_at" in existing:
            op.drop_column("volunteer_assignments", "cancelled_at")
        if "collaboration_id" in existing:
            for fk_name in fk_collaboration:
                op.drop_constraint(
                    fk_name,
                    "volunteer_assignments",
                    type_="foreignkey",
                )
            op.drop_column("volunteer_assignments", "collaboration_id")
    else:
        with op.batch_alter_table("volunteer_assignments") as batch_op:
            if "reassignment_reason" in existing:
                batch_op.drop_column("reassignment_reason")
            if "reassigned_from_assignment_id" in existing:
                for fk_name in fk_reassigned_from:
                    batch_op.drop_constraint(fk_name, type_="foreignkey")
                batch_op.drop_column("reassigned_from_assignment_id")
            if "cancellation_reason" in existing:
                batch_op.drop_column("cancellation_reason")
            if "cancelled_by_user_id" in existing:
                for fk_name in fk_cancelled_by:
                    batch_op.drop_constraint(fk_name, type_="foreignkey")
                batch_op.drop_column("cancelled_by_user_id")
            if "cancelled_at" in existing:
                batch_op.drop_column("cancelled_at")
            if "collaboration_id" in existing:
                for fk_name in fk_collaboration:
                    batch_op.drop_constraint(fk_name, type_="foreignkey")
                batch_op.drop_column("collaboration_id")
