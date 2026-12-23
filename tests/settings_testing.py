"""Settings for tests of every package: never the developer's config file or environment."""

from pathlib import Path
from typing import Final

import msgspec
import tomlkit

from achievements_analyser.settings import (
    AppConfig,
    LoginConfig,
    PercentageSyncConfig,
    SteamApiConfig,
    SyncConfig,
    WebConfig,
    WebEnv,
)

# Plain HTTP in tests, so the cookies must work without Secure
TEST_WEB_ENV: Final = WebEnv(secret_key="k" * 32, password_salt="s" * 32, secure_cookies=False)
# Never the developer's config file, so the tests do not depend on it
TEST_CONFIG: Final = AppConfig(
    login=LoginConfig(max_failures=5, lock_minutes=15, reauth_minutes=10),
    steam=SteamApiConfig(calls_per_second=1.0, daily_warning=80_000),
    sync=SyncConfig(interval_hours=24, game_max_age_days=7, skip_max_age_days=30, unlocks_max_age_days=30, history_days=90),
    percentage_sync=PercentageSyncConfig(interval_minutes=60, delta_hours=24, history_days=7),
    web=WebConfig(statement_timeout_seconds=15, progress_uncertain_points=5),
)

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
