"""The small parameter helpers of web/params.py, in a request context without a database."""

from collections.abc import Callable
from typing import Optional

import pytest
from flask import Flask

from achievements_analyser.web.errors import ApiError
from achievements_analyser.web.params import MAX_ID, cap_param, choice_param, flag_param, id_param, limit_param, page_params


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
    assert _read(offline_app, query, lambda: cap_param("per_game", default, 1000)) == expected


@pytest.mark.parametrize("value", ["0", "1001", "ALL", "-3", ""])
def test_cap_param_rejects(offline_app: Flask, value: str) -> None:
    assert _rejected(offline_app, f"per_game={value}", lambda: cap_param("per_game", 3, 1000)) == "per_game"


def test_choice_param(offline_app: Flask) -> None:
    assert _read(offline_app, "", lambda: choice_param("games", ("started", "all"), "started")) == "started"
    assert _read(offline_app, "games=all", lambda: choice_param("games", ("started", "all"), "started")) == "all"
    assert _rejected(offline_app, "games=some", lambda: choice_param("games", ("started", "all"), "started")) == "games"


@pytest.mark.parametrize(("query", "expected"), [("", False), ("beta=0", False), ("beta=false", False), ("beta=1", True), ("beta=true", True)])
def test_flag_param(offline_app: Flask, query: str, expected: bool) -> None:
    assert _read(offline_app, query, lambda: flag_param("beta")) is expected


def test_flag_param_rejects(offline_app: Flask) -> None:
    assert _rejected(offline_app, "beta=yes", lambda: flag_param("beta")) == "beta"
