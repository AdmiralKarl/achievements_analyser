# Running with Docker

`deploy/` holds the production setup: one image for every service, built from the repository's `Dockerfile`. Run all commands from `deploy/`. Development keeps `compose.yaml` in the repository root.

| Service | What it does |
|---|---|
| `postgres` | Main Database. On the first start (empty volume) `postgres-init/` creates one database role each for migrations, web app and workers. |
| `redis` | Redis: the queue of the background tasks. |
| `migrate` | Brings the database schema to the current version. |
| `web` | The web app (website and API). |
| `worker` | Runs the background tasks |
| `worker-interactive` | Optional second worker only for short tasks a user waits for.<br> Start: `docker compose --profile interactive-worker up -d`. |
| `beat` | Starts the scheduled tasks. |
| `config` | Creates and checks the config file. |

## Server setup

- Docker with the Compose plugin, the repository cloned with git.
- `deploy/.env` (ignored by git) with the variables marked ✓ under Docker in [configuration.md](configuration.md#environment-variables). Compose names any that is missing or empty.
- `deploy/config/` writable for UID 1000, the user in the container.

## First start

```
docker compose build
docker compose run --rm config update
docker compose up -d
docker compose exec web flask create-user <name> --admin
```

- `config update` creates `deploy/config/config.toml` with the recommended values.
- `up -d` starts the database, runs the migrations and then starts web app, worker and beat.
- `create-user` asks for the password of the first admin.
- `docker compose ps -a` runs the healthcheck (`beat` has no healthcheck).

## Changing the config file

After editing `config/config.toml`:

```
docker compose run --rm config check
docker compose restart web worker beat
```

`check` reports missing, unknown and invalid fields before the restart; with an invalid file the services would not start.

Stopping a worker (`stop`, `restart`, or `up -d` with a new image) waits until its running tasks have ended: usually seconds, at most 7 minutes.

## New version

```
git pull
docker compose build
docker compose run --rm config update
docker compose up -d
```


## Database passwords

The init script sets them only on an empty volume. To change one, first in the database, then in `.env`:

```
docker compose exec postgres psql -U postgres -c '\password app_web'
docker compose up -d
```

Likewise for `app_owner`, `app_worker` and `postgres` (`POSTGRES_PASSWORD`).
