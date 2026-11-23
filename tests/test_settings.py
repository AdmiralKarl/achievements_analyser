import pytest

from achievements_analyser.settings import ConfigError, DatabaseSettings, SteamSettings

DB_ENV = {"DB_USER": "steam", "DB_PASSWORD": "p@ss/word", "DB_NAME": "achievements"}


def test_database_settings_build_url_with_defaults() -> None:
    url = DatabaseSettings.from_env(DB_ENV).url

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "steam"
    assert url.password == "p@ss/word"
    assert url.host == "localhost"
    assert url.port == 5432
    assert url.database == "achievements"


def test_database_settings_use_host_and_port() -> None:
    url = DatabaseSettings.from_env({**DB_ENV, "DB_HOST": "db", "DB_PORT": "6543"}).url

    assert (url.host, url.port) == ("db", 6543)


@pytest.mark.parametrize("name", ["DB_USER", "DB_PASSWORD", "DB_NAME"])
def test_missing_database_variable_is_named(name: str) -> None:
    env = {key: value for key, value in DB_ENV.items() if key != name}

    with pytest.raises(ConfigError, match=name):
        DatabaseSettings.from_env(env)


def test_empty_variable_counts_as_missing() -> None:
    with pytest.raises(ConfigError, match="DB_PASSWORD"):
        DatabaseSettings.from_env({**DB_ENV, "DB_PASSWORD": ""})


@pytest.mark.parametrize("port", ["abc", "0", "70000", "-1"])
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
