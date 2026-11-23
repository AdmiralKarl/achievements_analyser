"""Database connection. The URL comes from DatabaseSettings (settings.py), built at the entry point."""

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import sessionmaker, Session


def create_db_engine(url: URL | str) -> Engine:
    return create_engine(url)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)
