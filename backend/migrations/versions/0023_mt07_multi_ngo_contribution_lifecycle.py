"""MT-07 Increment 1: Multi-NGO Contribution Cancellation & Audit Lifecycle.

Revision ID: 0023_mt07_multi_ngo_contribution_lifecycle
Revises: 0022_ai_cluster_context_verification
Create Date: 2026-12-10 13:45:00.000000

Additive and reversible migration extending `need_collaborations` with:
- `cancelled` status support in `need_collaborations_status_valid`
- `cancelled_at`, `cancelled_by_user_id`, and `cancellation_reason` metadata
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0023_mt07_multi_ngo_contribution_lifecycle"
down_revision: str | Sequence[str] | None = "0022_ai_cluster_context_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_STATUS_CHECK = "status IN ('requested', 'accepted', 'in_progress', 'completed', 'declined', 'withdrawn')"
_NEW_STATUS_CHECK = "status IN ('requested', 'accepted', 'in_progress', 'completed', 'declined', 'withdrawn', 'cancelled')"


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
    existing = _existing_columns("need_collaborations")
    is_pg = _is_postgresql()

    if is_pg:
        if "cancelled_at" not in existing:
            op.add_column(
                "need_collaborations",
                sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
            )
        if "cancelled_by_user_id" not in existing:
            op.add_column(
                "need_collaborations",
                sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True),
            )
            op.create_foreign_key(
                "fk_need_collaborations_cancelled_by_user_id",
                "need_collaborations",
                "users",
                ["cancelled_by_user_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "cancellation_reason" not in existing:
            op.add_column(
                "need_collaborations",
                sa.Column("cancellation_reason", sa.Text(), nullable=True),
            )
        op.drop_constraint(
            "need_collaborations_status_valid",
            "need_collaborations",
            type_="check",
        )
        op.create_check_constraint(
            "need_collaborations_status_valid",
            "need_collaborations",
            _NEW_STATUS_CHECK,
        )
    else:
        with op.batch_alter_table("need_collaborations") as batch_op:
            if "cancelled_at" not in existing:
                batch_op.add_column(
                    sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True)
                )
            if "cancelled_by_user_id" not in existing:
                batch_op.add_column(
                    sa.Column("cancelled_by_user_id", sa.Uuid(), nullable=True)
                )
                batch_op.create_foreign_key(
                    "fk_need_collaborations_cancelled_by_user_id",
                    "users",
                    ["cancelled_by_user_id"],
                    ["id"],
                    ondelete="SET NULL",
                )
            if "cancellation_reason" not in existing:
                batch_op.add_column(
                    sa.Column("cancellation_reason", sa.Text(), nullable=True)
                )
            batch_op.drop_constraint("need_collaborations_status_valid", type_="check")
            batch_op.create_check_constraint(
                "need_collaborations_status_valid", _NEW_STATUS_CHECK
            )


def downgrade() -> None:
    existing = _existing_columns("need_collaborations")
    is_pg = _is_postgresql()
    fk_cancelled_by = _foreign_key_names_for_column(
        "need_collaborations",
        "cancelled_by_user_id",
        "fk_need_collaborations_cancelled_by_user_id",
    )

    if not _is_offline_mode():
        op.execute(
            "UPDATE need_collaborations SET status = 'withdrawn' WHERE status = 'cancelled'"
        )

    if is_pg:
        op.drop_constraint(
            "need_collaborations_status_valid",
            "need_collaborations",
            type_="check",
        )
        op.create_check_constraint(
            "need_collaborations_status_valid",
            "need_collaborations",
            _OLD_STATUS_CHECK,
        )
        if "cancellation_reason" in existing:
            op.drop_column("need_collaborations", "cancellation_reason")
        if "cancelled_by_user_id" in existing:
            for fk_name in fk_cancelled_by:
                op.drop_constraint(
                    fk_name,
                    "need_collaborations",
                    type_="foreignkey",
                )
            op.drop_column("need_collaborations", "cancelled_by_user_id")
        if "cancelled_at" in existing:
            op.drop_column("need_collaborations", "cancelled_at")
    else:
        with op.batch_alter_table("need_collaborations") as batch_op:
            batch_op.drop_constraint("need_collaborations_status_valid", type_="check")
            batch_op.create_check_constraint(
                "need_collaborations_status_valid", _OLD_STATUS_CHECK
            )
            if "cancellation_reason" in existing:
                batch_op.drop_column("cancellation_reason")
            if "cancelled_by_user_id" in existing:
                for fk_name in fk_cancelled_by:
                    batch_op.drop_constraint(fk_name, type_="foreignkey")
                batch_op.drop_column("cancelled_by_user_id")
            if "cancelled_at" in existing:
                batch_op.drop_column("cancelled_at")
