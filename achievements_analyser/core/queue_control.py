"""What the web app needs from the task queue. It knows only this protocol, so the queue behind it can be replaced."""

from dataclasses import dataclass
from typing import Protocol


class QueueUnreachableError(Exception):
    """The queue (its broker) cannot be reached; nothing was sent."""


@dataclass(frozen=True, slots=True)
class WorkerState:
    """A worker that answered."""

    name: str
    queues: tuple[str, ...]
    busy: int  # tasks it runs now
    slots: int  # tasks it can run at once


class QueueControl(Protocol):
    def start_next_sync(self) -> None:
        """Start the next waiting sync (an account or all games), if none runs. Raises QueueUnreachableError."""
        ...

    def import_game(self, sync_id: int) -> None:
        """Run the single-game sync `sync_id`, which must wait already. Raises QueueUnreachableError."""
        ...

    def workers(self) -> tuple[WorkerState, ...]:
        """The workers that answer now; may be a few seconds old. Raises QueueUnreachableError."""
        ...

    def waiting_tasks(self) -> dict[str, int]:
        """Tasks not yet taken by a worker, per queue. Raises QueueUnreachableError."""
        ...
