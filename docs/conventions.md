# Conventions

Shared rules for the code in this repository. Code and comments refer to them as `docs/conventions.md §N`.

## 1. Components instead of loose functions
- Large responsibilities live in **classes** (components), e.g. `SteamGameClient` (the Steam Web API), `GameRepository` (database access), `GameImportService` (fetching and storing).
- A component gets everything it needs **through its constructor** (dependency injection). It does not create its dependencies itself and does not take them from global variables.
  ```python
  class GameImportService:
      def __init__(self, steam: GameDataApi, store: GameStore) -> None: ...
  ```
- A component becomes **replaceable** through an interface (`typing.Protocol`). Its callers know only the interface, not the concrete class.
- **What only one component needs belongs in its class:** constants as class constants with `Final`, helper functions as `@staticmethod` or `@classmethod`. Inside the class they are reached through `self.` or `cls.`, not through the class name, so that overrides in subclasses and tests take effect.
- Constants and functions are at module level only if several components share them or they belong to no class.

## 2. Assembly in one place
- The components are created and wired only at the **entry points** (composition root): the web app factory, the Celery worker, beat, the command `achievements-config` and `migrations/env.py`.
- Everything below gets finished objects handed in.

## 3. No global state
**Forbidden** at module level:
- mutable variables
- singletons
- objects created on import (engine, session, HTTP client)
- `os.getenv` on import

**Allowed**, because immutable or technically required. Every further exception is justified in a comment.
- constants in `UPPER_CASE`, preferably with `typing.Final`, unless they belong in a class by §1
- enums and classes
- one logger per module: `logger = logging.getLogger(__name__)`
- the SQLAlchemy `Base` with its `metadata` (Alembic needs it)
- `app = <factory>()` in the start modules for `celery -A`, which cannot call a factory. Nothing else imports them.

