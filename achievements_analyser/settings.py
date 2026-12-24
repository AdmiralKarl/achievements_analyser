"""Settings from environment variables and the config file, read once at an entry point and passed on (docs/conventions.md §5).

This is the only module that reads the environment and the config file.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, ClassVar, Final, Optional, Self

import msgspec
import msgspec.toml
from dotenv import load_dotenv
from msgspec import Meta, Struct
from sqlalchemy import URL

# .env next to compose.yaml, i.e. the repository root
ENV_FILE: Final = Path(__file__).resolve().parents[1] / ".env"
# Output of `npm run build` / `npm run watch` in the repository; FRONTEND_DIST overrides it (e.g. in Docker)
DEFAULT_FRONTEND_DIR: Final = Path(__file__).resolve().parents[1] / "frontend" / "dist"

# Shorter values are too easy to guess; secrets.token_urlsafe(48) gives 64 characters
type Secret = Annotated[str, Meta(min_length=32)]


class ConfigError(Exception):
    """A setting is missing or invalid. The message names the variable or field, never its value."""


def load_env_file() -> None:
    """Load .env into the process environment. Called by the entry points before reading any settings.

    Variables already set in the shell win over .env, same as with docker compose.
    """
    load_dotenv(ENV_FILE)


def _environment(env: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    # Tests pass their own mapping instead of changing the process environment
    return os.environ if env is None else env


def _require(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise ConfigError(f"Environment variable {name} is not set")
    return value


def _decode_path(type_: type, value: Any) -> Any:
    if type_ is Path and isinstance(value, str):
        # Absolute: send_from_directory would resolve a relative path against the package, not the current folder
        return Path(value).resolve()
    # msgspec's signal for "type not handled here": only a new field of another type gets here
    raise NotImplementedError


class _EnvGroup(Struct, frozen=True):
    """A group of environment variables; the field names map to the variables with `rename`."""

    # Left out of repr(), so the settings can show up in logs and tracebacks (docs/conventions.md §7)
    SECRETS: ClassVar[frozenset[str]] = frozenset()

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> Self:
        env = _environment(env)
        values: dict[str, str] = {}
        for field in msgspec.structs.fields(cls):
            value = env.get(field.encode_name)
            # An empty variable counts as missing
            if not value:
                continue
            # msgspec would also take True, 1 or 0; only these two, so no other spelling switches secure cookies off
            if field.type is bool and value not in ("true", "false"):
                raise ConfigError(f"Environment variable {field.encode_name} must be true or false")
            values[field.encode_name] = value
        try:
            # strict=False turns the strings into numbers and booleans
            return msgspec.convert(values, cls, strict=False, dec_hook=_decode_path)
        except msgspec.ValidationError as error:
            raise ConfigError(f"Invalid environment: {error}") from error

    def __repr__(self) -> str:
        shown = (f"{name}={getattr(self, name)!r}" for name in self.__struct_fields__ if name not in self.SECRETS)
        return f"{type(self).__name__}({', '.join(shown)})"


class DatabaseEnv(
    _EnvGroup,
    frozen=True,
    rename={"host": "DB_HOST", "port": "DB_PORT", "user": "DB_USER", "password": "DB_PASSWORD", "name": "DB_NAME"},
):
    host: str
    port: Annotated[int, Meta(ge=1, le=65535)]
    user: str
    password: str
    name: str

    SECRETS: ClassVar[frozenset[str]] = frozenset({"password"})

    @property
    def url(self) -> URL:
        # URL.create escapes special characters in the password, unlike an f-string; repr() and str() hide it
        return URL.create(
            drivername="postgresql+psycopg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
        )


class SteamEnv(_EnvGroup, frozen=True, rename={"api_key": "STEAM_API_KEY"}):
    api_key: str

    SECRETS: ClassVar[frozenset[str]] = frozenset({"api_key"})


class WebEnv(
    _EnvGroup,
    frozen=True,
    rename={
        "secret_key": "SECRET_KEY",
        "password_salt": "SECURITY_PASSWORD_SALT",
        "secure_cookies": "SECURE_COOKIES",
        "frontend_dir": "FRONTEND_DIST",
    },
):
    # Both sign the session cookies; whoever knows them can forge a login
    secret_key: Secret
    password_salt: Secret
    # False only for local development without HTTPS; then the browser sends cookies over plain HTTP
    secure_cookies: bool
    # The built frontend (index.html and assets/) that Flask serves
    frontend_dir: Path = DEFAULT_FRONTEND_DIR

    SECRETS: ClassVar[frozenset[str]] = frozenset({"secret_key", "password_salt"})


class RedisEnv(_EnvGroup, frozen=True, rename={"host": "REDIS_HOST", "port": "REDIS_PORT"}):

    host: str
    port: Annotated[int, Meta(ge=1, le=65535)]

    @property
    def url(self) -> str:
        return f"redis://{self.host}:{self.port}/0"


class LogEnv(_EnvGroup, frozen=True, rename={"level": "LOG_LEVEL"}):
    LEVELS: ClassVar[tuple[str, ...]] = ("DEBUG", "INFO", "WARNING", "ERROR")

    level: str

    def __post_init__(self) -> None:
        # Checked here instead of with a Literal: msgspec's message would repeat the value
        if self.level not in self.LEVELS:
            raise ConfigError(f"Environment variable LOG_LEVEL must be one of {', '.join(self.LEVELS)}")


def config_file_path(env: Optional[Mapping[str, str]] = None) -> Path:
    """Where the config file is: CONFIG_FILE, the same for every entry point and achievements-config."""
    return Path(_require(_environment(env), "CONFIG_FILE"))


class LoginConfig(Struct, frozen=True, forbid_unknown_fields=True):
    max_failures: Annotated[
        int, Meta(ge=1, description="Wrong passwords in a row that lock an account", extra={"recommended": 5})
    ]
    lock_minutes: Annotated[
        int, Meta(ge=1, description="How long a locked account stays locked", extra={"recommended": 15})
    ]
    reauth_minutes: Annotated[
        int,
        Meta(
            ge=1,
            description="How long after entering the password sensitive changes need no new prompt",
            extra={"recommended": 10},
        ),
    ]


class SteamApiConfig(Struct, frozen=True, forbid_unknown_fields=True):
    calls_per_second: Annotated[
        float,
        # Steam allows 100,000 calls a day per key; 1 per second stays below with 86,400
        Meta(gt=0, description="Calls to the Steam Web API per second, shared by all workers", extra={"recommended": 1.0}),
    ]
    daily_warning: Annotated[
        int,
        Meta(ge=1, description="Calls on one day (UTC) from which a warning is logged", extra={"recommended": 80_000}),
    ]


class SyncConfig(Struct, frozen=True, forbid_unknown_fields=True):
    interval_hours: Annotated[
        int,
        Meta(ge=1, description="Hours after a successful sync until an account is synced again", extra={"recommended": 24}),
    ]
    game_max_age_days: Annotated[
        int,
        Meta(ge=1, description="Days after which a sync fetches a game's data again", extra={"recommended": 7}),
    ]
    skip_max_age_days: Annotated[
        int,
        Meta(ge=1, description="Days after which a sync tries an app again that the import skipped", extra={"recommended": 30}),
    ]
    unlocks_max_age_days: Annotated[
        int,
        Meta(
            ge=1,
            description="Days after which a sync fetches the unlocks of a game again, even if its playtime is unchanged",
            extra={"recommended": 30},
        ),
    ]
    history_days: Annotated[
        int,
        Meta(ge=1, description="Days the sync table keeps a sync after it ended", extra={"recommended": 90}),
    ]


class PercentageSyncConfig(Struct, frozen=True, forbid_unknown_fields=True):
    interval_minutes: Annotated[
        int,
        Meta(ge=1, description="Minutes between two runs that fetch global percentages", extra={"recommended": 60}),
    ]
    delta_hours: Annotated[
        int,
        Meta(ge=1, description="Hours between two fetches of the same game", extra={"recommended": 24}),
    ]
    history_days: Annotated[
        int,
        Meta(ge=1, description="Days the sync table keeps a run without failures after it ended", extra={"recommended": 7}),
    ]


class WebConfig(Struct, frozen=True, forbid_unknown_fields=True):
    statement_timeout_seconds: Annotated[
        int,
        Meta(
            ge=1,
            description="Longest a database query of the web app may run before PostgreSQL cancels it",
            extra={"recommended": 15},
        ),
    ]
    progress_uncertain_points: Annotated[
        int,
        Meta(
            ge=0,
            description="Percentage points a completion of the past may be off before it is shown as uncertain",
            extra={"recommended": 5},
        ),
    ]


class AppConfig(Struct, frozen=True, forbid_unknown_fields=True):
    """The config file. Every field is required; the recommended values are only for achievements-config."""

    login: LoginConfig
    steam: SteamApiConfig
    sync: SyncConfig
    percentage_sync: PercentageSyncConfig
    web: WebConfig

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> Self:
        return cls.load(config_file_path(env))

    @classmethod
    def load(cls, path: Path) -> Self:
        try:
            data = path.read_bytes()
        except FileNotFoundError as error:
            raise ConfigError("The file named by CONFIG_FILE does not exist; create it with: achievements-config update") from error
        except OSError as error:
            raise ConfigError("The file named by CONFIG_FILE cannot be read") from error
        try:
            return msgspec.toml.decode(data, type=cls)
        except msgspec.ValidationError as error:
            raise ConfigError(f"Invalid config file: {error}; details with: achievements-config check") from error
        except msgspec.DecodeError as error:
            raise ConfigError(f"Invalid config file: {error}") from error
