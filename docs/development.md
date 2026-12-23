# Development setup

1. Copy the variables marked for development in [configuration.md](configuration.md#environment-variables) into `.env` and fill them in, among them `CONFIG_FILE`, for example the `config.toml` next to `compose.yaml` (ignored by git).
2. In a new virtual environment, from the repository: `pip install -r requirements-dev.txt`, then `pip install --no-deps -e .` (see [Package versions](#package-versions)). Run the second command again after every change to `[project.scripts]` in `pyproject.toml`.
3. `achievements-config update`
4. `docker compose up -d`, then `alembic upgrade head`.

How the code is laid out: [architecture.md](architecture.md).

## Checks

`scripts/check.sh` runs every check that needs no database: Pyright, `ruff check`, `lint-imports`, `pytest -m "not db"`, `npm run check` and `npm run build` (`py` or `web` for one half). The database tests need Docker: `pytest -m db`.

`lint-imports` checks the direction of the layers ([conventions.md](conventions.md) §4). The contracts and every exception with its reason are in `pyproject.toml` under `[tool.importlinter]`.

## Package versions

`pyproject.toml` names the packages, two generated files pin every version with its hashes. Commit them with the change of `pyproject.toml`, never edit them by hand.

- `requirements.txt`: what the application needs to run, the Docker image installs it.
- `requirements-dev.txt`: the same versions plus the extras `test`, `lint` and `dev` (pytest, ruff, Pyright, Flower, pip-tools). It is pinned against `requirements.txt`, so a package in both has the same version.

After a change of the dependencies in `pyproject.toml`, or to update the versions (add `--upgrade`, or `--upgrade-package <name>` for one package), from the repository:

```
pip-compile --generate-hashes --strip-extras -o requirements.txt pyproject.toml
pip-compile --generate-hashes --strip-extras --allow-unsafe --extra test --extra lint --extra dev -c requirements.txt -o requirements-dev.txt pyproject.toml
```

Always both and in this order: the second file takes its versions from the first. pip-compile asks PyPI for the versions, so it needs the network.

Then bring the virtual environment in line:

```
pip-sync --dry-run requirements-dev.txt
pip-sync requirements-dev.txt
pip install --no-deps -e .
```

- `pip-sync` installs, updates and removes until the environment holds exactly what the file lists; `--dry-run` only shows that. It never removes pip, setuptools, wheel or pip-tools itself.
- It also removes the project itself, because the file cannot list an editable install. The last command puts it back without touching the other packages.
- `--allow-unsafe` pins setuptools and pip too, which pip-tools needs; `requirements.txt` has neither.

## Database roles

In production the web app and the worker each log in with their own role, `app_web` and `app_worker`; only the migrations run as the owner of the tables. Migration `0019` grants their rights and creates both roles without a login where they are missing, e.g. in the development database.

- `app_web` may read and change the rows of every table, also of new ones, but not create or alter tables.
- `app_worker` has the same rights, but none on the tables only the web app uses (web users, groups, dates entered by hand). A new table the worker needs gets `GRANT SELECT, INSERT, UPDATE, DELETE ... TO app_worker` in its migration, together with its sequence. `tests/database/test_db_roles.py` fails until it has it, or until the table is listed there as one only the web app uses.

## Task queue

Worker, beat and Flower run from the virtual environment, like `flask run`. Each in its own terminal, from the repository; restart the worker after every code change.

```
celery -A achievements_analyser.task_queue.celery_main worker -Q background,interactive -E
celery -A achievements_analyser.task_queue.beat_main beat
celery -A achievements_analyser.task_queue.beat_main flower --address=127.0.0.1
```

- The worker always listens on both queues, so no task is left behind.
- `LOG_LEVEL` sets what they log, `-l` is not needed ([configuration.md](configuration.md#logging)).
- The worker starts 4 processes unless `-c` says otherwise. More do not make a sync faster: all of them share `[steam] calls_per_second`, and the more wait for a call, the more games fail on the waiting time.
- Optional, a second worker only for the short tasks in `interactive`: it takes them at once instead of after the next background task.
  `celery -A achievements_analyser.task_queue.celery_main worker -Q interactive -c 1 -n interactive@%h`
- Beat runs exactly once, otherwise every schedule fires twice. It keeps the time of the last runs in `celerybeat-schedule` (ignored by git).
- Flower is optional (in the extra `dev`, so in `requirements-dev.txt`) and shows tasks and workers at http://127.0.0.1:5555. It can stop workers, so it listens only on this machine (`--address=127.0.0.1`). It shows the single tasks only if the worker sends events (`-E`).

### Account syncs

- Beat queues every known account once an hour if its last finished sync is older than `[sync] interval_hours`, then the worker syncs one account at a time. New accounts are added in the queue area of the admin page.
- To queue the due accounts at once instead of at the full hour (the worker must run):
  `celery -A achievements_analyser.task_queue.beat_main call sync.enqueue_due_syncs`
- The global percentages are fetched in runs of their own, see `[percentage_sync]` in [configuration.md](configuration.md#percentage_sync). To queue a run at once:
  `celery -A achievements_analyser.task_queue.beat_main call sync.enqueue_percentages`
- Progress and results are in the table `sync_run`, failed games with their reason in `sync_failed_game`. A sync without progress for about 27 minutes is aborted, e.g. after the worker was stopped in the middle; the next hour queues the account again.
