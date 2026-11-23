"""Settings from environment variables, read once at an entry point (CONVENTIONS.md §5).

This is the only module that reads the environment. Each entry point builds the settings objects it needs
and passes them on: the CLI and the migrations need the database, `sync-account` also needs Steam.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import ClassVar, Final, Optional, Self

from sqlalchemy import URL


class ConfigError(Exception):
    """A setting is missing or invalid. The message names the variable, never its value."""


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

    # ClassVar keeps the constants out of the dataclass fields
    DEFAULT_HOST: ClassVar[Final] = "localhost"
    DEFAULT_PORT: ClassVar[Final] = 5432

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> Self:
        env = _environment(env)
        # URL.create escapes special characters in the password, unlike an f-string
        return cls(
            url=URL.create(
                drivername="postgresql+psycopg",
                username=_require(env, "DB_USER"),
                password=_require(env, "DB_PASSWORD"),
                host=env.get("DB_HOST") or cls.DEFAULT_HOST,
                port=cls._port(env.get("DB_PORT")),
                database=_require(env, "DB_NAME"),
            )
        )

    @classmethod
    def _port(cls, value: Optional[str]) -> int:
        if not value:
            return cls.DEFAULT_PORT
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
