"""Fixtures for tests against a real PostgreSQL or Redis, each started as a throwaway Docker container."""

from collections.abc import Iterator
from pathlib import Path

import pytest
import redis
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

# Same major version as compose.yaml
POSTGRES_IMAGE = "postgres:19"
REDIS_IMAGE = "redis:8"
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


@pytest.fixture(scope="session")
def redis_url() -> Iterator[str]:
    """One Redis container per test run, started only if a test needs it."""
    with RedisContainer(REDIS_IMAGE) as container:
        yield f"redis://{container.get_container_host_ip()}:{container.get_exposed_port(container.port)}/0"


@pytest.fixture
def redis_client(redis_url: str) -> Iterator[redis.Redis]:
    """Empty at the start of every test."""
    client = redis.Redis.from_url(redis_url)
    client.flushdb()
    yield client
    client.close()
