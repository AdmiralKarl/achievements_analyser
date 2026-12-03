"""/api/groups. Tests marked db run against the PostgreSQL test container.

The rules are tested in tests/test_groups.py, the queries in tests/database/test_group_repository.py; here the answers.
"""

from typing import Final, Optional

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session
from werkzeug.test import TestResponse

from achievements_analyser.database.models import PlayerAccount
from achievements_analyser.game_enums import Platform
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token

GROUPS: Final = "/api/groups"
COMPARE: Final = "/api/groups/compare"


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", GROUPS), ("post", GROUPS), ("get", f"{GROUPS}/1"), ("put", f"{GROUPS}/1"), ("delete", f"{GROUPS}/1"), ("get", COMPARE)],
)
def test_groups_need_a_login(offline_app: Flask, method: str, path: str) -> None:
    assert offline_app.test_client().open(path, method=method).status_code == 401


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


@pytest.fixture
def accounts(connection: Connection) -> list[int]:
    """Ada, Ben and Cleo, who is private. Written through the test's connection, so the app sees them."""
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        added = [
            PlayerAccount(
                platform=Platform.STEAM, external_id=name, name=name, display_name=name.lower(), is_public=name != "Cleo", avatar_url=f"{name}.jpg"
            )
            for name in ("Ada", "Ben", "Cleo")
        ]
        session.add_all(added)
        session.commit()
        return [account.id for account in added]


def _send(client: FlaskClient, method: str, path: str, body: Optional[object] = None) -> TestResponse:
    return client.open(path, method=method, json=body, headers={"X-XSRF-Token": csrf_token(client)})


def _error(response: TestResponse) -> tuple[int, str, dict[str, str]]:
    answer = response.get_json()["response"]
    return response.status_code, answer["code"], answer["details"]


def _without_times(answer: dict[str, list[dict[str, str]]]) -> dict[str, list[dict[str, str]]]:
    for member in answer["members"]:
        assert member.pop("last_fetched_at").endswith("+00:00")
    return answer


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_create_change_and_delete(client: FlaskClient, accounts: list[int]) -> None:
    ada, ben, _ = accounts
    assert client.get(GROUPS).get_json() == []

    created = _send(client, "post", GROUPS, {"name": " Koop ", "members": [ben, ada]})

    assert created.status_code == 201
    group = created.get_json()
    path = f"{GROUPS}/{group['group_id']}"
    assert client.get(path).get_json() == group
    assert client.get(GROUPS).get_json() == [
        {
            "group_id": group["group_id"],
            "name": "Koop",
            "members": [
                {"account_id": ada, "name": "Ada", "avatar_url": "Ada.jpg"},
                {"account_id": ben, "name": "Ben", "avatar_url": "Ben.jpg"},
            ],
        }
    ]
    assert _without_times(group) == {
        "group_id": group["group_id"],
        "name": "Koop",
        "members": [
            {"account_id": ada, "name": "Ada", "display_name": "ada", "avatar_url": "Ada.jpg", "left_out": None},
            {"account_id": ben, "name": "Ben", "display_name": "ben", "avatar_url": "Ben.jpg", "left_out": None},
        ],
    }

    changed = _send(client, "put", path, {"name": "Duo", "members": [ada, ben]})
    assert (changed.status_code, changed.get_json()["name"]) == (200, "Duo")
    assert client.get(path).get_json() == changed.get_json()

    deleted = _send(client, "delete", path)
    assert (deleted.status_code, deleted.get_json()) == (200, {"group_id": group["group_id"]})
    assert client.get(GROUPS).get_json() == []
    for method in ("get", "put", "delete"):
        assert _error(_send(client, method, path, {"name": "Duo", "members": [ada, ben]})) == (404, "not_found", {})


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_comparison_names_who_is_left_out(client: FlaskClient, accounts: list[int]) -> None:
    ada, _, cleo = accounts

    response = client.get(COMPARE, query_string={"members": f"{cleo},{ada}"})

    assert response.status_code == 200
    assert _without_times(response.get_json()) == {
        "group_id": None,
        "name": None,
        "members": [
            {"account_id": ada, "name": "Ada", "display_name": "ada", "avatar_url": "Ada.jpg", "left_out": None},
            {"account_id": cleo, "name": "Cleo", "display_name": "cleo", "avatar_url": "Cleo.jpg", "left_out": "private"},
        ],
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_refused_groups(client: FlaskClient, accounts: list[int]) -> None:
    ada, ben, cleo = accounts
    _send(client, "post", GROUPS, {"name": "Koop", "members": [ada, ben]})
    invalid_name, invalid_members = (400, "invalid_parameter", {"parameter": "name"}), (400, "invalid_parameter", {"parameter": "members"})

    for body, expected in (
        (None, invalid_name),
        ({"members": [ada, ben]}, invalid_name),
        ({"name": 5, "members": [ada, ben]}, invalid_name),
        ({"name": " ", "members": [ada, ben]}, invalid_name),
        ({"name": "New"}, invalid_members),
        ({"name": "New", "members": [ada]}, invalid_members),
        ({"name": "New", "members": [ada, str(ben)]}, invalid_members),
        ({"name": "New", "members": [ada, True]}, invalid_members),
        ({"name": "New", "members": [ada, 2**31]}, invalid_members),
        ({"name": "New", "members": [ada, cleo]}, invalid_members),
        ({"name": "New", "members": [ada, 424242]}, (404, "not_found", {"parameter": "members"})),
        ({"name": "koop", "members": [ada, ben]}, (409, "name_taken", {"parameter": "name"})),
    ):
        assert _error(_send(client, "post", GROUPS, body)) == expected, body

    assert [group["name"] for group in client.get(GROUPS).get_json()] == ["Koop"]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_refused_addresses(client: FlaskClient, accounts: list[int]) -> None:
    ada = accounts[0]

    assert _error(client.get(f"{GROUPS}/99999999999")) == (404, "not_found", {})
    assert _error(client.get(COMPARE)) == (400, "invalid_parameter", {"parameter": "members"})
    assert _error(client.get(COMPARE, query_string={"members": str(ada)})) == (400, "invalid_parameter", {"parameter": "members"})
    assert _error(client.get(COMPARE, query_string={"members": f"{ada},424242"})) == (404, "not_found", {"parameter": "members"})


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_writing_needs_the_csrf_token(client: FlaskClient, accounts: list[int]) -> None:
    body = {"name": "Koop", "members": accounts[:2]}
    group_id = _send(client, "post", GROUPS, body).get_json()["group_id"]

    for method, path in (("post", GROUPS), ("put", f"{GROUPS}/{group_id}"), ("delete", f"{GROUPS}/{group_id}")):
        assert client.open(path, method=method, json=body | {"name": "Other"}).status_code == 400

    assert [group["name"] for group in client.get(GROUPS).get_json()] == ["Koop"]
