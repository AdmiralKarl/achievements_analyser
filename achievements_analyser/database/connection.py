"""Database connection. All settings come from environment variables."""

import os

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import sessionmaker, Session


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Environment variable {name} is not set")
    return value


def get_database_url() -> URL:
    # URL.create escapes special characters in the password, unlike an f-string
    return URL.create(
        drivername="postgresql+psycopg",
        username=_require_env("DB_USER"),
        password=_require_env("DB_PASSWORD"),
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        database=_require_env("DB_NAME"),
    )


def create_db_engine(url: URL | str | None = None) -> Engine:
    return create_engine(url or get_database_url())


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)
