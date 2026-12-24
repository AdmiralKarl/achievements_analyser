from pathlib import Path

import pytest

from achievements_analyser.settings import (
    DEFAULT_FRONTEND_DIR,
    AppConfig,
    ConfigError,
    DatabaseEnv,
    LogEnv,
    LoginConfig,
    PercentageSyncConfig,
    RedisEnv,
    SteamApiConfig,
    SteamEnv,
    SyncConfig,
    WebConfig,
    WebEnv,
)

DB_ENV = {"DB_HOST": "db", "DB_PORT": "6543", "DB_USER": "steam", "DB_PASSWORD": "p@ss/word", "DB_NAME": "achievements"}


def test_database_settings_build_url() -> None:
    url = DatabaseEnv.from_env(DB_ENV).url

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "steam"
    assert url.password == "p@ss/word"
    assert url.host == "db"
    assert url.port == 6543
    assert url.database == "achievements"


@pytest.mark.parametrize("name", ["DB_HOST", "DB_PORT", "DB_USER", "DB_PASSWORD", "DB_NAME"])
def test_missing_database_variable_is_named(name: str) -> None:
    env = {key: value for key, value in DB_ENV.items() if key != name}

    with pytest.raises(ConfigError, match=name):
        DatabaseEnv.from_env(env)


def test_empty_variable_counts_as_missing() -> None:
    with pytest.raises(ConfigError, match="DB_PASSWORD"):
        DatabaseEnv.from_env({**DB_ENV, "DB_PASSWORD": ""})


@pytest.mark.parametrize("port", ["abc", "0", "70000", "-1", "²"])
def test_invalid_port_is_rejected(port: str) -> None:
    with pytest.raises(ConfigError, match="DB_PORT"):
        DatabaseEnv.from_env({**DB_ENV, "DB_PORT": port})


def test_password_does_not_show_in_repr() -> None:
    assert "p@ss/word" not in repr(DatabaseEnv.from_env(DB_ENV))


def test_steam_settings_read_the_key() -> None:
    assert SteamEnv.from_env({"STEAM_API_KEY": "secret-key"}).api_key == "secret-key"


def test_steam_key_does_not_show_in_repr() -> None:
    assert "secret-key" not in repr(SteamEnv.from_env({"STEAM_API_KEY": "secret-key"}))


def test_missing_steam_key_is_named() -> None:
    with pytest.raises(ConfigError, match="STEAM_API_KEY"):
        SteamEnv.from_env({})


def test_redis_settings_build_url() -> None:
    assert RedisEnv.from_env({"REDIS_HOST": "redis", "REDIS_PORT": "6380"}).url == "redis://redis:6380/0"


@pytest.mark.parametrize("name", ["REDIS_HOST", "REDIS_PORT"])
def test_missing_redis_variable_is_named(name: str) -> None:
    env = {"REDIS_HOST": "redis", "REDIS_PORT": "6380"}
    del env[name]

    with pytest.raises(ConfigError, match=name):
        RedisEnv.from_env(env)


@pytest.mark.parametrize("level", ["DEBUG", "INFO", "WARNING", "ERROR"])
def test_log_level_is_read(level: str) -> None:
    assert LogEnv.from_env({"LOG_LEVEL": level}).level == level


@pytest.mark.parametrize("level", ["info", "Warning", "CRITICAL", "10"])
def test_other_log_level_is_named_without_its_value(level: str) -> None:
    with pytest.raises(ConfigError, match="LOG_LEVEL") as error:
        LogEnv.from_env({"LOG_LEVEL": level})

    assert level not in str(error.value)


def test_missing_log_level_is_named() -> None:
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        LogEnv.from_env({})


WEB_ENV = {"SECRET_KEY": "k" * 32, "SECURITY_PASSWORD_SALT": "s" * 32, "SECURE_COOKIES": "true"}


def test_web_settings_are_read() -> None:
    settings = WebEnv.from_env(WEB_ENV)

    assert (settings.secret_key, settings.password_salt, settings.secure_cookies) == ("k" * 32, "s" * 32, True)
    assert WebEnv.from_env({**WEB_ENV, "SECURE_COOKIES": "false"}).secure_cookies is False


def test_frontend_dir_defaults_to_the_build_in_the_repository() -> None:
    assert WebEnv.from_env(WEB_ENV).frontend_dir == DEFAULT_FRONTEND_DIR
    assert DEFAULT_FRONTEND_DIR.parts[-2:] == ("frontend", "dist")
    assert WebEnv.from_env({**WEB_ENV, "FRONTEND_DIST": "/srv/frontend"}).frontend_dir == Path("/srv/frontend")


def test_relative_frontend_dir_becomes_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    assert WebEnv.from_env({**WEB_ENV, "FRONTEND_DIST": "build/dist"}).frontend_dir == tmp_path / "build" / "dist"


@pytest.mark.parametrize("name", ["SECRET_KEY", "SECURITY_PASSWORD_SALT", "SECURE_COOKIES"])
def test_missing_web_variable_is_named(name: str) -> None:
    env = {key: value for key, value in WEB_ENV.items() if key != name}

    with pytest.raises(ConfigError, match=name):
        WebEnv.from_env(env)


