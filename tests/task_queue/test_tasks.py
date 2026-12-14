"""The task helper, run eagerly with apply()."""

from celery import Celery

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
