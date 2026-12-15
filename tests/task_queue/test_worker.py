"""Building the worker's app, without Redis, database or Steam."""

from pathlib import Path

from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.worker import create_worker_celery
from tests.settings_testing import DATABASE_ENV, LOG_ENV, REDIS_ENV, STEAM_ENV, config_file


def test_worker_registers_exactly_the_named_tasks(tmp_path: Path) -> None:
    app = create_worker_celery({**REDIS_ENV, **DATABASE_ENV, **STEAM_ENV, **LOG_ENV, **config_file(tmp_path)})

    assert {name for name in app.tasks if not name.startswith("celery.")} == names.ALL_TASKS
