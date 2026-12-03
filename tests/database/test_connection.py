import pytest
from sqlalchemy import Engine, text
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
