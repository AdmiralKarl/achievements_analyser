"""Transactions over SQLAlchemy sessions, for the services (Transactions in stores.py)."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from sqlalchemy.orm import Session, sessionmaker


class SessionTransactions[StoreT]:
    """Each transaction gets its own session, closed at the end, so no connection stays taken in between."""

    def __init__(self, session_factory: sessionmaker[Session], make_store: Callable[[Session], StoreT]) -> None:
        self._session_factory = session_factory
        self._make_store = make_store

    @contextmanager
    def __call__(self) -> Iterator[StoreT]:
        with self._session_factory.begin() as session:
            yield self._make_store(session)
