"""Alembic migration environment configuration.

Configures offline and online migration execution using centralized UniteCare
settings, Psycopg 3 URL normalization, and SQLAlchemy declarative metadata.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

import app.ai.models
import app.auth.models
import app.auth.otp.models
import app.deliveries.models
import app.governance.models
import app.identity.models
import app.lifecycle.models
import app.members.models
import app.needs.models
import app.needs_officer.models
import app.onboarding.models
import app.organizations.models
import app.sessions.models
import app.volunteers.models  # noqa: F401 - Register volunteer onboarding models in Base.metadata
from app.core.config import get_settings
from app.database.base import Base
from app.database.engine import DatabaseUnavailableError, normalize_database_url

# Alembic Config object providing access to values within alembic.ini
config = getattr(context, "config", None)

# Interpret the config file for Python logging
if config is not None and getattr(config, "config_file_name", None) is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Metadata object for autogenerate and schema comparison support
target_metadata = Base.metadata


def get_migration_url():
    """Retrieve and normalize the database URL from centralized settings.

    Prefers direct migration URL (MIGRATION_DATABASE_URL) when present,
    falling back to runtime database_url for local development.

    Returns:
        SQLAlchemy URL object normalized for Psycopg 3.

    Raises:
        RuntimeError: If database URL configuration is missing or invalid.
    """
    settings = get_settings()
    try:
        target_url = settings.migration_database_url or settings.database_url
        return normalize_database_url(target_url)
    except DatabaseUnavailableError as exc:
        raise RuntimeError(
            f"Database configuration unavailable for Alembic: {exc}"
        ) from exc


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    Configures the context with just a URL without creating an Engine/DBAPI connection.
    Calls to context.execute() emit the SQL statements to the script output.
    """
    url = get_migration_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    Creates a direct connection with NullPool to avoid keeping pooled connections
    open during schema migrations.
    """
    url = get_migration_url()
    connectable = create_engine(
        url,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


try:
    if context.is_offline_mode():
        run_migrations_offline()
    else:
        run_migrations_online()
except NameError, AttributeError:
    # env.py was imported as a module rather than executed by Alembic CLI runner
    pass
