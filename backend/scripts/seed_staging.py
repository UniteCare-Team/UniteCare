"""Staging and test environment database seeding script for UniteCare.

Seeds the dedicated Platform Administrator account with active TOTP MFA credentials,
ensures compliance document storage directories exist, and verifies database connectivity.

Portable across local environments, GitHub Actions CI runners, and managed servers.
"""

import json
import logging
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.auth import (
    MfaRepository,
    MfaRequired,
    MfaService,
    PasswordCredentialRepository,
    PasswordHasher,
    TotpManager,
)
from app.core.config import get_settings
from app.database.engine import check_database_connection
from app.database.session import get_session_factory
from app.identity import IdentifierType, IdentityService, RoleCode, ScopeType

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("unitecare.seed_staging")

DEFAULT_STATE_DIR = Path(
    os.getenv(
        "UNITECARE_STATE_DIR",
        os.path.join(
            os.getenv("RUNNER_TEMP", str(Path.home() / ".cache")), "unitecare"
        ),
    )
)

ADMIN_EMAIL = os.getenv(
    "ADMIN_EMAIL",
    os.getenv("STAGING_ADMIN_EMAIL", "platform.admin@unitecare.gov.in"),
)
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", os.getenv("STAGING_ADMIN_PASSWORD"))

TOTP_SECRET_FILE = Path(
    os.getenv(
        "ADMIN_TOTP_FILE",
        os.getenv(
            "STAGING_ADMIN_TOTP_FILE",
            str(DEFAULT_STATE_DIR / "staging_admin_totp.json"),
        ),
    )
)
STORAGE_DIR = Path(
    os.getenv(
        "STORAGE_ROOT_DIR",
        os.getenv(
            "UNITECARE_DOCUMENT_STORAGE_DIR",
            str(DEFAULT_STATE_DIR / "staging_storage"),
        ),
    )
)


def seed_staging() -> dict[str, str]:
    """Execute idempotent seed operations."""
    check_database_connection()
    logger.info("Database connectivity verified.")

    # 1. Ensure storage directory exists with private permissions
    STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STORAGE_DIR, 0o700)
    logger.info("Private document storage verified at: %s", STORAGE_DIR)

    # 2. Check / Seed Platform Admin
    settings = get_settings()
    factory = get_session_factory()
    totp_secret: str | None = None

    with factory() as session:
        id_svc = IdentityService(session)
        admin_tuple = id_svc.find_user_by_identifier(IdentifierType.EMAIL, ADMIN_EMAIL)
        admin = admin_tuple[0] if admin_tuple else None
        mfa_repo = MfaRepository(session)
        pass_repo = PasswordCredentialRepository(session)
        hasher = PasswordHasher()
        mfa_svc = MfaService(
            session=session,
            identity_service=id_svc,
            mfa_repo=mfa_repo,
            password_repo=pass_repo,
            password_hasher=hasher,
            settings=settings,
        )

        if admin is None:
            if not ADMIN_PASSWORD or len(ADMIN_PASSWORD) < 12:
                raise ValueError(
                    "ADMIN_PASSWORD or STAGING_ADMIN_PASSWORD must be provided "
                    "via environment variable with at least 12 characters to seed a new administrator."
                )

            admin, ident = id_svc.create_user_with_identifier(
                IdentifierType.EMAIL,
                ADMIN_EMAIL,
                is_verified=True,
            )
            id_svc.grant_role(
                user_id=admin.id,
                role_code=RoleCode.PLATFORM_ADMIN,
                scope_type=ScopeType.PLATFORM,
            )
            pass_repo.create_password_credential(
                user_id=admin.id,
                password_hash=hasher.hash(ADMIN_PASSWORD),
            )
            logger.info("Provisioned user account and credentials for %s", ADMIN_EMAIL)

            initiated = mfa_svc.initiate_mfa_enrollment(
                MfaRequired(user_id=admin.id, verified_identifier_id=ident.id)
            )
            totp_secret = parse_qs(urlparse(initiated.totp_uri).query)["secret"][0]
            code = TotpManager.generate_code(totp_secret)
            mfa_svc.confirm_mfa_enrollment(initiated.raw_token, code)
            session.commit()
            logger.info("Enrolled TOTP MFA factor for %s", ADMIN_EMAIL)
        else:
            logger.info("Platform Admin already exists: %s", admin.id)
            active_cred = mfa_repo.get_active_mfa_credential(admin.id)
            if active_cred is None:
                ident = id_svc.find_user_identifiers(admin.id)[0]
                initiated = mfa_svc.initiate_mfa_enrollment(
                    MfaRequired(user_id=admin.id, verified_identifier_id=ident.id)
                )
                totp_secret = parse_qs(urlparse(initiated.totp_uri).query)["secret"][0]
                code = TotpManager.generate_code(totp_secret)
                mfa_svc.confirm_mfa_enrollment(initiated.raw_token, code)
                session.commit()
                logger.info("Enrolled new TOTP MFA factor for existing %s", ADMIN_EMAIL)
            elif TOTP_SECRET_FILE.exists():
                try:
                    with open(TOTP_SECRET_FILE, "r", encoding="utf-8") as f:
                        data = json.load(f)
                        totp_secret = data.get("totp_secret")
                except (json.JSONDecodeError, OSError) as exc:
                    logger.warning("Could not read existing TOTP secret file: %s", exc)

    if totp_secret:
        TOTP_SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(TOTP_SECRET_FILE, "w", encoding="utf-8") as f:
            json.dump({"email": ADMIN_EMAIL, "totp_secret": totp_secret}, f)
        os.chmod(TOTP_SECRET_FILE, 0o600)
        logger.info("Saved TOTP secret configuration to: %s", TOTP_SECRET_FILE)

    return {
        "admin_email": ADMIN_EMAIL,
        "totp_secret_available": str(totp_secret is not None),
        "storage_path": str(STORAGE_DIR),
    }


if __name__ == "__main__":
    result = seed_staging()
    print("Seed completed successfully:", json.dumps(result, indent=2))
