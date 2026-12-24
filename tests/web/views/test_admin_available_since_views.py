"""/api/admin/queue/games/<app_id>/available-since and its updates against the PostgreSQL test container.

The rules are tested in tests/services/test_available_since_service.py, the queries in
tests/database/repositories/test_available_since_repository.py; here the answers.
"""

from datetime import UTC, datetime
from typing import Any, Final, Optional

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session
from werkzeug.test import TestResponse

from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.user_enums import RoleName
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token

pytestmark = pytest.mark.db

GAME: Final = "/api/admin/queue/games/620"
DATES: Final = f"{GAME}/available-since"
TOO_LARGE: Final = 2**31


@pytest.fixture(autouse=True)
def _game_and_queue_manager(connection: Connection, add_user: AddUser, login: Login) -> None:
    """Portal 2 with the achievements "a" and "b"."""
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        achievements = [make_achievement(name, display_order=position) for position, name in enumerate("ab")]
        names = {Language.ENGLISH: "Portal 2"}
        session.add(make_game(620, release_date=datetime(2011, 4, 19, tzinfo=UTC), names=names, sets=[make_set(achievements=achievements)]))
        session.commit()
    add_user("tomas", roles=[RoleName.QUEUE_MANAGER])
    assert login("tomas", PASSWORD).status_code == 200


def _send(client: FlaskClient, method: str, path: str, body: Optional[object] = None) -> TestResponse:
    return client.open(path, method=method, json=body, headers={"X-XSRF-Token": csrf_token(client)})


def _error(response: TestResponse) -> tuple[int, str, dict[str, str]]:
    answer = response.get_json()["response"]
    return response.status_code, answer["code"], answer["details"]


def _update(*achievements: str, **values: object) -> dict[str, Any]:
    return {"available_since": "2012-05-08", "name": "Perpetual Testing", "source": None, "achievements": list(achievements)} | values


def _entered(client: FlaskClient) -> tuple[list[dict[str, Any]], dict[str, Optional[int]]]:
    game = client.get(DATES).get_json()
    return game["updates"], {achievement["api_name"]: achievement["update_id"] for achievement in game["achievements"]}


def test_the_answer(client: FlaskClient) -> None:
    response = client.get(DATES, query_string={"lang": "german"})

    assert response.status_code == 200
    answer = response.get_json()
    first, _ = answer.pop("achievements")
    assert answer == {
        "app_id": 620,
        "name": "Portal 2",
        "game_release": "2011-04-19",
        "sets": [{"set_id": 0, "name": None, "dlc_app_id": None, "dlc_release": None}],
        "updates": [],
    }
    assert first == {
        "api_name": "a", "name": None, "description": None, "icon_url": "a.jpg", "set_id": 0, "update_id": None,
        "first_seen": None, "first_unlock": None, "available_since": "2011-04-19", "basis": "game_release", "undated": True,
    }


def test_enter_change_and_delete(client: FlaskClient) -> None:
    entered = _send(client, "post", DATES, {"updates": [_update("a"), _update("b", name=None, source="https://example.org")], "removed": []})
    assert (entered.status_code, entered.data) == (204, b"")
    updates, assigned = _entered(client)
    [with_link, first] = updates
    assert first == {"update_id": assigned["a"], "available_since": "2012-05-08", "name": "Perpetual Testing", "source": None}
    assert (with_link["update_id"], with_link["source"]) == (assigned["b"], "https://example.org")

    path = f"{GAME}/updates/{assigned['a']}"
    changed = _send(client, "put", path, {"available_since": "2012-05-09", "name": "DLC", "source": ""})
    assert changed.status_code == 204
    assert _entered(client)[0][0] == {"update_id": assigned["a"], "available_since": "2012-05-09", "name": "DLC", "source": None}

    assert _send(client, "post", DATES, {"updates": [], "removed": ["b"]}).status_code == 204
    assert _entered(client)[1] == {"a": assigned["a"], "b": None}

    assert _send(client, "delete", path).status_code == 204
    assert _entered(client) == ([], {"a": None, "b": None})
    assert _error(_send(client, "delete", path)) == (404, "not_found", {})


def _invalid(parameter: str) -> tuple[int, str, dict[str, str]]:
    return 400, "invalid_parameter", {"parameter": parameter}


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (None, _invalid("updates")),
        ({"updates": [_update("a")]}, _invalid("removed")),
        ({"updates": ["a"], "removed": []}, _invalid("updates")),
        ({"updates": [], "removed": []}, _invalid("updates")),
        ({"updates": [_update()], "removed": []}, _invalid("updates")),
        ({"updates": [], "removed": [5]}, _invalid("removed")),
        ({"updates": [_update("a\0")], "removed": []}, _invalid("achievements")),
        ({"updates": [_update("a", achievements="a")], "removed": []}, _invalid("achievements")),
        ({"updates": [_update("a", available_since="8.5.2012")], "removed": []}, _invalid("available_since")),
        ({"updates": [_update("a", available_since=None)], "removed": []}, _invalid("available_since")),
        ({"updates": [_update("a", name="x" * 61)], "removed": []}, _invalid("name")),
        ({"updates": [_update("a", source=5)], "removed": []}, _invalid("source")),
        ({"updates": [_update("a", "x")], "removed": []}, (404, "not_found", {"parameter": "achievements"})),
    ],
)
def test_refused_entries(client: FlaskClient, body: Optional[object], expected: tuple[int, str, dict[str, str]]) -> None:
    assert _error(_send(client, "post", DATES, body)) == expected
    assert _entered(client)[0] == []


def test_a_missing_text_is_refused(client: FlaskClient) -> None:
    update = _update("a")
    del update["name"]

    assert _error(_send(client, "post", DATES, {"updates": [update], "removed": []})) == _invalid("name")


@pytest.mark.parametrize("app_id", [404, TOO_LARGE])
def test_unknown_games(client: FlaskClient, app_id: int) -> None:
    path = f"/api/admin/queue/games/{app_id}"
    values = {"available_since": "2012-05-08", "name": None, "source": None}

    for method, end, body in (
        ("get", "available-since", None),
        ("post", "available-since", {"updates": [_update("a")], "removed": []}),
        ("put", "updates/1", values),
        ("delete", "updates/1", None),
    ):
        assert _error(_send(client, method, f"{path}/{end}", body)) == (404, "not_found", {}), method


@pytest.mark.parametrize("update_id", [404, TOO_LARGE])
def test_unknown_updates(client: FlaskClient, update_id: int) -> None:
    path = f"{GAME}/updates/{update_id}"

    assert _error(_send(client, "put", path, {"available_since": "2012-05-08", "name": None, "source": None}))[0] == 404
    assert _error(_send(client, "delete", path))[0] == 404
