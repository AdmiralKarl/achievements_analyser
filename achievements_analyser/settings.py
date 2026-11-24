"""Settings from environment variables, read once at an entry point (CONVENTIONS.md §5).

This is the only module that reads the environment. Each entry point builds the settings objects it needs
and passes them on: the CLI and the migrations need the database, `sync-account` also needs Steam,
the web app needs the database and WebSettings.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import ClassVar, Final, Optional, Self

from dotenv import load_dotenv
from sqlalchemy import URL

# .env next to compose.yaml, i.e. the repository root
ENV_FILE: Final = Path(__file__).resolve().parents[1] / ".env"
# Output of `npm run build` / `npm run watch` in the repository; FRONTEND_DIST overrides it (e.g. in Docker)
DEFAULT_FRONTEND_DIR: Final = Path(__file__).resolve().parents[1] / "frontend" / "dist"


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


def _require(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise ConfigError(f"Environment variable {name} is not set")
    return value


@dataclass(frozen=True, slots=True)
class DatabaseSettings:
    # URL hides the password in repr() and str(), so the settings can show up in logs safely
    url: URL

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> Self:
        env = _environment(env)
        # URL.create escapes special characters in the password, unlike an f-string
        return cls(
            url=URL.create(
                drivername="postgresql+psycopg",
                username=_require(env, "DB_USER"),
                password=_require(env, "DB_PASSWORD"),
                host=_require(env, "DB_HOST"),
                port=cls._port(_require(env, "DB_PORT")),
                database=_require(env, "DB_NAME"),
            )
        )

    @staticmethod
    def _port(value: str) -> int:
        if not value.isdigit() or not 0 < int(value) < 65536:
            raise ConfigError("Environment variable DB_PORT is not a port number")
        return int(value)


@dataclass(frozen=True, slots=True)
class SteamSettings:
    # repr=False: the key must never end up in logs or tracebacks (CONVENTIONS.md §7)
    api_key: str = field(repr=False)

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> Self:
        return cls(api_key=_require(_environment(env), "STEAM_API_KEY"))


@dataclass(frozen=True, slots=True)
class WebSettings:
    # repr=False: both sign the session cookies; whoever knows them can forge a login (CONVENTIONS.md §7)
    secret_key: str = field(repr=False)
    password_salt: str = field(repr=False)
    # False only for local development without HTTPS; then the browser sends cookies over plain HTTP
    secure_cookies: bool
    # The built frontend (index.html and assets/) that Flask serves
    frontend_dir: Path = DEFAULT_FRONTEND_DIR

    # Shorter values are too easy to guess; secrets.token_urlsafe(48) gives 64 characters
    MIN_SECRET_LENGTH: ClassVar[Final] = 32

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> Self:
        env = _environment(env)
        return cls(
            secret_key=cls._secret(env, "SECRET_KEY"),
            password_salt=cls._secret(env, "SECURITY_PASSWORD_SALT"),
            secure_cookies=cls._bool(env, "SECURE_COOKIES"),
            frontend_dir=Path(env.get("FRONTEND_DIST") or DEFAULT_FRONTEND_DIR),
        )

    @classmethod
    def _secret(cls, env: Mapping[str, str], name: str) -> str:
        value = _require(env, name)
        if len(value) < cls.MIN_SECRET_LENGTH:
            raise ConfigError(f"Environment variable {name} must be at least {cls.MIN_SECRET_LENGTH} characters long")
        return value

    @staticmethod
    def _bool(env: Mapping[str, str], name: str) -> bool:
        # Only these two spellings: a typo must not silently switch secure cookies off
        value = _require(env, name)
        if value not in ("true", "false"):
            raise ConfigError(f"Environment variable {name} must be true or false")
        return value == "true"
