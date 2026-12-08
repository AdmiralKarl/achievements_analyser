"""Settings from environment variables, read once at an entry point and passed on (CONVENTIONS.md §5).

This is the only module that reads the environment.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, ClassVar, Final, Optional, Self

import msgspec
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
    """A setting is missing or invalid. The message names the variable, never its value."""


def load_env_file() -> None:
    """Load .env into the process environment. Called by the entry points before reading any settings.

    Variables already set in the shell win over .env, same as with docker compose.
    """
    load_dotenv(ENV_FILE)


def _environment(env: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    # Tests pass their own mapping instead of changing the process environment
    return os.environ if env is None else env


def _decode_path(type_: type, value: Any) -> Any:
    if type_ is Path and isinstance(value, str):
        # Absolute: send_from_directory would resolve a relative path against the package, not the current folder
        return Path(value).resolve()
    # msgspec's signal for "type not handled here": only a new field of another type gets here
    raise NotImplementedError


class _EnvSettings(Struct, frozen=True):
    """A group of environment variables; the field names map to the variables with `rename`."""

    # Left out of repr(), so the settings can show up in logs and tracebacks (CONVENTIONS.md §7)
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


class DatabaseSettings(
    _EnvSettings,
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


class SteamSettings(_EnvSettings, frozen=True, rename={"api_key": "STEAM_API_KEY"}):
    api_key: str

    SECRETS: ClassVar[frozenset[str]] = frozenset({"api_key"})


class WebSettings(
    _EnvSettings,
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
