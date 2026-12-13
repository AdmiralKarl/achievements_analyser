# Running with Docker

`deploy/` holds the production setup: one image for every service, built from the repository's `Dockerfile`. Run all commands from `deploy/`. Development keeps `compose.yaml` in the repository root.

| Service | What it does |
|---|---|
| `postgres` | the database; `postgres-init/` creates the roles on the first start |
| `redis` | broker of the task queue, Steam rate limit |
| `migrate` | `alembic upgrade head` as the owner of the tables (`app_owner`), then it ends; web app and workers wait for it |
| `web` | gunicorn with 3 processes on port 8000 in the container |
| `worker` | both queues, `-c 4` |
| `worker-interactive` | optional, only `interactive`, `-c 1`: `docker compose --profile interactive-worker up -d` |
| `beat` | the schedules; exactly once |
| `config` | `achievements-config`, the only service that may write the config file |

Only `web` publishes a port, the others are reachable only from each other.

## Variables

In `deploy/.env` (ignored by git). Compose stops with a message if one is missing or empty. Each service gets only what it reads; hosts, ports, user names and `CONFIG_FILE` are set in `compose.yaml`.

| Variable | Meaning |
|---|---|
| `POSTGRES_PASSWORD` | superuser `postgres`; only for work inside the postgres container |
| `OWNER_DB_PASSWORD`, `WEB_DB_PASSWORD`, `WORKER_DB_PASSWORD` | the roles `app_owner` (migrate), `app_web`, `app_worker` |
| `SECRET_KEY`, `SECURITY_PASSWORD_SALT`, `SECURE_COOKIES`, `STEAM_API_KEY`, `LOG_LEVEL` | as in [configuration.md](configuration.md) |
| `WEB_ADDRESS`, `WEB_PORT` | where the web app listens on the host, for the reverse proxy; recommended `127.0.0.1` unless the proxy runs on another machine |

- The database passwords are set when `postgres` starts on an empty volume. Changing them later in `.env` alone breaks the login: change them in the database too, e.g. `docker compose exec postgres psql -U postgres -c "ALTER ROLE app_web PASSWORD '...'"`.
- `SECURE_COOKIES=true` needs HTTPS in front. Without it (a first try on one's own machine over `http://127.0.0.1`) only `false` allows a login.

## First start

```
docker compose run --rm config update
docker compose up -d
docker compose exec web flask create-user <name> --admin
```

- `config update` creates `deploy/config/config.toml` with the recommended values. The container runs as UID 1000, so `deploy/config/` must be writable for it.
- `up -d` builds the image, starts the database, runs the migrations and then starts web app, worker and beat.
- `create-user` asks for the password of the first admin.

## Everyday

```
docker compose ps                     # state and health of every service
docker compose logs -f web worker     # their log lines
docker compose run --rm config check  # check the config file
```

A change of `config.toml` takes effect after `docker compose restart web worker beat`.

Stopping a worker (`stop`, `restart`, or `up -d` with a new image) waits until its running tasks have ended, at most 7 minutes (`stop_grace_period`). Usually that takes seconds. Tasks the worker has reserved but not started go back to the queue.

## New version

```
git pull
docker compose build
docker compose run --rm config update
docker compose up -d
```

`config update` before the start: a new version may require new fields. `up -d` runs the migrations of the new version first.
