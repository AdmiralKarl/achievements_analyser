from pathlib import Path

import pytest

from achievements_analyser.settings import (
    DEFAULT_FRONTEND_DIR,
    ConfigError,
    DatabaseSettings,
    SteamSettings,
    WebSettings,
)

DB_ENV = {"DB_HOST": "db", "DB_PORT": "6543", "DB_USER": "steam", "DB_PASSWORD": "p@ss/word", "DB_NAME": "achievements"}


def test_database_settings_build_url() -> None:
    url = DatabaseSettings.from_env(DB_ENV).url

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
        DatabaseSettings.from_env(env)


def test_empty_variable_counts_as_missing() -> None:
    with pytest.raises(ConfigError, match="DB_PASSWORD"):
        DatabaseSettings.from_env({**DB_ENV, "DB_PASSWORD": ""})


@pytest.mark.parametrize("port", ["abc", "0", "70000", "-1", "²"])
def test_invalid_port_is_rejected(port: str) -> None:
    with pytest.raises(ConfigError, match="DB_PORT"):
        DatabaseSettings.from_env({**DB_ENV, "DB_PORT": port})


def test_password_does_not_show_in_repr() -> None:
    assert "p@ss/word" not in repr(DatabaseSettings.from_env(DB_ENV))


def test_steam_settings_read_the_key() -> None:
    assert SteamSettings.from_env({"STEAM_API_KEY": "secret-key"}).api_key == "secret-key"


def test_steam_key_does_not_show_in_repr() -> None:
    assert "secret-key" not in repr(SteamSettings.from_env({"STEAM_API_KEY": "secret-key"}))


def test_missing_steam_key_is_named() -> None:
    with pytest.raises(ConfigError, match="STEAM_API_KEY"):
        SteamSettings.from_env({})


WEB_ENV = {"SECRET_KEY": "k" * 32, "SECURITY_PASSWORD_SALT": "s" * 32, "SECURE_COOKIES": "true"}


def test_web_settings_are_read() -> None:
    settings = WebSettings.from_env(WEB_ENV)

    assert (settings.secret_key, settings.password_salt, settings.secure_cookies) == ("k" * 32, "s" * 32, True)
    assert WebSettings.from_env({**WEB_ENV, "SECURE_COOKIES": "false"}).secure_cookies is False


def test_frontend_dir_defaults_to_the_build_in_the_repository() -> None:
    assert WebSettings.from_env(WEB_ENV).frontend_dir == DEFAULT_FRONTEND_DIR
    assert DEFAULT_FRONTEND_DIR.parts[-2:] == ("frontend", "dist")
    assert WebSettings.from_env({**WEB_ENV, "FRONTEND_DIST": "/srv/frontend"}).frontend_dir == Path("/srv/frontend")


def test_relative_frontend_dir_becomes_absolute(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)

    assert WebSettings.from_env({**WEB_ENV, "FRONTEND_DIST": "build/dist"}).frontend_dir == tmp_path / "build" / "dist"


@pytest.mark.parametrize("name", ["SECRET_KEY", "SECURITY_PASSWORD_SALT", "SECURE_COOKIES"])
def test_missing_web_variable_is_named(name: str) -> None:
    env = {key: value for key, value in WEB_ENV.items() if key != name}

    with pytest.raises(ConfigError, match=name):
        WebSettings.from_env(env)


@pytest.mark.parametrize("name", ["SECRET_KEY", "SECURITY_PASSWORD_SALT"])
def test_short_secret_is_rejected(name: str) -> None:
    with pytest.raises(ConfigError, match=name):
        WebSettings.from_env({**WEB_ENV, name: "x" * 31})


@pytest.mark.parametrize("value", ["True", "1", "yes", "ture"])
def test_secure_cookies_accepts_only_true_or_false(value: str) -> None:
    with pytest.raises(ConfigError, match="SECURE_COOKIES"):
        WebSettings.from_env({**WEB_ENV, "SECURE_COOKIES": value})


def test_web_secrets_do_not_show_in_repr() -> None:
    text = repr(WebSettings.from_env(WEB_ENV))

    assert "k" * 32 not in text
    assert "s" * 32 not in text
