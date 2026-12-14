# Architecture

One package is one layer. A module's place and name tell what it holds.

## Packages

| Package | Holds |
|---|---|
| `core/` | Enums (`*_enums.py`), the internal data classes `crawler/` or `database/` need (`*_dto.py`), the protocols of the adapters with their errors |
| `services/` | One service per file (`*_service.py`), with the types only it and its callers need, also the protocols that work with API DTOs |
| `crawler/` | The Steam clients |
| `database/` | `models/` (`*_models.py`, `orm_base.py`, `all_models.py`), `repositories/` (`*_repository.py`), `queries/` (shared parts of queries), `connection.py`, `transactions.py` |
| `api_dto/` | The answers of the API and the inputs of the repositories (`*_dto.py`, base class in `api_dto.py`) |
| `web/` | `views/` (one blueprint per URL area, `*_views.py`), `auth/` (login, access, lockout), the app factory and what every request uses (`errors.py`, `security_headers.py`, `params.py`, …) |
| `task_queue/` | Celery: tasks, worker, beat, the queue control and the Redis rate limit |
| top level | `settings.py`, `config_command.py`, `log_setup.py` |

A file with one main class is named after it (`GroupService` in `group_service.py`). Other files are named after their topic, the ending names their kind (`_models`, `_repository`, `_service`, `_views`, `_dto`, `_enums`). No file name occurs twice. The tests mirror the packages: `tests/<package>/test_<module>.py`, large ones split as `test_<module>_<topic>.py`.

## Layers

```
web | task_queue  →  services  →  database | crawler  →  api_dto  →  core
```

A layer imports only layers to its right; `|` marks two layers that do not import each other. The services know the database, Steam and the queue only through protocols. The entry points (`web/app.py`, `task_queue/worker.py`) build everything and are the exceptions.

`lint-imports` checks this in `scripts/check.sh`. The contracts and every exception with its reason are in `pyproject.toml` under `[tool.importlinter]`.

## Import graph

Between the packages, as of the new structure (2026-12-14). `top_level` are the modules directly in `achievements_analyser/`.

```mermaid
flowchart TD
    api_dto --> core
    crawler --> core
    database --> api_dto
    database --> core
    services --> api_dto
    services --> core
    task_queue --> core
    task_queue --> crawler
    task_queue --> database
    task_queue --> services
    task_queue --> top_level
    web --> api_dto
    web --> core
    web --> database
    web --> services
    web --> task_queue
    web --> top_level
```

Draw it anew with `python scripts/import_graph.py --mermaid`; without `--mermaid` the script lists the imports of every module, private names imported from elsewhere and cycles.
