# Configuration

Two sources, both read once at start; a change needs a restart.

- **Environment variables** for secrets and the environment: from the shell or `.env` next to `compose.yaml`. If a variable is set in both, the shell value applies. Each entry point only asks for the variables it uses.
- **The config file** for operating values (TOML). Every entry point reads all of it, so a broken file shows up everywhere at once.

Nothing has a default: a missing or empty value stops the start with a message that names the variable or field, never its value.

## Environment variables

| Variable | Read by | Meaning |
|---|---|---|
| `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME` | web, migrations | PostgreSQL connection; `compose.yaml` uses the same values |
| `CONFIG_FILE` | web, migrations, `achievements-config` | path of the config file, e.g. `/config/config.toml` in a container |
| `SECRET_KEY`, `SECURITY_PASSWORD_SALT` | web | sign the session cookies; at least 32 characters, e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `SECURE_COOKIES` | web | `true` behind HTTPS, `false` only for local development; no other spelling |
| `FRONTEND_DIST` | web (optional) | folder of the built frontend; without it `frontend/dist` in the repository |
| `STEAM_API_KEY` | crawler | Steam Web API key |
| `REDIS_HOST`, `REDIS_PORT` | task queue | Redis: broker and results of the task queue, Steam rate limit; `compose.yaml` uses the same port |

The migrations need neither `DB_*` nor the config file when they run with `-x url=...` or get a connection from the tests.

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

## Development setup

1. Copy the variables above into `.env` and fill them in, among them `CONFIG_FILE`, for example the `config.toml` next to `compose.yaml` (ignored by git).
2. `pip install -e .` in the repository. Run it again after every change to `[project.scripts]` in `pyproject.toml`.
3. `achievements-config update`
4. `docker compose up -d`, then `alembic upgrade head`.
