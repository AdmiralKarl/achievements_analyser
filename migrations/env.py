"""Alembic environment: connects with the DB_* environment variables and compares against our models."""

from logging.config import fileConfig
from pathlib import Path

from alembic import context
from dotenv import load_dotenv
from sqlalchemy import URL, Connection, make_url

from achievements_analyser.database.connection import create_db_engine
from achievements_analyser.database.models import Base
# Imported for its side effect: registers the web user tables in Base.metadata for autogenerate
import achievements_analyser.database.user_models  # noqa: F401
from achievements_analyser.settings import DatabaseSettings

# DB_* settings from the .env next to compose.yaml; variables already set in the shell win
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> URL:
    # `-x url=...` overrides the environment, e.g. to generate SQL for another database
    override = context.get_x_argument(as_dictionary=True).get("url")
    # Read only here: with -x url=... or a connection from the tests, no DB_* variables are needed
    return make_url(override) if override else DatabaseSettings.from_env().url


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
