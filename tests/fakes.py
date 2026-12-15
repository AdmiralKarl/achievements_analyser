"""Fakes shared by the tests of several services."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Optional

from achievements_analyser.core.queue_control import QueueUnreachableError, WorkerState
from achievements_analyser.core.rate_limit import RateLimitError, RateLimitUsage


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


class FakeRateLimiter:
    """Allows every call at once and records what the client asked for; with `error` every acquire() fails."""

    def __init__(self, error: Optional[RateLimitError] = None) -> None:
        self.error = error
        self.acquired = 0
        self.cooldowns: list[float] = []

    def acquire(self) -> None:
        if self.error is not None:
            raise self.error
        self.acquired += 1

    def start_cooldown(self, seconds: float) -> None:
        self.cooldowns.append(seconds)


class FakeQueueControl:
    """Records what was sent; with `unreachable` every call fails."""

    def __init__(
        self,
        workers: tuple[WorkerState, ...] = (),
        waiting: Optional[dict[str, int]] = None,
        unreachable: bool = False,
    ) -> None:
        self.worker_states = workers
        self.waiting = waiting or {}
        self.unreachable = unreachable
        self.starts = 0
        self.games: list[int] = []

    def _check(self) -> None:
        if self.unreachable:
            raise QueueUnreachableError("fake queue is unreachable")

    def start_next_sync(self) -> None:
        self._check()
        self.starts += 1

    def import_game(self, sync_id: int) -> None:
        self._check()
        self.games.append(sync_id)

    def workers(self) -> tuple[WorkerState, ...]:
        self._check()
        return self.worker_states

    def waiting_tasks(self) -> dict[str, int]:
        self._check()
        return dict(self.waiting)


class FakeRateLimitMonitor:
    """Gives `current`; set it to None and the limiter counts as unreachable."""

    def __init__(self) -> None:
        self.current: Optional[RateLimitUsage] = RateLimitUsage(calls_today=0, daily_warning=80_000, cooldown_seconds=0)

    def usage(self) -> RateLimitUsage:
        if self.current is None:
            raise RateLimitError("fake limiter is unreachable")
        return self.current