@pytest.mark.parametrize("name", ["SECRET_KEY", "SECURITY_PASSWORD_SALT"])
def test_short_secret_is_rejected(name: str) -> None:
    with pytest.raises(ConfigError, match=name):
        WebEnv.from_env({**WEB_ENV, name: "x" * 31})


@pytest.mark.parametrize("value", ["True", "1", "yes", "ture"])
def test_secure_cookies_accepts_only_true_or_false(value: str) -> None:
    with pytest.raises(ConfigError, match="SECURE_COOKIES"):
        WebEnv.from_env({**WEB_ENV, "SECURE_COOKIES": value})


def test_web_secrets_do_not_show_in_repr() -> None:
    text = repr(WebEnv.from_env(WEB_ENV))

    assert "k" * 32 not in text
    assert "s" * 32 not in text


LOGIN_TOML = "[login]\nmax_failures = 3\nlock_minutes = 20\nreauth_minutes = 7\n"
STEAM_TOML = "[steam]\ncalls_per_second = 2.5\ndaily_warning = 1000\n"
SYNC_TOML = (
    "[sync]\ninterval_hours = 12\ngame_max_age_days = 5\nskip_max_age_days = 20\nunlocks_max_age_days = 25\nhistory_days = 60\n"
)
PERCENTAGE_SYNC_TOML = "[percentage_sync]\ninterval_minutes = 30\ndelta_hours = 12\nhistory_days = 3\n"
WEB_TOML = "[web]\nstatement_timeout_seconds = 20\nprogress_uncertain_points = 8\n"
CONFIG_TOML = LOGIN_TOML + STEAM_TOML + SYNC_TOML + PERCENTAGE_SYNC_TOML + WEB_TOML


def _config_file(tmp_path: Path, text: str) -> dict[str, str]:
    path = tmp_path / "config.toml"
    path.write_text(text, encoding="utf-8")
    return {"CONFIG_FILE": str(path)}


def test_config_file_is_read(tmp_path: Path) -> None:
    config = AppConfig.from_env(_config_file(tmp_path, CONFIG_TOML))

    assert config == AppConfig(
        login=LoginConfig(max_failures=3, lock_minutes=20, reauth_minutes=7),
        steam=SteamApiConfig(calls_per_second=2.5, daily_warning=1000),
        sync=SyncConfig(interval_hours=12, game_max_age_days=5, skip_max_age_days=20, unlocks_max_age_days=25, history_days=60),
        percentage_sync=PercentageSyncConfig(interval_minutes=30, delta_hours=12, history_days=3),
        web=WebConfig(statement_timeout_seconds=20, progress_uncertain_points=8),
    )


@pytest.mark.parametrize("env", [{}, {"CONFIG_FILE": ""}])
def test_missing_config_file_variable_is_named(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError, match="CONFIG_FILE"):
        AppConfig.from_env(env)


def test_missing_config_file_names_the_command(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="achievements-config update"):
        AppConfig.from_env({"CONFIG_FILE": str(tmp_path / "missing.toml")})


def test_missing_field_is_named_with_the_command(tmp_path: Path) -> None:
    env = _config_file(tmp_path, CONFIG_TOML.replace("lock_minutes = 20\n", ""))

    with pytest.raises(ConfigError, match=r"lock_minutes.*achievements-config check"):
        AppConfig.from_env(env)


@pytest.mark.parametrize("text", [LOGIN_TOML + "lock_minute = 20\n" + STEAM_TOML, CONFIG_TOML + "[logins]\n"])
def test_unknown_field_or_section_is_rejected(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError, match="unknown field"):
        AppConfig.from_env(_config_file(tmp_path, text))


@pytest.mark.parametrize("value", ["0", "-4", '"15"', "1.5"])
def test_invalid_value_is_rejected_without_showing_it(tmp_path: Path, value: str) -> None:
    env = _config_file(tmp_path, CONFIG_TOML.replace("lock_minutes = 20", f"lock_minutes = {value}"))

    with pytest.raises(ConfigError, match=r"\$\.login\.lock_minutes") as error:
        AppConfig.from_env(env)
    assert value not in str(error.value)


def test_broken_toml_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Invalid config file"):
        AppConfig.from_env(_config_file(tmp_path, "[login\n"))


def test_whole_calls_per_second_are_accepted(tmp_path: Path) -> None:
    env = _config_file(tmp_path, CONFIG_TOML.replace("calls_per_second = 2.5", "calls_per_second = 2"))

    assert AppConfig.from_env(env).steam.calls_per_second == 2


@pytest.mark.parametrize("value", ["0", "-1.0"])
def test_calls_per_second_must_be_positive(tmp_path: Path, value: str) -> None:
    env = _config_file(tmp_path, CONFIG_TOML.replace("calls_per_second = 2.5", f"calls_per_second = {value}"))

    with pytest.raises(ConfigError, match=r"\$\.steam\.calls_per_second"):
        AppConfig.from_env(env)
