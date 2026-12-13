"""Shared helpers for the task queue tests."""

from pathlib import Path
from typing import Final

import msgspec
import tomlkit

from tests.web.web_testing import TEST_CONFIG

# Nothing listens there: building an app must not connect anywhere
REDIS_ENV: Final = {"REDIS_HOST": "127.0.0.1", "REDIS_PORT": "1"}
STEAM_ENV: Final = {"STEAM_API_KEY": "not-a-key"}
DATABASE_ENV: Final = {"DB_HOST": "127.0.0.1", "DB_PORT": "1", "DB_USER": "u", "DB_PASSWORD": "p", "DB_NAME": "d"}
LOG_ENV: Final = {"LOG_LEVEL": "INFO"}


def config_file(tmp_path: Path) -> dict[str, str]:
    """CONFIG_FILE pointing to TEST_CONFIG, never the developer's file."""
    path = tmp_path / "config.toml"
    # tomlkit: msgspec.toml.encode needs another package
    path.write_text(tomlkit.dumps(msgspec.to_builtins(TEST_CONFIG)), encoding="utf-8")
    return {"CONFIG_FILE": str(path)}
