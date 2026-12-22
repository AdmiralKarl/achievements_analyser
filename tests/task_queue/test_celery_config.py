"""Building the app of beat and Flower, without Redis."""

from datetime import timedelta
from pathlib import Path

from achievements_analyser.task_queue.celery_config import create_beat_celery
from tests.settings_testing import LOG_ENV, REDIS_ENV, config_file


def test_beat_needs_neither_database_nor_steam_key(tmp_path: Path) -> None:
    # Raises if beat reads the settings of the database or of Steam
    app = create_beat_celery({**REDIS_ENV, **LOG_ENV, **config_file(tmp_path)})

    assert app.conf.beat_schedule["enqueue-percentages"]["schedule"] == timedelta(minutes=60)
