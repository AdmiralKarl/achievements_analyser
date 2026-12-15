"""Database connection. The URL comes from DatabaseEnv (settings.py), built at the entry point."""

from datetime import timedelta
from typing import Final, Optional

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

# Without it a connection attempt to an unreachable server waits for the operating system's timeout (minutes)
CONNECT_TIMEOUT_SECONDS: Final = 10


def create_db_engine(url: URL | str, statement_timeout: Optional[timedelta] = None) -> Engine:
    """With `statement_timeout` PostgreSQL cancels every query that runs longer; without it a query may run as long as it takes."""
    # Times arrive in the session's time zone, and the API's answers only take UTC
    options = "-c timezone=UTC"
    if statement_timeout is not None:
        options += f" -c statement_timeout={int(statement_timeout.total_seconds() * 1000)}"
    # Without the values of a query in error messages: they end up in the log, and those of web_user are secrets.
    # pool_pre_ping: a pooled connection that died meanwhile (e.g. database restarted) is replaced instead of failing.
    return create_engine(
        url,
        hide_parameters=True,
        pool_pre_ping=True,
        connect_args={"options": options, "connect_timeout": CONNECT_TIMEOUT_SECONDS},
    )


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine)
