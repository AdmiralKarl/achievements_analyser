# Configuration

Two sources, both read once at start; a change needs a restart.

- **Environment variables** for secrets and the environment. If a variable is set in the shell and in `.env`, the shell value applies. Each entry point only asks for the variables it uses; in Docker, compose hands each service only those.
- **The config file** for operating values (TOML). Every entry point reads all of it, so a broken file shows up everywhere at once.

Nothing has a default: a missing or empty value stops the start with a message that names the variable or field, never its value.

## Environment variables

Development: `.env` in the repository root. Docker: `deploy/.env` ([deployment.md](deployment.md)). In the columns: ✓ set it there, *compose* or *image* sets it, – not used.

| Variable | Read by | Development | Docker | Meaning |
|---|---|---|---|---|
| `DB_HOST`, `DB_PORT`, `DB_NAME` | web, worker, migrations | ✓ | *compose* | PostgreSQL connection; the development `compose.yaml` uses the same values |
| `DB_USER`, `DB_PASSWORD` | web, worker, migrations | ✓ | *compose* | in development also the superuser of the database container; in Docker one role per service, see the next row |
| `OWNER_DB_PASSWORD`, `WEB_DB_PASSWORD`, `WORKER_DB_PASSWORD` | migrate, web, worker | – | ✓ | the roles `app_owner`, `app_web`, `app_worker`; set only on an empty volume, to change them see [Database passwords](deployment.md#database-passwords) |
| `POSTGRES_PASSWORD` | postgres container | – | ✓ | superuser `postgres`; only for work inside the container |
| `CONFIG_FILE` | web, worker, beat, migrations, `achievements-config` | ✓ | *compose* | path of the config file |
| `SECRET_KEY`, `SECURITY_PASSWORD_SALT` | web | ✓ | ✓ | sign the session cookies; at least 32 characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `SECURE_COOKIES` | web | ✓ | ✓ | `true` behind HTTPS, `false` only for local development; no other spelling |
| `FRONTEND_DIST` | web | optional | *image* | folder of the built frontend; without it `frontend/dist` in the repository |
| `STEAM_API_KEY` | worker | ✓ | ✓ | Steam Web API key |
| `LOG_LEVEL` | web, worker, beat | ✓ | ✓ | `DEBUG`, `INFO`, `WARNING` or `ERROR`, no other spelling; recommended: `INFO`. See [Logging](#logging) |
| `REDIS_HOST`, `REDIS_PORT` | web, worker, beat | ✓ | *compose* | Redis: broker and results of the task queue, Steam rate limit; the development `compose.yaml` uses the same port. The web app sends tasks and reads the state of the queue and the rate limit |
| `WEB_ADDRESS`, `WEB_PORT` | `web` port in compose | – | ✓ | where the web app listens on the host, for the reverse proxy; recommended `127.0.0.1` unless the proxy runs on another machine |

The migrations need neither `DB_*` nor the config file when they run with `-x url=...` or get a connection from the tests.

## Logging

Web app, worker and beat write lines of text to stdout, for example:

```
2026-12-13T17:50:01.123Z INFO ForkPoolWorker-2 achievements_analyser.services.account_sync_service: ...
```

- Time in UTC, level, process (tells the worker's processes apart), logger, message.
- The `DETAIL` of PostgreSQL errors shows as `(hidden)`: PostgreSQL puts values of the row there, such as a password hash.
- `LOG_LEVEL` applies to every logger, those of Celery and the other packages too. Celery's `-l` has no effect.
- `DEBUG` only for troubleshooting: the application writes no debug lines of its own, so it adds only the internals of other packages, such as the addresses of the Steam calls.
- Under `flask run` the development server also logs every request with its address. The migrations log as `alembic.ini` says and do not read `LOG_LEVEL`.

## The config file

`achievements-config` creates and checks the file that `CONFIG_FILE` names. It reads `CONFIG_FILE` from the shell or `.env`, like the other entry points.

```
achievements-config update    # create the file, or add missing fields with their recommended value
achievements-config check     # only report missing, unknown and invalid fields
```

- `update` never changes an existing value or comment. Each new field gets its description as a comment.
- Unknown sections and fields (typos, or fields removed in a new version) stop the start. `update` removes them only after asking; a renamed field loses its old value.
- Run `update` after every update of the application: new fields are required too.
- Without `pip install -e .` the command is `python -m achievements_analyser.config_command update`.

The fields with their description, lower bound and recommended value are `LoginConfig` and the other sections of `AppConfig` in `settings.py`. The bounds only catch values the code cannot work with (such as 0); anything above is the operator's choice.


### `[sync]`

How often the task queue syncs the accounts. Beat looks for due accounts once an hour, so `interval_hours` takes effect to the hour at best. A sync fetches only what is older than the `*_max_age_days`; lower values mean more Steam calls per sync. Once a day beat deletes the rows of the sync table that ended more than `history_days` ago; see also `[percentage_sync]`.

### `[percentage_sync]`

How often the global percentages of the achievements are fetched, apart from the account syncs. Every `interval_minutes` beat queues a run, unless no game is due or the last run has not ended. It takes its turn among the syncs.

- `delta_hours` is the time between two fetches of the same game. A run takes its share of the games at least one account owns: 24 runs in a delta of 24 hours take a twenty-fourth each, those not checked for the longest time first. A run that had to wait makes the time longer.
- One call to Steam per game, and a full import if its achievements have changed.
- A shorter `interval_minutes` means more, smaller runs in the list of syncs, a shorter `delta_hours` more calls to Steam.
- `history_days` applies to the runs without failures. The others are kept as long as every sync (`[sync] history_days`). The percentages themselves stay.
- An `interval_minutes` longer than `delta_hours` fetches every game in every run.

### `[web]`

Only the web app reads it.

- `statement_timeout_seconds` is how long one database query of a request may run; then PostgreSQL cancels it and the request ends with `500` and a traceback in the log. Worker syncs and migrations have no limit.
- `progress_uncertain_points` belongs to the diagram of how the completion developed. Steam does not tell since when an achievement exists, and not always when it was unlocked, so a past completion may be off. If it may be off by more percentage points than this, the page shows it as uncertain. `0` marks every value that is not certain.
