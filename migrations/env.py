"""Alembic environment: connects with the DB_* environment variables and compares against our models."""

from logging.config import fileConfig

from alembic import context
from alembic.util import CommandError
from sqlalchemy import URL, Connection, make_url

from achievements_analyser.database.connection import create_db_engine
from achievements_analyser.database.models.all_models import ALL_METADATA
from achievements_analyser.settings import AppConfig, ConfigError, DatabaseEnv, load_env_file

# DB_* settings from the .env next to compose.yaml; variables already set in the shell win
load_env_file()

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = ALL_METADATA


def _database_url() -> URL:
    # `-x url=...` overrides the environment, e.g. to generate SQL for another database
    override = context.get_x_argument(as_dictionary=True).get("url")
    # Read only here: with -x url=... or a connection from the tests, neither DB_* nor the config file is needed
    if override:
        return make_url(override)
    try:
        # Not used here, but every entry point checks the whole file, so a broken one shows up at once
        AppConfig.from_env()
        return DatabaseEnv.from_env().url
    except ConfigError as error:
        # Alembic shows only the message of a CommandError, without a traceback
        raise CommandError(str(error)) from error


def run_migrations_offline() -> None:
    """Write the migration SQL to stdout instead of executing it (`alembic upgrade head --sql`)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_with_connection(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # The tests hand over their own connection (to the test container) via config.attributes
    connection = config.attributes.get("connection")
    if connection is not None:
        _run_with_connection(connection)
        return

    engine = create_db_engine(_database_url())
    with engine.connect() as connection:
        _run_with_connection(connection)
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
