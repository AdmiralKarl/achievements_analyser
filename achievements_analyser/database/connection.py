"""Database connection. The URL comes from DatabaseSettings (settings.py), built at the entry point."""

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def create_db_engine(url: URL | str) -> Engine:
    # Without the values of a query in error messages: they end up in the log, and those of web_user are secrets.
    # Times arrive in the session's time zone, and the API's answers only take UTC.
    return create_engine(url, hide_parameters=True, connect_args={"options": "-c timezone=UTC"})


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)
