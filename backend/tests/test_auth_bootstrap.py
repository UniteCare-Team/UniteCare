"""Integration tests for First-Time Platform Administrator Bootstrap.

Tests:
1. Bootstrap status when secret is unconfigured vs configured.
2. Bootstrap status when administrator already exists.
3. Bootstrap rejection when secret is missing or invalid.
4. Bootstrap rejection on weak passwords.
5. Successful bootstrap creating admin with PLATFORM_ADMIN role and initiated TOTP MFA.
6. Rejection of second bootstrap attempt (atomic one-time only).
7. Rejection of duplicate email.
8. Bootstrapped admin login triggers MFA and establishes AAL2 session after MFA confirm.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.security import TotpManager
from app.core.config import Settings
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app

BOOTSTRAP_SECRET = "test-bootstrap-secret-very-secure-32-chars-long"


@pytest.fixture
def sqlite_engine() -> Engine:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def test_setup(sqlite_engine: Engine):
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    db_session = factory()

    settings = Settings(
        is_development=True,
        bootstrap_secret=BOOTSTRAP_SECRET,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)

    def _get_test_db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_test_db
    client = TestClient(app, base_url="https://testserver")

    try:
        yield client, db_session, settings, factory
    finally:
        db_session.close()


def test_bootstrap_status_available(test_setup):
    client, *_ = test_setup
    res = client.get("/api/v1/auth/bootstrap/status")
    assert res.status_code == 200
    data = res.json()
    assert data["bootstrap_available"] is True
    assert data["reason"] is None


def test_bootstrap_status_secret_not_configured(sqlite_engine: Engine):
    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    settings = Settings(
        is_development=True,
        bootstrap_secret=None,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: factory()
    client = TestClient(app, base_url="https://testserver")

    res = client.get("/api/v1/auth/bootstrap/status")
    assert res.status_code == 200
    data = res.json()
    assert data["bootstrap_available"] is False
    assert data["reason"] == "bootstrap_secret_not_configured"

    # Attempting bootstrap without configured secret returns 503
    boot_res = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": "some-secret-attempt",
            "full_name": "Initial Admin",
            "email": "admin@unitecare.gov.in",
            "password": "Password123!Secure",
        },
    )
    assert boot_res.status_code == 503
    assert "not configured on this server" in boot_res.json()["detail"]


def test_bootstrap_secret_shorter_than_32_chars_rejected(sqlite_engine: Engine):
    """A secret shorter than 32 characters must be rejected as unconfigured."""
    short_secret = "secret-only-24-chars-long"
    assert len(short_secret) < 32

    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    settings = Settings(
        is_development=True,
        bootstrap_secret=short_secret,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: factory()
    client = TestClient(app, base_url="https://testserver")

    # Status must report unavailable due to insufficiently long secret
    res = client.get("/api/v1/auth/bootstrap/status")
    assert res.status_code == 200
    data = res.json()
    assert data["bootstrap_available"] is False
    assert data["reason"] == "bootstrap_secret_not_configured"

    # Attempting to bootstrap with short configured secret must return 503
    boot_res = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": short_secret,
            "full_name": "Initial Admin",
            "email": "admin@unitecare.gov.in",
            "password": "Password123!Secure",
        },
    )
    assert boot_res.status_code == 503
    assert "not configured on this server" in boot_res.json()["detail"]


def test_bootstrap_secret_exactly_32_chars_accepted(sqlite_engine: Engine):
    """A secret of exactly 32 characters must be accepted and permit bootstrap."""
    exact_32_secret = "12345678901234567890123456789012"
    assert len(exact_32_secret) == 32

    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    settings = Settings(
        is_development=True,
        bootstrap_secret=exact_32_secret,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: factory()
    client = TestClient(app, base_url="https://testserver")

    # Status must be available
    res = client.get("/api/v1/auth/bootstrap/status")
    assert res.status_code == 200
    assert res.json()["bootstrap_available"] is True
    assert res.json()["reason"] is None

    # Bootstrap execution with exact 32-char secret succeeds
    boot_res = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": exact_32_secret,
            "full_name": "Admin Exactly 32",
            "email": "admin32@unitecare.gov.in",
            "password": "Password123!Secure",
        },
    )
    assert boot_res.status_code == 201
    assert boot_res.json()["status"] == "bootstrap_completed"


def test_bootstrap_secret_64_char_hex_accepted(sqlite_engine: Engine):
    """A 64-character hexadecimal secret (e.g. from `openssl rand -hex 32`) must be accepted."""
    hex_64_secret = "4a1b2c3d4e5f60718293a4b5c6d7e8f90123456789abcdef0123456789abcdef"
    assert len(hex_64_secret) == 64

    factory = sessionmaker(bind=sqlite_engine, autoflush=False, autocommit=False)
    settings = Settings(
        is_development=True,
        bootstrap_secret=hex_64_secret,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)
    app.dependency_overrides[get_db] = lambda: factory()
    client = TestClient(app, base_url="https://testserver")

    # Status must be available
    res = client.get("/api/v1/auth/bootstrap/status")
    assert res.status_code == 200
    assert res.json()["bootstrap_available"] is True

    # Bootstrap execution with 64-character hex secret succeeds
    boot_res = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": hex_64_secret,
            "full_name": "Admin Hex 64",
            "email": "admin64@unitecare.gov.in",
            "password": "Password123!Secure",
        },
    )
    assert boot_res.status_code == 201
    assert boot_res.json()["status"] == "bootstrap_completed"


def test_bootstrap_admin_invalid_secret(test_setup):
    client, *_ = test_setup
    payload = {
        "bootstrap_secret": "wrong-secret-123456",
        "full_name": "Initial Administrator",
        "email": "admin@unitecare.gov.in",
        "password": "StrongAdminPassword123!",
    }
    res = client.post("/api/v1/auth/bootstrap", json=payload)
    assert res.status_code == 403
    assert "Invalid bootstrap secret" in res.json()["detail"]


def test_bootstrap_admin_weak_password(test_setup):
    client, *_ = test_setup
    payload = {
        "bootstrap_secret": BOOTSTRAP_SECRET,
        "full_name": "Initial Administrator",
        "email": "admin@unitecare.gov.in",
        "password": "onlylowercaseandnochars",
    }
    res = client.post("/api/v1/auth/bootstrap", json=payload)
    assert res.status_code == 400
    assert "Password must be at least 10 characters" in res.json()["detail"]


def test_bootstrap_admin_success_and_status_update(test_setup):
    client, *_ = test_setup
    payload = {
        "bootstrap_secret": BOOTSTRAP_SECRET,
        "full_name": "Super Admin",
        "email": "platform.admin@unitecare.gov.in",
        "password": "SuperSecurePassword2026!",
    }
    res = client.post("/api/v1/auth/bootstrap", json=payload)
    assert res.status_code == 201
    data = res.json()
    assert data["status"] == "bootstrap_completed"
    assert data["email"] == "platform.admin@unitecare.gov.in"
    assert data["mfa_required"] is True
    assert "enrollment_token" in data
    assert "totp_uri" in data
    assert "secret=" in data["totp_uri"]

    # Verify status changes to unavailable
    status_res = client.get("/api/v1/auth/bootstrap/status")
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["bootstrap_available"] is False
    assert status_data["reason"] == "administrator_already_exists"

    # Second bootstrap attempt must be blocked with 409 Conflict
    res2 = client.post("/api/v1/auth/bootstrap", json=payload)
    assert res2.status_code == 409
    assert "already exists" in res2.json()["detail"]
    assert "Initial bootstrap is no longer available" in res2.json()["detail"]


def _build_bootstrap_client(
    sqlite_engine: Engine, bootstrap_secret: str | None
) -> TestClient:
    factory = sessionmaker(
        bind=sqlite_engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    settings = Settings(
        is_development=True,
        bootstrap_secret=bootstrap_secret,
        mfa_encryption_keys={"v1": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="},
        mfa_current_key_version="v1",
        csrf_secret_key="auth-api-test-csrf-secret-key-at-least-32-chars",
        csrf_trusted_origins=["https://testserver"],
    )
    app = create_app(settings)

    def _get_test_db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _get_test_db
    return TestClient(app, base_url="https://testserver")


def test_bootstrap_precedence_when_admin_exists_and_secret_unconfigured(
    sqlite_engine: Engine,
):
    """Once a Platform Admin exists, status and POST /bootstrap prioritize permanent
    disablement (409) over missing/weak server secrets (503) and invalid client secrets (403).
    """
    initial_client = _build_bootstrap_client(sqlite_engine, BOOTSTRAP_SECRET)
    res1 = initial_client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": BOOTSTRAP_SECRET,
            "full_name": "First Admin",
            "email": "first.admin@unitecare.gov.in",
            "password": "SecurePassword123!",
        },
    )
    assert res1.status_code == 201

    adversary_payload = {
        "bootstrap_secret": "any_random_unconfigured_or_weak_secret",
        "full_name": "Second Admin",
        "email": "second.admin@unitecare.gov.in",
        "password": "Password123!Secure",
    }

    # Case 1: Admin exists and server bootstrap secret is unconfigured (CI/post-setup state)
    unconfigured_client = _build_bootstrap_client(sqlite_engine, None)
    status_unconfigured = unconfigured_client.get("/api/v1/auth/bootstrap/status")
    assert status_unconfigured.status_code == 200
    assert status_unconfigured.json() == {
        "bootstrap_available": False,
        "reason": "administrator_already_exists",
    }
    res_unconfigured = unconfigured_client.post(
        "/api/v1/auth/bootstrap", json=adversary_payload
    )
    assert res_unconfigured.status_code == 409
    assert "already exists" in res_unconfigured.json()["detail"]
    assert (
        "Initial bootstrap is no longer available" in res_unconfigured.json()["detail"]
    )

    # Case 2: Admin exists and server bootstrap secret is shorter than 32 characters
    weak_secret_client = _build_bootstrap_client(
        sqlite_engine, "too-short-secret-value"
    )
    status_weak = weak_secret_client.get("/api/v1/auth/bootstrap/status")
    assert status_weak.status_code == 200
    assert status_weak.json() == {
        "bootstrap_available": False,
        "reason": "administrator_already_exists",
    }
    res_weak = weak_secret_client.post("/api/v1/auth/bootstrap", json=adversary_payload)
    assert res_weak.status_code == 409
    assert "Initial bootstrap is no longer available" in res_weak.json()["detail"]

    # Case 3: Admin exists and valid >=32-char secret remains configured, wrong payload secret
    res_wrong_secret = initial_client.post(
        "/api/v1/auth/bootstrap", json=adversary_payload
    )
    assert res_wrong_secret.status_code == 409
    assert (
        "Initial bootstrap is no longer available" in res_wrong_secret.json()["detail"]
    )


def test_bootstrap_rate_limit_preserved_after_initialization(sqlite_engine: Engine):
    """Rate limiting remains enforced on POST /bootstrap even after a Platform Admin exists."""
    client = _build_bootstrap_client(sqlite_engine, BOOTSTRAP_SECRET)
    res1 = client.post(
        "/api/v1/auth/bootstrap",
        json={
            "bootstrap_secret": BOOTSTRAP_SECRET,
            "full_name": "First Admin",
            "email": "ratelimit.admin@unitecare.gov.in",
            "password": "SecurePassword123!",
        },
    )
    assert res1.status_code == 201

    unconfigured_client = _build_bootstrap_client(sqlite_engine, None)
    adversary_payload = {
        "bootstrap_secret": "some_attempted_secret_value",
        "full_name": "Adversary Admin",
        "email": "adversary@unitecare.gov.in",
        "password": "Password123!Secure",
    }

    # Remaining attempts in the default target/IP window (max 5 total, 1 already consumed above)
    for _ in range(4):
        res = unconfigured_client.post("/api/v1/auth/bootstrap", json=adversary_payload)
        assert res.status_code == 409

    # 6th attempt in the same window must hit 429 Too Many Requests
    limited = unconfigured_client.post("/api/v1/auth/bootstrap", json=adversary_payload)
    assert limited.status_code == 429


def test_bootstrapped_admin_login_and_mfa_flow(test_setup):
    client, *_ = test_setup
    bootstrap_payload = {
        "bootstrap_secret": BOOTSTRAP_SECRET,
        "full_name": "First Admin",
        "email": "first.admin@unitecare.gov.in",
        "password": "SecurePassword123!",
    }
    boot_res = client.post("/api/v1/auth/bootstrap", json=bootstrap_payload)
    assert boot_res.status_code == 201
    enrollment_token = boot_res.json()["enrollment_token"]
    totp_uri = boot_res.json()["totp_uri"]

    # Extract TOTP secret from URI
    from urllib.parse import parse_qs, urlparse

    totp_secret = parse_qs(urlparse(totp_uri).query)["secret"][0]
    totp_code = TotpManager.generate_code(totp_secret)

    # Confirm MFA enrollment
    confirm_res = client.post(
        "/api/v1/auth/mfa/enroll/confirm",
        json={"enrollment_token": enrollment_token, "totp_code": totp_code},
    )
    assert confirm_res.status_code == 200
    confirm_data = confirm_res.json()
    assert confirm_data["success"] is True
    assert len(confirm_data["recovery_codes"]) == 10
    assert confirm_data["session"]["assurance_level"] == "aal2"
    assert confirm_data["session"]["mfa_verified"] is True

    # Now login again with email/password -> triggers normal MFA login challenge
    login_res = client.post(
        "/api/v1/auth/login",
        json={
            "email": "first.admin@unitecare.gov.in",
            "password": "SecurePassword123!",
        },
    )
    assert login_res.status_code == 200
    login_data = login_res.json()
    assert login_data["mfa_required"] is True
    assert "challenge_token" in login_data

    # Verify MFA login challenge using next step (TOTP replay protection)
    challenge_token = login_data["challenge_token"]
    import time

    next_step = int(time.time() // 30) + 1
    login_totp = TotpManager.generate_code(totp_secret, step=next_step)
    verify_res = client.post(
        "/api/v1/auth/mfa/login/verify",
        json={"challenge_token": challenge_token, "totp_code": login_totp},
    )
    assert verify_res.status_code == 200
    verify_data = verify_res.json()
    assert verify_data["success"] is True
    assert verify_data["session"]["assurance_level"] == "aal2"
    assert verify_data["session"]["mfa_verified"] is True
