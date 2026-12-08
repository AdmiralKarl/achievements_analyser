"""Database connection. The URL comes from DatabaseEnv (settings.py), built at the entry point."""

from typing import Final

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

# Without it a connection attempt to an unreachable server waits for the operating system's timeout (minutes)
CONNECT_TIMEOUT_SECONDS: Final = 10


def create_db_engine(url: URL | str) -> Engine:
    # Without the values of a query in error messages: they end up in the log, and those of web_user are secrets.
    # Times arrive in the session's time zone, and the API's answers only take UTC.
    # pool_pre_ping: a pooled connection that died meanwhile (e.g. database restarted) is replaced instead of failing.
    return create_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={"options": "-c timezone=UTC", "connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)
