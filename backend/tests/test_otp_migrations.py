"""Alembic migration and database schema tests for WP5-C Mobile OTP Authentication."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from app.core.config import Settings

BACKEND_DIR = Path(__file__).resolve().parent.parent
ALEMBIC_INI_PATH = BACKEND_DIR / "alembic.ini"
OTP_TABLE = "otp_challenges"


def _build_alembic_config() -> Config:
    """Create an Alembic Config pointing to backend/alembic.ini."""
    cfg = Config(str(ALEMBIC_INI_PATH))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return cfg


def test_alembic_revision_chain_wp5_c_ancestry() -> None:
    """Verify that WP5-C migration revision descends directly from WP5-A."""
    cfg = _build_alembic_config()
    script = ScriptDirectory.from_config(cfg)
    rev_0003 = script.get_revision("0003_wp5_c_otp_challenges")
    assert rev_0003 is not None
    assert rev_0003.down_revision == "0002_wp5_a_identity_core"


def test_alembic_revision_chain_has_merged_auth_head() -> None:
    """Verify the merged head retains the WP5-C branch joined by WP5-D."""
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

    rev_0005 = script.get_revision("0005_wp5_d_sessions")
    assert rev_0005 is not None
    assert rev_0005.down_revision == "0004_wp5_bc_auth_merge"

    rev_0004 = script.get_revision("0004_wp5_bc_auth_merge")
    assert rev_0004 is not None
    assert set(rev_0004.down_revision) == {
        "0003_wp5_b_password_credentials",
        "0003_wp5_c_otp_challenges",
    }


def test_alembic_offline_sql_generation_wp5_c(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Alembic generates deterministic PostgreSQL DDL for WP5-C upgrade and downgrade."""
    test_settings = Settings(
        database_url="postgresql+psycopg://placeholder:placeholder@localhost:5433/placeholder"
    )
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)

    cfg = _build_alembic_config()
    command.upgrade(cfg, "0002_wp5_a_identity_core:0003_wp5_c_otp_challenges", sql=True)
    up_sql = capsys.readouterr().out

    assert "CREATE TABLE otp_challenges" in up_sql
    assert "ix_otp_challenges_phone_status" in up_sql
    assert "ix_otp_challenges_expires_at" in up_sql

    command.downgrade(
        cfg, "0003_wp5_c_otp_challenges:0002_wp5_a_identity_core", sql=True
    )
    down_sql = capsys.readouterr().out
    assert "DROP TABLE otp_challenges" in down_sql


def test_alembic_isolated_sqlite_migration_execution(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Execute real Alembic upgrade/downgrade for WP5-C against an isolated temporary DB."""
    db_file = tmp_path / "alembic_otp_test.sqlite3"
    sqlite_url = f"sqlite+pysqlite:///{db_file}"

    test_settings = Settings(database_url=sqlite_url)
    monkeypatch.setattr("app.core.config.get_settings", lambda: test_settings)
    monkeypatch.setattr(
        "app.database.engine.normalize_database_url",
        lambda raw_url: str(raw_url),
    )

    cfg = _build_alembic_config()
    # Upgrade to head (includes 0001, 0002, 0003)
    command.upgrade(cfg, "head")

    engine = create_engine(sqlite_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        assert OTP_TABLE in tables

        columns = {c["name"] for c in inspector.get_columns(OTP_TABLE)}
        expected_columns = {
            "id",
            "phone",
            "user_id",
            "identifier_id",
            "purpose",
            "otp_digest",
            "salt",
            "status",
            "delivery_status",
            "attempts_count",
            "max_attempts",
            "resend_cooldown_until",
            "expires_at",
            "verified_at",
            "consumed_at",
            "locked_at",
            "superseded_at",
            "sent_at",
            "request_source_fingerprint",
            "created_at",
            "updated_at",
        }
        assert expected_columns <= columns

        # Downgrade back to WP5-A and verify otp_challenges is removed
        command.downgrade(cfg, "0002_wp5_a_identity_core")
        inspector_after = inspect(engine)
        tables_after = set(inspector_after.get_table_names())
        assert OTP_TABLE not in tables_after
        assert "users" in tables_after
    finally:
        engine.dispose()