## 4. Layers and direction of dependencies
One package is one layer:
```
web | task_queue  →  services  →  database | crawler  →  api_dto  →  core
```
- Dependencies point only to the right; `|` means: same level, neither imports the other. Services know neither Flask nor requests, and the database, Steam and the queue only through protocols. Repositories and clients know no services.
- A picture is in [architecture.md](architecture.md), how it is checked in [development.md](development.md#checks).
- Between the layers, **own data classes** are passed (`core/*_dto.py`, the answers of the API in `api_dto/`), no ORM objects and no raw dicts from the Steam API. ORM models stay in the repository layer.
- **Exception for plain reading:** if an endpoint only passes on data from the database and has no logic of its own, the web layer may call a read repository directly. As soon as logic is added, a service goes in between.

## 5. Configuration
Two sources, both read only in `settings.py`: environment variables for secrets and the environment, a TOML file for operating values. The exception is `achievements-config`: it reads and writes the file itself with tomlkit to keep its comments. Details for operators: [configuration.md](configuration.md).
- Everything is read **once at startup** at the entry point and handed on. Every entry point reads only the variables it needs.
- Tests hand in their own values, never those from the developer's file.
- There are no default values at runtime. If a required value is missing, the start stops with a message that names the variable or field, never the value.
- Limits on a field catch only what the code cannot work with, no business upper limits. The unit is part of the name (`lock_minutes`).
- Rules of the application (page sizes, limits) stay in the code.

## 6. Types and linting
- The code, tests included, has no Pyright errors and no `ruff check` findings. ruff also fixes the order of imports.
- No code smells, also none that a linter does not find.
- Public functions and methods are fully typed.
- `Any` only at the border to untyped data (e.g. JSON from Steam). There it is turned into own data classes at once.
- Optional values are written as `Optional[X]` instead of `X | None`.

## 7. Errors and logging
- Every component has its own exception classes (e.g. `SteamApiError`). Errors from below are translated instead of passed through.
- No bare `except:` and no silent swallowing of errors.
- **Secrets** (API key, passwords, tokens) never appear in error messages, logs or tracebacks.
- Output goes through `logging`, not `print`, except the output of console commands.
- Points in time are always timezone-aware and in UTC (`datetime.now(UTC)`). In the database: `DateTime(timezone=True)`.

## 8. Tests
- Every component can be tested on its own. In tests, dependencies are replaced by fakes behind the same interface.
- Tests **never** reach real external services such as Steam.
- Database tests run against PostgreSQL in a test container (marker `db`). The schema is built by the real migrations.
- **Frontend:** Vitest, with `*.test.ts` next to the file they test. Tested is logic without a browser, pure functions and composables, no components. Logic that needs a test therefore moves out of the `.vue` file into a `.ts` file of its own. Only the outer border is replaced, e.g. `fetch` with `vi.stubGlobal`.

## 9. Language and comments
- Everything in the repository is in English.
- Code, comments and documentation in the repository never refer to documents outside it.
- Comments explain the **why**, not the what. Comments that say more drag along too many changes:
  - A comment describes only the code right next to it, not what another file does.
  - No lists that are already kept elsewhere (access kinds, error codes, endpoints). There is one source: the code or [api.md](api.md).
  - Docstrings are short, mostly one line. More only for a reason that is not obvious.
  - If a change makes a comment wrong, it is shortened or deleted instead of rewritten.

## 10. Dependencies
- A minimum version gets a comment with its reason.

## 11. Database
- **The database sets the time of storing** with `now()`, not Python: `server_default=func.now()` on insert, an explicit `func.now()` on update (`onupdate` fires only when another column changes). Points in time from outside, such as Steam's unlock time, are stored as ordinary values.
- Every model change comes with an Alembic migration in the same commit. Migrations are numbered (`--rev-id 0002`). Once a migration has run on a database, it is not changed any more.
- **Roles of the web users** come only from migrations, never by hand or by command, so every server has the same roles. A role is never renamed, because the code checks it by its name.
  - No role creates or manages others of its own kind on the web, so `admin` is granted only on the console.
  - Otherwise `admin` has all rights: every check for another role also lets `admin` pass.

## 12. API rules
They hold for all own endpoints under `/api`. What each endpoint takes and returns is in [api.md](api.md).

- **Paths:** resources in the plural, no version in the path, because frontend and backend are shipped together. Accounts are addressed by our internal ID, not by the Steam ID.
- **Analyses** are named `<scope>/stats/<subject>/<measure>`. The scope is the whole database or one object, such as an account or a group; the same analysis has the same name in every scope.
  - The measure names the quantity, not its presentation (a distribution, not a histogram).
  - A filter narrows what is counted. It is not a scope and does not change the measure.
  - **Only known unlocks count:** a game whose achievements were never fetched successfully does not count as 0 %. The answer says how many games are left out for this reason. A game played since its last fetch still counts: unlocks are never lost, so the stored ones are a lower bound.
- **Successful answers:**
  - The data come directly, without an envelope. Field names in `snake_case`.
  - A missing optional value is `null` and is not left out. Empty lists are `[]`.
  - An account that is not public has empty lists and `null` figures for everyone who may not see its data, never `0`, so it is not mistaken for a player without unlocks.
  - Timestamps as ISO 8601 in UTC with `Z`. Numbers as numbers, not strings. Formatting happens only in the browser.
  - Deleting answers `204` without content, unless the answer holds something the caller does not know yet.
- **Errors** all have one format, with a machine-readable code (`ErrorCode`) for which the frontend shows a translated text.
  - The answer holds only the general name of the status and harmless details, never internals.
  - A request that needs the password again answers `403`, not `401`, which would end the session in the frontend.
- **Access:** admin tools need one role per area. The role is checked once for the whole blueprint, not by every endpoint.
- **Lists:** by default the endpoint delivers the whole list, and the browser sorts, filters and searches. A list that can grow beyond a few thousand rows without the user limiting it is paged on the server instead, with the same parameter names everywhere.
- **Types:**
  - Every answer is a frozen DTO class in `api_dto/` with the same field names and nesting as the JSON. Fields that do not belong in an answer get a DTO of their own, not a switch on the field. What is special about a field is described on the field.
  - The frontend has a TypeScript interface of the same name for every DTO, kept by hand.

## 13. Names
Where each kind of module lives is in [architecture.md](architecture.md).

- **A file with one main class is named after it**: `GroupService` is in `group_service.py`.
- **Otherwise it is named after its topic, a fixed ending names its kind** (`_models`, `_repository`, `_service`, `_views`, `_dto`, `_enums`), also in a folder holding only this kind. Modules without a fixed kind (`tasks.py`, `params.py`) have none.
- **No file name occurs twice.** A blueprint has the name of its file without the ending (`groups_views.py` → `groups`).
- A kind gets a subfolder as soon as it has many files and lies next to other kinds.
- **What only a service and its callers need is kept with the service**, not in `core/`. Protocols of adapters live in `core/`, unless they work with API DTOs; then they live with the service that needs them, because `core/` does not import from `api_dto/`.
- Exception classes are in the file of the component that raises them (§7), no `*_errors.py`.
- Fakes in tests are named after their interface (`FakeGameDataApi`).
