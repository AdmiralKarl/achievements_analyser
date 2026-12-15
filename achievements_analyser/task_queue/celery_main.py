"""Start module of the worker: celery -A achievements_analyser.task_queue.celery_main worker

Exception from docs/conventions.md §3: the app is built at import, because `celery -A` does not call a factory.
Nothing imports this module except the celery command.
"""

from achievements_analyser.task_queue.worker import create_worker_celery

app = create_worker_celery()
