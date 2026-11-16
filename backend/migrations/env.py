"""Alembic migration environment configuration.

Configures offline and online migration execution using centralized UniteCare
settings, Psycopg 3 URL normalization, and SQLAlchemy declarative metadata.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, inspect, pool

import app.auth.models
import app.auth.otp.models
import app.governance.models
import app.identity.models
import app.lifecycle.models
import app.onboarding.models
import app.organizations.models
import app.sessions.models  # noqa: F401 - Register session models in Base.metadata
from app.core.config import get_settings
from app.database.base import Base
from app.database.engine import DatabaseUnavailableError, normalize_database_url

# Alembic Config object providing access to values within alembic.ini
config = context.config

# Interpret the config file for Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# Metadata object for autogenerate and schema comparison support
target_metadata = Base.metadata


def get_migration_url():
    """Retrieve and normalize the database URL from centralized settings.

    Returns:
        SQLAlchemy URL object normalized for Psycopg 3.

    Raises:
        RuntimeError: If database URL configuration is missing or invalid.
    """
    settings = get_settings()
    try:
        return normalize_database_url(settings.database_url)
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
        if connection.dialect.name == "postgresql":
            # The version table does not exist on a fresh database. Inspect it
            # before altering it so a missing-table error cannot poison the
            # connection transaction before Alembic creates the table.
            inspector = inspect(connection)
            if inspector.has_table("alembic_version"):
                version_column = next(
                    (
                        column
                        for column in inspector.get_columns("alembic_version")
                        if column["name"] == "version_num"
                    ),
                    None,
                )
                version_length = (
                    getattr(version_column["type"], "length", None)
                    if version_column is not None
                    else None
                )
                if version_column is not None and version_length != 128:
                    connection.exec_driver_sql(
                        "ALTER TABLE alembic_version "
                        "ALTER COLUMN version_num TYPE VARCHAR(128)"
                    )
            # Inspector queries also autobegin a SQLAlchemy transaction. Commit
            # that inspection/optional DDL transaction before Alembic opens its
            # own migration transaction. This is required on a fresh database
            # where alembic_version does not exist yet.
            connection.commit()

        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
