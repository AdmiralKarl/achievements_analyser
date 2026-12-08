from datetime import datetime, timedelta

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from achievements_analyser.database.connection import create_db_engine


@pytest.mark.db
def test_errors_do_not_contain_the_values_of_the_query(engine: Engine) -> None:
    """Failed queries end up in the log, and the values may be password hashes."""
    db_engine = create_db_engine(engine.url)
    with db_engine.connect() as connection, pytest.raises(DBAPIError, match="no_such_table") as caught:
        connection.execute(text("SELECT * FROM no_such_table WHERE password = :password"), {"password": "argon2-hash"})
    db_engine.dispose()

    assert "argon2-hash" not in str(caught.value)



def _now(engine: Engine) -> datetime:
    with engine.connect() as connection:
        return connection.execute(text("SELECT now()")).scalar_one()


@pytest.mark.db
def test_times_arrive_in_utc_whatever_the_server_says(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("ALTER ROLE CURRENT_USER SET timezone = 'Europe/Berlin'"))
    try:
        plain, db_engine = create_engine(engine.url), create_db_engine(engine.url)
        plain_now, db_now = _now(plain), _now(db_engine)
        plain.dispose()
        db_engine.dispose()
    finally:
        with engine.begin() as connection:
            connection.execute(text("ALTER ROLE CURRENT_USER RESET timezone"))

    assert plain_now.utcoffset() != timedelta(0)
    assert db_now.utcoffset() == timedelta(0)


@pytest.mark.db
def test_a_dead_pooled_connection_is_replaced(engine: Engine) -> None:
    """As after a restart of the database: the pool must not hand out the killed connection."""
    db_engine = create_db_engine(engine.url)
    with db_engine.connect() as connection:
        pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
    with engine.begin() as connection:
        connection.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})

    with db_engine.connect() as connection:
        new_pid = connection.execute(text("SELECT pg_backend_pid()")).scalar_one()
    db_engine.dispose()

    assert new_pid != pid
