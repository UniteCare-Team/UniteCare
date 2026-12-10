"""Alembic migration and database schema tests for WP5-A identity tables."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from app.core.config import Settings
from app.core.logging import configure_logging
from tests.test_database_integration import get_test_database_url

BACKEND_DIR = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
IDENTITY_TABLES = {"users", "user_identifiers", "user_role_grants"}

DEPENDENT_WP6_TABLES = [
    # WP7 Needs Officer Workspace tables (drop dependent rows first)
    "needs_officer_audit_logs",
    "need_collaboration_requests",
    "need_approval_records",
    "need_source_submissions",
    "assessment_group_submissions",
    "assessment_groups",
    "field_submission_attachments",
    "field_submissions",
    "ngo_need_approval_policies",
    # WP7 Needs tables (drop dependent collaboration rows before their parent needs)
    "need_collaborations",
    "community_needs",
    # WP6-D lifecycle tables
    "lifecycle_outbox_messages",
    "lifecycle_audit_events",
    "lifecycle_reminder_logs",
    "lifecycle_closure_assessments",
    "lifecycle_reactivation_requests",
    "lifecycle_standby_records",
    "lifecycle_activity_events",
    "lifecycle_entity_states",
    "branch_closure_readiness_checks",
    "organization_standby_periods",
    "organization_activity_logs",
    # WP6-C governance tables
    "organization_membership_requests",
    "organization_outbox_events",
    "organization_governance_history",
    "organization_governance_policies",
    "governance_approvals",
    "ownership_transfer_requests",
    "organization_admin_invitations",
    "organization_owners",
    # WP6-B onboarding tables
    "duplicate_organization_candidates",
    "application_correction_requests",
    "organization_verification_reviews",
    "organization_documents",
    "application_revisions",
    "organization_applications",
    "applicant_email_verifications",
    # WP6-A organization tables
    "organization_branches",
    "organizations",
]


def _cleanup_dependent_wp6_tables(engine: Engine) -> None:
    """Drop post-baseline tables in reverse dependency order before migration tests."""
    with engine.begin() as conn:
        for table in DEPENDENT_WP6_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {table} CASCADE"))
        conn.execute(
            text("ALTER TABLE IF EXISTS users DROP COLUMN IF EXISTS full_name")
        )

        # Reset any unknown revision stamped by another worktree on a shared test DB.
        has_alembic = conn.execute(
            text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
                "WHERE table_name = 'alembic_version')"
            )
        ).scalar()
        if has_alembic:
            conn.execute(
                text("UPDATE alembic_version SET version_num = '0005_wp5_d_sessions'")
            )


@pytest.fixture(autouse=True)
def reset_logging_after_test():
    """Ensure centralized logging handlers are preserved after Alembic commands."""
    yield
    configure_logging()


def _build_alembic_config() -> Config:
    """Create an Alembic Config pointing to backend/alembic.ini."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


def test_alembic_revision_chain_is_linear_and_clean() -> None:
    """Verify the Alembic migration graph has a single head descending from 0001."""
    cfg = _build_alembic_config()
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0025_mt07_assistance_delivery_and_impact"]

    rev_0025 = script.get_revision("0025_mt07_assistance_delivery_and_impact")
    assert rev_0025 is not None
    assert rev_0025.down_revision == "0024_mt07_volunteer_assignment_coordination"

    rev_0024 = script.get_revision("0024_mt07_volunteer_assignment_coordination")
    assert rev_0024 is not None
    assert rev_0024.down_revision == "0023_mt07_multi_ngo_contribution_lifecycle"

    rev_0023 = script.get_revision("0023_mt07_multi_ngo_contribution_lifecycle")
    assert rev_0023 is not None
    assert rev_0023.down_revision == "0022_ai_cluster_context_verification"

    rev_0022 = script.get_revision("0022_ai_cluster_context_verification")
    assert rev_0022 is not None
    assert rev_0022.down_revision == "0021_ai_matching_context_verification"

    rev_0021 = script.get_revision("0021_ai_matching_context_verification")
    assert rev_0021 is not None
    assert rev_0021.down_revision == "0020_ai_gateway_persistent_accounting"

    rev_0020 = script.get_revision("0020_ai_gateway_persistent_accounting")
    assert rev_0020 is not None
    assert rev_0020.down_revision == "0019_need_officer_requests_field_intake"

    rev_0019 = script.get_revision("0019_need_officer_requests_field_intake")
    assert rev_0019 is not None
    assert rev_0019.down_revision == "0018_reporter_distribution_verification_pool"

    rev_0018 = script.get_revision("0018_reporter_distribution_verification_pool")
    assert rev_0018 is not None
    assert rev_0018.down_revision == "0017_mobile_profile_assignments_and_gps"

    rev_0017 = script.get_revision("0017_mobile_profile_assignments_and_gps")
    assert rev_0017 is not None
    assert rev_0017.down_revision == "0016_unified_similarity_and_intake"

    rev_0016 = script.get_revision("0016_unified_similarity_and_intake")
    assert rev_0016 is not None
    assert rev_0016.down_revision == "0015_needs_officer_workspace_upgrade"

    rev_0015 = script.get_revision("0015_needs_officer_workspace_upgrade")
    assert rev_0015 is not None
    assert rev_0015.down_revision == "0014_volunteer_onboarding_applications"

    rev_0014 = script.get_revision("0014_volunteer_onboarding_applications")
    assert rev_0014 is not None
    assert rev_0014.down_revision == "0013_mobile_otp_members_kyc_and_idempotency"

    rev_0013 = script.get_revision("0013_mobile_otp_members_kyc_and_idempotency")
    assert rev_0013 is not None
    assert rev_0013.down_revision == "0012_wp7_needs_officer_workspace"

    rev_0012 = script.get_revision("0012_wp7_needs_officer_workspace")
    assert rev_0012 is not None
    assert rev_0012.down_revision == "0011_needs_and_collaboration"

    rev_0011 = script.get_revision("0011_needs_and_collaboration")
    assert rev_0011 is not None
    assert rev_0011.down_revision == "0010_unified_ngo_registration_and_membership"

    rev_0010 = script.get_revision("0010_unified_ngo_registration_and_membership")
    assert rev_0010 is not None
    assert rev_0010.down_revision == "0009_wp6_d_lifecycle_persistence"

    rev_0009 = script.get_revision("0009_wp6_d_lifecycle_persistence")
    assert rev_0009 is not None
    assert rev_0009.down_revision == "0008_wp6_c_governance_and_invitations"

    rev_0008 = script.get_revision("0008_wp6_c_governance_and_invitations")
    assert rev_0008 is not None
    assert rev_0008.down_revision == "0007_wp6_b_onboarding"

    rev_0007b = script.get_revision("0007_wp6_b_onboarding")
    assert rev_0007b is not None
    assert rev_0007b.down_revision == "0007_wp6_a_hq_hardening"

    rev_0007 = script.get_revision("0007_wp6_a_hq_hardening")
    assert rev_0007 is not None
    assert rev_0007.down_revision == "0006_wp6_a_organization_core"

    rev_0006 = script.get_revision("0006_wp6_a_organization_core")
    assert rev_0006 is not None
    assert rev_0006.down_revision == "0005_wp5_d_sessions"

    rev_0002 = script.get_revision("0002_wp5_a_identity_core")
    assert rev_0002 is not None
    assert rev_0002.down_revision == "0001_initial_baseline"


