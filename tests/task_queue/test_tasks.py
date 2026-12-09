"""The task helper and the base class SteamTask, run eagerly with apply(): retries then happen at once."""

from typing import Any

import pytest
from celery import Celery

from achievements_analyser.crawler.steam_http import SteamApiError
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.tasks import task
from achievements_analyser.task_queue.time_limits import TimeLimits

NAME = "test.task"


def _app() -> Celery:
    return Celery("test", set_as_current=False)


def _register_returning(app: Celery, value: int) -> None:
    @task(app, NAME)
    def returns(self: SteamTask) -> int:
        return value


def test_two_apps_keep_their_own_tasks() -> None:
    first, second = _app(), _app()
    _register_returning(first, 1)
    _register_returning(second, 2)

    assert first.tasks[NAME].apply().get() == 1
    assert second.tasks[NAME].apply().get() == 2
    # A shared task would join every app built later
    assert NAME not in _app().tasks


def test_task_gets_the_base_class_and_its_time_limits() -> None:
    app = _app()
    limits = TimeLimits(soft_seconds=11, hard_seconds=22)

    @task(app, NAME, limits)
    def limited(self: SteamTask) -> None:
        pass

    registered = app.tasks[NAME]
    assert isinstance(registered, SteamTask)
    assert (registered.soft_time_limit, registered.time_limit) == (11, 22)


class FlakySteam:
    """Fails `failures` times with a SteamApiError, then answers."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    def call(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise SteamApiError("Steam is down", 503)
        return "answer"


def _register_game_task(app: Celery, steam: FlakySteam) -> None:
    @task(app, NAME)
    def game_task(self: SteamTask) -> dict[str, Any]:
        try:
            return {"status": "done", "answer": steam.call()}
        except self.TRANSIENT_ERRORS as error:
            return self.retry_or_fail(error, {"status": "failed", "reason": str(error)})


def _register_step_task(app: Celery, steam: FlakySteam) -> None:
    @task(app, NAME)
    def step_task(self: SteamTask) -> str:
        try:
            return steam.call()
        except self.TRANSIENT_ERRORS as error:
            self.retry_or_raise(error)


@pytest.mark.parametrize("failures", [1, SteamTask.MAX_RETRIES])
def test_steam_errors_are_retried(failures: int) -> None:
    app, steam = _app(), FlakySteam(failures)
    _register_game_task(app, steam)

    assert app.tasks[NAME].apply().get() == {"status": "done", "answer": "answer"}
    assert steam.calls == failures + 1


def test_game_task_returns_failed_after_the_last_attempt() -> None:
    app, steam = _app(), FlakySteam(failures=100)
    _register_game_task(app, steam)

    assert app.tasks[NAME].apply().get() == {"status": "failed", "reason": "Steam is down"}
    assert steam.calls == SteamTask.MAX_RETRIES + 1


def test_step_task_raises_after_the_last_attempt() -> None:
    app, steam = _app(), FlakySteam(failures=100)
    _register_step_task(app, steam)

    result = app.tasks[NAME].apply()

    assert isinstance(result.result, SteamApiError)
    assert steam.calls == SteamTask.MAX_RETRIES + 1


def test_retry_delay_doubles_up_to_the_maximum() -> None:
    delays = [SteamTask.retry_delay(retries) for retries in range(10)]

    assert delays[:3] == [10, 20, 40]
    assert max(delays) == SteamTask.RETRY_BACKOFF_MAX_SECONDS
