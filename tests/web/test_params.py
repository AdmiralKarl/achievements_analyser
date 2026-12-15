"""The small parameter helpers of web/params.py, in a request context without a database."""

from collections.abc import Callable
from datetime import date
from typing import Optional

import pytest
from flask import Flask

from achievements_analyser.web.errors import ApiError
from achievements_analyser.web.params import (
    MAX_FILTER_ACCOUNTS,
    MAX_ID,
    cap_param,
    choice_param,
    date_param,
    flag_param,
    game_filter_param,
    id_param,
    ids_param,
    limit_param,
    optional_int_param,
    page_params,
    search_param,
    time_zone_param,
)
from achievements_analyser.web.time_zones import TimeZones


def _read[T](app: Flask, query: str, reader: Callable[[], T]) -> T:
    with app.test_request_context(f"/?{query}"):
        return reader()


def _rejected(app: Flask, query: str, reader: Callable[[], object]) -> str:
    with app.test_request_context(f"/?{query}"), pytest.raises(ApiError) as caught:
        reader()
    assert caught.value.status == 400
    return caught.value.details["parameter"]


@pytest.mark.parametrize(("query", "expected"), [("", None), ("app_id=620", 620), (f"app_id={MAX_ID}", MAX_ID)])
def test_id_param(offline_app: Flask, query: str, expected: Optional[int]) -> None:
    assert _read(offline_app, query, lambda: id_param("app_id")) == expected


@pytest.mark.parametrize("value", ["x", "-1", "1.5", "", "²", f"{MAX_ID + 1}", "1" * 40])
def test_id_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"app_id={value}", lambda: id_param("app_id")) == "app_id"


def test_ids_param(offline_app: Flask) -> None:
    assert _read(offline_app, f"members=7,8,{MAX_ID}", lambda: ids_param("members")) == [7, 8, MAX_ID]


@pytest.mark.parametrize("query", ["", "members=", "members=7,", "members=7, 8", "members=7,x", f"members=7,{MAX_ID + 1}"])
def test_ids_param_rejects(offline_app: Flask, query: str) -> None:
    assert _rejected(offline_app, query, lambda: ids_param("members")) == "members"


@pytest.mark.parametrize(
    ("query", "expected"), [("q=abc", "abc"), ("q=%20a%20%20b%09", "a b"), ("q=%C3%A4%C3%B6%C3%BC", "äöü"), (f"q={'a' * 10}", "a" * 10)]
)
def test_search_param(offline_app: Flask, query: str, expected: str) -> None:
    assert _read(offline_app, query, lambda: search_param("q", 3, 10)) == expected


@pytest.mark.parametrize("query", ["", "q=", "q=ab", "q=%20ab%20", f"q={'a' * 11}", "q=ab%00c"])
def test_search_param_rejects(offline_app: Flask, query: str) -> None:
    assert _rejected(offline_app, query, lambda: search_param("q", 3, 10)) == "q"


def test_page_params(offline_app: Flask) -> None:
    assert _read(offline_app, "", lambda: page_params(50, 100)) == (1, 50)
    assert _read(offline_app, "page=3&page_size=100", lambda: page_params(50, 100)) == (3, 100)


@pytest.mark.parametrize(("query", "parameter"), [("page=0", "page"), ("page=x", "page"), ("page_size=0", "page_size"), ("page_size=101", "page_size")])
def test_page_params_reject(offline_app: Flask, query: str, parameter: str) -> None:
    assert _rejected(offline_app, query, lambda: page_params(50, 100)) == parameter


def test_limit_param(offline_app: Flask) -> None:
    assert _read(offline_app, "", lambda: limit_param(100, 200)) == 100
    assert _read(offline_app, "limit=200", lambda: limit_param(100, 200)) == 200
    assert _rejected(offline_app, "limit=201", lambda: limit_param(100, 200)) == "limit"


@pytest.mark.parametrize(("query", "default", "expected"), [("", 3, 3), ("", None, None), ("per_game=all", 3, None), ("per_game=5", None, 5)])
def test_cap_param(offline_app: Flask, query: str, default: Optional[int], expected: Optional[int]) -> None:
    assert _read(offline_app, query, lambda: cap_param("per_game", default)) == expected


@pytest.mark.parametrize("value", ["0", "1001", "ALL", "-3", ""])
def test_cap_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"per_game={value}", lambda: cap_param("per_game", 3)) == "per_game"