def test_alembic_offline_sql_upgrade_and_downgrade(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Alembic generates deterministic PostgreSQL DDL for upgrade and downgrade."""
    test_settings = Settings(
        database_url="postgresql+psycopg://placeholder:placeholder@localhost:5433/placeholder"
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    cfg = _build_alembic_config()
    command.upgrade(cfg, "head", sql=True)
    up_sql = capsys.readouterr().out

    for table in IDENTITY_TABLES:
        assert f"CREATE TABLE {table}" in up_sql
    assert "ix_user_identifiers_primary" in up_sql
    assert "ix_user_role_grants_unique_active" in up_sql

    command.downgrade(cfg, "0002_wp5_a_identity_core:0001_initial_baseline", sql=True)
    down_sql = capsys.readouterr().out

    for table in IDENTITY_TABLES:
        assert f"DROP TABLE {table}" in down_sql


def test_alembic_upgrade_and_downgrade_execution_isolated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Execute real Alembic upgrade/downgrade against an isolated temporary DB."""
    db_file = tmp_path / "alembic_test.sqlite3"
    sqlite_url = f"sqlite+pysqlite:///{db_file}"

    test_settings = Settings(database_url=sqlite_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr(
        "app.database.engine.normalize_database_url",
        lambda raw_url: str(raw_url),
    )

    cfg = _build_alembic_config()
    command.upgrade(cfg, "head")

    engine = create_engine(sqlite_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert IDENTITY_TABLES.issubset(tables)
        assert "alembic_version" in tables

        user_cols = {c["name"] for c in inspector.get_columns("users")}
        assert {
            "id",
            "status",
            "status_changed_at",
            "status_reason",
            "created_at",
            "updated_at",
        } <= user_cols

        ident_cols = {c["name"] for c in inspector.get_columns("user_identifiers")}
        assert {
            "id",
            "user_id",
            "identifier_type",
            "normalized_value",
            "is_verified",
            "verified_at",
            "is_primary",
        } <= ident_cols

        grant_cols = {c["name"] for c in inspector.get_columns("user_role_grants")}
        assert {
            "id",
            "user_id",
            "role_code",
            "scope_type",
            "scope_id",
            "jurisdiction_code",
            "scope_key",
            "revoked_at",
        } <= grant_cols

        # Downgrade back to baseline and verify identity tables are removed cleanly
        command.downgrade(cfg, "0001_initial_baseline")
        inspector_after = inspect(engine)
        tables_after = set(inspector_after.get_table_names())
        assert IDENTITY_TABLES.isdisjoint(tables_after)
    finally:
        engine.dispose()


def test_postgresql_live_migration_if_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Apply and rollback WP5-A migration on isolated TEST_DATABASE_URL if set."""
    test_url = get_test_database_url()
    if test_url is None:
        pytest.skip(
            "PostgreSQL migration test skipped: TEST_DATABASE_URL is not configured."
        )

    test_settings = Settings(database_url=test_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    # Clean up post-baseline tables before testing the full migration rollback.
    engine = create_engine(test_url)
    try:
        _cleanup_dependent_wp6_tables(engine)
    finally:
        engine.dispose()

    cfg = _build_alembic_config()
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0001_initial_baseline")
    command.upgrade(cfg, "head")
