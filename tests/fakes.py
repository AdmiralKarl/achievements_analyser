"""Fakes shared by the tests of several services."""

from collections.abc import Iterator
from contextlib import contextmanager


class FakeTransactions[StoreT]:
    """Transactions over a fake store. Fake platform clients call assert_closed, so a call in a transaction fails."""

    def __init__(self, store: StoreT) -> None:
        self.store = store
        self.is_open = False
        self.commits = 0
        self.rollbacks = 0

    @contextmanager
    def __call__(self) -> Iterator[StoreT]:
        assert not self.is_open, "transaction opened inside another one"
        self.is_open = True
        try:
            yield self.store
        except BaseException:
            self.rollbacks += 1
            raise
        else:
            self.commits += 1
        finally:
            self.is_open = False

    def assert_closed(self, call: str) -> None:
        assert not self.is_open, f"{call} while a transaction is open"
