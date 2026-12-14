from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session, sessionmaker

from achievements_analyser.core.stores import Transactions
from achievements_analyser.database.transactions import SessionTransactions


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Like the session fixture: a commit only releases a savepoint, everything is rolled back afterwards."""
    with engine.connect() as connection:
        transaction = connection.begin()
        connection.execute(text("CREATE TEMPORARY TABLE note (text varchar)"))
        yield connection
        transaction.rollback()


def _transactions(connection: Connection) -> Transactions[Session]:
    return SessionTransactions(sessionmaker(bind=connection, join_transaction_mode="create_savepoint"), lambda session: session)


def _notes(connection: Connection) -> list[str]:
    return list(connection.execute(text("SELECT text FROM note")).scalars())


@pytest.mark.db
def test_a_transaction_commits_at_the_end(connection: Connection) -> None:
    transactions = _transactions(connection)

    with transactions() as session:
        session.execute(text("INSERT INTO note VALUES ('kept')"))

    assert _notes(connection) == ["kept"]


@pytest.mark.db
def test_a_transaction_rolls_back_on_an_exception(connection: Connection) -> None:
    transactions = _transactions(connection)

    def insert_and_fail() -> None:
        with transactions() as session:
            session.execute(text("INSERT INTO note VALUES ('lost')"))
            raise RuntimeError

    with pytest.raises(RuntimeError):
        insert_and_fail()

    assert _notes(connection) == []


@pytest.mark.db
def test_every_transaction_has_its_own_session(connection: Connection) -> None:
    transactions = _transactions(connection)

    with transactions() as first:
        pass
    with transactions() as second:
        pass

    assert first is not second
