# Development setup

1. Copy the variables from [configuration.md](configuration.md) into `.env` and fill them in, among them `CONFIG_FILE`, for example the `config.toml` next to `compose.yaml` (ignored by git).
2. `pip install -e .` in the repository. Run it again after every change to `[project.scripts]` in `pyproject.toml`.
3. `achievements-config update`
4. `docker compose up -d`, then `alembic upgrade head`.

## Task queue

Worker, beat and Flower run from the virtual environment, like `flask run`. Each in its own terminal, from the repository; restart the worker after every code change.

```
celery -A achievements_analyser.task_queue.celery_main worker -Q background,interactive -E
celery -A achievements_analyser.task_queue.beat_main beat
celery -A achievements_analyser.task_queue.beat_main flower --address=127.0.0.1
```

- The worker always listens on both queues, so no task is left behind.
- The worker starts 4 processes unless `-c` says otherwise. More do not make a sync faster: all of them share `[steam] calls_per_second`, and the more wait for a call, the more games fail on the waiting time.
- Optional, a second worker only for the short tasks in `interactive`: it takes them at once instead of after the next background task.
  `celery -A achievements_analyser.task_queue.celery_main worker -Q interactive -c 1 -n interactive@%h`
- Beat runs exactly once, otherwise every schedule fires twice. It keeps the time of the last runs in `celerybeat-schedule` (ignored by git).
- Flower is optional (in the extra `dev`: `pip install -e .[dev]`) and shows tasks and workers at http://127.0.0.1:5555. It can stop workers, so it listens only on this machine (`--address=127.0.0.1`). It shows the single tasks only if the worker sends events (`-E`).

### Account syncs

- Beat queues every known account once an hour if its last finished sync is older than `[sync] interval_hours`, then the worker syncs one account at a time. New accounts come with the admin page (T15).
- To queue the due accounts at once instead of at the full hour (the worker must run):
  `celery -A achievements_analyser.task_queue.beat_main call sync.enqueue_due_syncs`
- Progress and results are in the table `sync_run`, failed games with their reason in `sync_failed_game`. A sync without progress for about 27 minutes is aborted, e.g. after the worker was stopped in the middle; the next hour queues the account again.
