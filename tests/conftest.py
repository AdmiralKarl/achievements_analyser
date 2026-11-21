"""Fixtures for tests against a real PostgreSQL, started as a throwaway Docker container."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer

# Same major version as compose.yaml
POSTGRES_IMAGE = "postgres:19"
PROJECT_ROOT = Path(__file__).parent.parent


def _alembic_config(connection: Connection) -> Config:
    # Only pyproject.toml, not alembic.ini: its logging setup would interfere with pytest's log capture
    config = Config(toml_file=PROJECT_ROOT / "pyproject.toml")
    config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """One container per test run. The schema is built by the real migrations, not create_all."""
    with PostgresContainer(POSTGRES_IMAGE, driver="psycopg") as postgres:
        engine = create_engine(postgres.get_connection_url())
        with engine.begin() as connection:
            config = _alembic_config(connection)
            # Full round trip, so every downgrade is exercised too
            command.upgrade(config, "head")
            command.downgrade(config, "base")
            command.upgrade(config, "head")
        yield engine
        engine.dispose()


@pytest.fixture
def session(engine: Engine) -> Iterator[Session]:
    """Each test runs in a transaction that is rolled back afterwards, so tests never see each other's data.

    session.commit() inside a test only releases a savepoint, the outer transaction stays open.
    """
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()
