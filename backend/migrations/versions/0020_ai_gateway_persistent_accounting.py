"""Unified AI Gateway persistent quota accounting, cooldown, and usage telemetry tables.

Revision ID: 0020_ai_gateway_persistent_accounting
Revises: 0019_need_officer_requests_field_intake
Create Date: 2026-12-09 11:30:00.000000

Purely additive and reversible migration:
1. Creates `ai_quota_counters` for concurrency-safe daily provider/task/model quota tracking.
2. Creates `ai_provider_cooldowns` for cross-worker circuit-breaker and cooldown persistence.
3. Creates `ai_usage_events` for sanitized operational AI telemetry (strictly zero prompts,
   request payloads, beneficiary PII, or API keys).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import context, op

revision: str = "0020_ai_gateway_persistent_accounting"
down_revision: str | Sequence[str] | None = "0019_need_officer_requests_field_intake"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _is_offline_mode() -> bool:
    try:
        return context.is_offline_mode()
    except NameError:
        return False


def _table_exists(table_name: str) -> bool:
    if _is_offline_mode():
        return False
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table_name)


def _table_exists_for_downgrade(table_name: str) -> bool:
    if _is_offline_mode():
        return True
    bind = op.get_bind()
    return sa.inspect(bind).has_table(table_name)


def upgrade() -> None:
    if not _table_exists("ai_quota_counters"):
        op.create_table(
            "ai_quota_counters",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("scope_type", sa.String(length=16), nullable=False),
            sa.Column("scope_key", sa.String(length=160), nullable=False),
            sa.Column("window_date", sa.Date(), nullable=False),
            sa.Column(
                "request_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "success_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "failure_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "rate_limit_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "cooldown_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "fallback_count", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "quota_exhausted_count",
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),
            sa.Column(
                "input_tokens", sa.BigInteger(), nullable=False, server_default="0"
            ),
            sa.Column(
                "output_tokens", sa.BigInteger(), nullable=False, server_default="0"
            ),
            sa.Column(
                "total_latency_ms", sa.Float(), nullable=False, server_default="0"
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "scope_type IN ('provider', 'task', 'model')",
                name="ck_ai_quota_counters_scope_type_valid",
            ),
            sa.CheckConstraint(
                "request_count >= 0 AND success_count >= 0 AND failure_count >= 0 "
                "AND rate_limit_count >= 0 AND cooldown_count >= 0 "
                "AND fallback_count >= 0 AND quota_exhausted_count >= 0",
                name="ck_ai_quota_counters_counts_non_negative",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_quota_counters"),
            sa.UniqueConstraint(
                "scope_type",
                "scope_key",
                "window_date",
                name="uq_ai_quota_counters_scope_window",
            ),
        )
        op.create_index(
            "ix_ai_quota_counters_window_date",
            "ai_quota_counters",
            ["window_date"],
            unique=False,
        )
        op.create_index(
            "ix_ai_quota_counters_scope_lookup",
            "ai_quota_counters",
            ["scope_type", "scope_key", "window_date"],
            unique=False,
        )

    if not _table_exists("ai_provider_cooldowns"):
        op.create_table(
            "ai_provider_cooldowns",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("cooldown_key", sa.String(length=200), nullable=False),
            sa.Column("provider_id", sa.String(length=64), nullable=False),
            sa.Column("model_id", sa.String(length=128), nullable=True),
            sa.Column(
                "state", sa.String(length=16), nullable=False, server_default="closed"
            ),
            sa.Column(
                "consecutive_failures",
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),
            sa.Column("opened_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_reason", sa.String(length=128), nullable=True),
            sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "state IN ('closed', 'open', 'half_open')",
                name="ck_ai_provider_cooldowns_state_valid",
            ),
            sa.CheckConstraint(
                "consecutive_failures >= 0",
                name="ck_ai_provider_cooldowns_consecutive_failures_non_negative",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_provider_cooldowns"),
            sa.UniqueConstraint(
                "cooldown_key", name="uq_ai_provider_cooldowns_cooldown_key"
            ),
        )
        op.create_index(
            "ix_ai_provider_cooldowns_provider_id",
            "ai_provider_cooldowns",
            ["provider_id"],
            unique=False,
        )
        op.create_index(
            "ix_ai_provider_cooldowns_state_opened",
            "ai_provider_cooldowns",
            ["state", "opened_until"],
            unique=False,
        )

    if not _table_exists("ai_usage_events"):
        op.create_table(
            "ai_usage_events",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("request_id", sa.String(length=64), nullable=False),
            sa.Column("task_id", sa.String(length=64), nullable=False),
            sa.Column("provider_id", sa.String(length=64), nullable=True),
            sa.Column("model_id", sa.String(length=128), nullable=True),
            sa.Column("success", sa.Boolean(), nullable=False),
            sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
            sa.Column("input_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "output_tokens", sa.Integer(), nullable=False, server_default="0"
            ),
            sa.Column(
                "rate_limited",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            sa.Column(
                "cooldown_triggered",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            sa.Column(
                "fallback_used",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            sa.Column(
                "quota_exhausted",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false"),
            ),
            sa.Column("error_category", sa.String(length=64), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.CheckConstraint(
                "latency_ms >= 0 AND input_tokens >= 0 AND output_tokens >= 0",
                name="ck_ai_usage_events_metrics_non_negative",
            ),
            sa.PrimaryKeyConstraint("id", name="pk_ai_usage_events"),
        )
        op.create_index(
            "ix_ai_usage_events_created_at",
            "ai_usage_events",
            ["created_at"],
            unique=False,
        )
        op.create_index(
            "ix_ai_usage_events_provider_created",
            "ai_usage_events",
            ["provider_id", "created_at"],
            unique=False,
        )
        op.create_index(
            "ix_ai_usage_events_task_created",
            "ai_usage_events",
            ["task_id", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    if _table_exists_for_downgrade("ai_usage_events"):
        op.drop_index("ix_ai_usage_events_task_created", table_name="ai_usage_events")
        op.drop_index(
            "ix_ai_usage_events_provider_created", table_name="ai_usage_events"
        )
        op.drop_index("ix_ai_usage_events_created_at", table_name="ai_usage_events")
        op.drop_table("ai_usage_events")

    if _table_exists_for_downgrade("ai_provider_cooldowns"):
        op.drop_index(
            "ix_ai_provider_cooldowns_state_opened", table_name="ai_provider_cooldowns"
        )
        op.drop_index(
            "ix_ai_provider_cooldowns_provider_id", table_name="ai_provider_cooldowns"
        )
        op.drop_table("ai_provider_cooldowns")

    if _table_exists_for_downgrade("ai_quota_counters"):
        op.drop_index(
            "ix_ai_quota_counters_scope_lookup", table_name="ai_quota_counters"
        )
        op.drop_index(
            "ix_ai_quota_counters_window_date", table_name="ai_quota_counters"
        )
        op.drop_table("ai_quota_counters")
