"""The base class SteamTask, run eagerly with apply(): retries then happen at once."""

import logging
from typing import Any

import pytest
from celery import Celery

from achievements_analyser.crawler.steam_http import SteamApiError
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.tasks import task

NAME = "test.task"


def _app() -> Celery:
    return Celery("test", set_as_current=False)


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
        except self.GAME_ERRORS as error:
            return {"status": "failed", "reason": self.failure_reason(error)}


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

    assert app.tasks[NAME].apply().get() == {"status": "failed", "reason": "SteamApiError: Steam is down"}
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


def test_result_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    app = _app()
    _register_step_task(app, FlakySteam(0))

    with caplog.at_level(logging.INFO, logger="celery.app.trace"):
        assert app.tasks[NAME].apply().get() == "answer"

    assert "succeeded in" in caplog.text
    assert "answer" not in caplog.text