def test_choice_param(offline_app: Flask) -> None:
    assert _read(offline_app, "", lambda: choice_param("games", ("started", "all"), "started")) == "started"
    assert _read(offline_app, "games=all", lambda: choice_param("games", ("started", "all"), "started")) == "all"
    assert _rejected(offline_app, "games=some", lambda: choice_param("games", ("started", "all"), "started")) == "games"


@pytest.mark.parametrize(("query", "expected"), [("", False), ("beta=0", False), ("beta=false", False), ("beta=1", True), ("beta=true", True)])
def test_flag_param(offline_app: Flask, query: str, expected: bool) -> None:
    assert _read(offline_app, query, lambda: flag_param("beta")) is expected


def test_flag_param_rejects(offline_app: Flask) -> None:
    assert _rejected(offline_app, "beta=yes", lambda: flag_param("beta")) == "beta"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("", "UTC"),
        ("tz=Europe/Berlin", "Europe/Berlin"),
        ("tz=Etc/GMT%2B5", "Etc/GMT+5"),
        ("tz=Europe/Kiev", "Europe/Kyiv"),
        ("tz=Asia/Calcutta", "Asia/Kolkata"),
    ],
)
def test_time_zone_param(offline_app: Flask, query: str, expected: str) -> None:
    assert _read(offline_app, query, lambda: time_zone_param(TimeZones(), lambda name: name == expected)) == expected


@pytest.mark.parametrize("value", ["", "Europe", "Europe/Nowhere", "europe/berlin", "../../etc/passwd", "right/Europe/Berlin", "CET-1CEST", "%00"])
def test_time_zone_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"tz={value}", lambda: time_zone_param(TimeZones(), lambda _name: True)) == "tz"


def test_time_zone_param_rejects_what_the_database_does_not_know(offline_app: Flask) -> None:
    assert _rejected(offline_app, "tz=Europe/Berlin", lambda: time_zone_param(TimeZones(), lambda _name: False)) == "tz"


def test_time_zone_param_asks_the_database_once_per_known_zone(offline_app: Flask) -> None:
    time_zones, asked = TimeZones(), list[str]()

    def known_to_database(name: str) -> bool:
        asked.append(name)
        return name != "Europe/Paris"

    def read() -> str:
        return time_zone_param(time_zones, known_to_database)

    assert [_read(offline_app, "tz=Europe/Berlin", read) for _ in range(2)] == ["Europe/Berlin"] * 2
    assert [_rejected(offline_app, "tz=Europe/Paris", read) for _ in range(2)] == ["tz"] * 2

    # A zone the database lacks is asked again: it could know it after an update
    assert asked == ["Europe/Berlin", "Europe/Paris", "Europe/Paris"]


def test_optional_int_param(offline_app: Flask) -> None:
    assert _read(offline_app, "", lambda: optional_int_param("week", 1, 52)) is None
    assert _read(offline_app, "week=52", lambda: optional_int_param("week", 1, 52)) == 52


@pytest.mark.parametrize("value", ["0", "53", "x", ""])
def test_optional_int_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"week={value}", lambda: optional_int_param("week", 1, 52)) == "week"


def test_date_param(offline_app: Flask) -> None:
    assert _read(offline_app, "", lambda: date_param("day")) is None
    assert _read(offline_app, "day=2024-02-29", lambda: date_param("day")) == date(2024, 2, 29)


@pytest.mark.parametrize("value", ["", "2026-02-29", "20260101", "2026-W01-1", "2026-1-1", "2026-01-01T00", "0000-01-01", "٢٠٢٦-01-01"])
def test_date_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"day={value}", lambda: date_param("day")) == "day"


def _not_asked(account_ids: frozenset[int]) -> frozenset[int]:
    """game_filter_param only asks the database once the values are valid."""
    raise AssertionError(f"asked for {sorted(account_ids)}")


@pytest.mark.parametrize("value", ["x", "-1", "1.5", "", "²", "9" * 4301, str(MAX_ID + 1)])
def test_game_filter_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"account={value}", lambda: game_filter_param(_not_asked)) == "account"


def test_game_filter_param_rejects_too_many_accounts(offline_app: Flask) -> None:
    query = "&".join(f"account={number}" for number in range(1, MAX_FILTER_ACCOUNTS + 2))
    assert _rejected(offline_app, query, lambda: game_filter_param(_not_asked)) == "account"
