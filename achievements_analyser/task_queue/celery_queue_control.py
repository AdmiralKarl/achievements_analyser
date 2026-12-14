"""QueueControl over Celery with Redis as broker: sends tasks by name and asks the workers through inspect()."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Final

import msgspec
import redis
from celery import Celery
from kombu.exceptions import OperationalError

from achievements_analyser.core.queue_control import QueueUnreachableError, WorkerState
from achievements_analyser.task_queue import names


class CeleryQueueControl:
    """Needs an app from build_celery(..., read_results=False): it sends tasks by name and never reads their results."""

    # inspect() waits this long for answers; without a worker every call waits the full time
    INSPECT_TIMEOUT_SECONDS: Final = 1.0
    # The overview asks every few seconds, from every open tab; the workers are asked once for all of them
    CACHE_SECONDS: Final = 5
    CACHE_KEY: Final = "queue_control:workers"
    QUEUES: Final = (names.QUEUE_BACKGROUND, names.QUEUE_INTERACTIVE)

    def __init__(self, app: Celery, client: redis.Redis) -> None:
        self._app = app
        self._client = client

    def start_next_sync(self) -> None:
        with self._reachable():
            self._app.send_task(names.START_NEXT_SYNC)

    def import_game(self, sync_id: int) -> None:
        # Immutable, like in an account sync: fail_sync gets only the sync id
        fail = self._app.signature(names.FAIL_SYNC, args=(sync_id,), immutable=True)
        with self._reachable():
            self._app.send_task(names.IMPORT_SINGLE_GAME, args=(sync_id,), link_error=fail)

    def workers(self) -> tuple[WorkerState, ...]:
        with self._reachable():
            cached = self._client.get(self.CACHE_KEY)
            if cached is not None:
                return msgspec.json.decode(cached, type=tuple[WorkerState, ...])  # pyright: ignore[reportArgumentType]
            workers = self._ask_workers()
            self._client.set(self.CACHE_KEY, msgspec.json.encode(workers), ex=self.CACHE_SECONDS)
        return workers

    def waiting_tasks(self) -> dict[str, int]:
        # With Redis as broker every queue is a list of the same name
        with self._reachable():
            return {queue: int(self._client.llen(queue)) for queue in self.QUEUES}  # pyright: ignore[reportArgumentType]

    def _ask_workers(self) -> tuple[WorkerState, ...]:
        inspect = self._app.control.inspect(timeout=self.INSPECT_TIMEOUT_SECONDS)
        stats: dict[str, Any] = inspect.stats() or {}
        if not stats:
            # Nobody answered; the other questions would only wait as long again
            return ()
        active = inspect.active() or {}
        queues = inspect.active_queues() or {}
        return tuple(
            WorkerState(
                name=name,
                queues=tuple(sorted(queue["name"] for queue in queues.get(name, []))),
                busy=len(active.get(name, [])),
                slots=int(stats[name].get("pool", {}).get("max-concurrency", 0)),
            )
            for name in sorted(stats)
        )

    @staticmethod
    @contextmanager
    def _reachable() -> Iterator[None]:
        try:
            yield
        except (OperationalError, redis.RedisError) as error:
            raise QueueUnreachableError(f"The task queue is not reachable: {error}") from error
