"""The tasks of the worker, registered on a given app with their dependencies. There is no module-level app."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Concatenate

from celery import Celery

from achievements_analyser.game_import import GameImportService
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.time_limits import TaskTimeLimits, TimeLimits


@dataclass(frozen=True)
class WorkerDeps:
    """Built once by the worker's composition root, passed to every task."""

    game_import: GameImportService


def task(
    app: Celery, name: str, limits: TimeLimits = TaskTimeLimits.DEFAULT
) -> Callable[[Callable[Concatenate[SteamTask, ...], Any]], SteamTask]:
    """The only way to register a task: shared=False, so the task stays with this app.

    A shared task (Celery's default) would also join every app built later in the process, and with the same
    name Celery keeps the first function, i.e. the dependencies of another app.
    """
    return app.task(
        name=name,
        shared=False,
        bind=True,
        base=SteamTask,
        soft_time_limit=limits.soft_seconds,
        time_limit=limits.hard_seconds,
    )


def register_tasks(app: Celery, deps: WorkerDeps) -> None:
    """The tasks come with the account sync; names.ALL_TASKS lists them."""
