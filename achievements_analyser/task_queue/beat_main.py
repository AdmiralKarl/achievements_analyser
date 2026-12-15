"""Start module of beat and Flower: celery -A achievements_analyser.task_queue.beat_main beat

Exception from docs/conventions.md §3: the app is built at import, because `celery -A` does not call a factory.
Nothing imports this module except the celery command. Without tasks, database and Steam key.
"""

from achievements_analyser.task_queue.celery_config import create_beat_celery

app = create_beat_celery()
