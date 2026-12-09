# Development setup

1. Copy the variables from [configuration.md](configuration.md) into `.env` and fill them in, among them `CONFIG_FILE`, for example the `config.toml` next to `compose.yaml` (ignored by git).
2. `pip install -e .` in the repository. Run it again after every change to `[project.scripts]` in `pyproject.toml`.
3. `achievements-config update`
4. `docker compose up -d`, then `alembic upgrade head`.

## Task queue

Worker and beat run from the virtual environment, like `flask run`. Each in its own terminal, from the repository; restart the worker after every code change.

```
celery -A achievements_analyser.task_queue.celery_main worker -Q background,interactive -E
celery -A achievements_analyser.task_queue.beat_main beat
```

- The worker always listens on both queues, so no task is left behind.
- Optional, a second worker only for tasks someone waits for: it takes them at once instead of after the next background task.
  `celery -A achievements_analyser.task_queue.celery_main worker -Q interactive -c 1 -n interactive@%h`
- Beat runs exactly once, otherwise every schedule fires twice. It keeps the time of the last runs in `celerybeat-schedule` (ignored by git).
- Flower (in the extra `dev`: `pip install -e .[dev]`) shows tasks and workers. It can stop workers, so only on this machine:
  `celery -A achievements_analyser.task_queue.beat_main flower --address=127.0.0.1`
  It shows the single tasks only if the worker sends events (`-E` above).
