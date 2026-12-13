"""Building the apps of worker and beat, without Redis, database or Steam."""

from pathlib import Path

from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.celery_config import create_beat_celery
from achievements_analyser.task_queue.worker import create_worker_celery
from tests.task_queue.queue_testing import DATABASE_ENV, LOG_ENV, REDIS_ENV, STEAM_ENV, config_file


def test_worker_registers_exactly_the_named_tasks(tmp_path: Path) -> None:
    app = create_worker_celery({**REDIS_ENV, **DATABASE_ENV, **STEAM_ENV, **LOG_ENV, **config_file(tmp_path)})

    assert {name for name in app.tasks if not name.startswith("celery.")} == names.ALL_TASKS


def test_beat_needs_neither_database_nor_steam_key(tmp_path: Path) -> None:
    # Raises if beat reads the settings of the database or of Steam
    create_beat_celery({**REDIS_ENV, **LOG_ENV, **config_file(tmp_path)})
