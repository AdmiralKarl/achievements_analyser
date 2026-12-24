"""/api/groups. Tests marked db run against the PostgreSQL test container.

The rules are tested in tests/services/test_group_service.py, the queries in tests/database/repositories/test_group_repository.py and
test_group_stats_repository.py; here the answers.
"""

from datetime import UTC, datetime
from typing import Final, Optional

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session
from werkzeug.test import TestResponse

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token

GROUPS: Final = "/api/groups"
COMPARE: Final = "/api/groups/compare"


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", GROUPS), ("post", GROUPS), ("get", f"{GROUPS}/1"), ("put", f"{GROUPS}/1"), ("delete", f"{GROUPS}/1"), ("get", COMPARE)]
    + [("get", f"{group}/{part}") for group in (f"{GROUPS}/1", COMPARE) for part in ("stats/overview", "stats/completion/history", "games")],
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
                platform=Platform.STEAM, external_id=name, name=name, display_name=name.lower(), is_public=name != "Cleo", game_details_public=name != "Cleo", avatar_url=f"{name}.jpg"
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
            "games": {"total": 0, "owned_by_all": 0, "complemented": 0},
            "completion": {"average": None, "started_games": 0, "average_all": None},
            "achievements": {"unlocked": 0, "total": 0},
            "perfect_games": {"total": 0, "only_together": 0},
            "not_counted_games": 0,
        }
    ]
    assert group == {
        "group_id": group["group_id"],
        "name": "Koop",
        "members": [
            {"account_id": ada, "name": "Ada", "avatar_url": "Ada.jpg", "left_out": None},
            {"account_id": ben, "name": "Ben", "avatar_url": "Ben.jpg", "left_out": None},
        ],
    }

    changed = _send(client, "put", path, {"name": "Duo", "members": [ada, ben]})
    assert (changed.status_code, changed.get_json()["name"]) == (200, "Duo")
    assert client.get(path).get_json() == changed.get_json()

    deleted = _send(client, "delete", path)
    assert (deleted.status_code, deleted.data) == (204, b"")
    assert client.get(GROUPS).get_json() == []
    for method in ("get", "put", "delete"):
        assert _error(_send(client, method, path, {"name": "Duo", "members": [ada, ben]})) == (404, "not_found", {})


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_comparison_names_who_is_left_out(client: FlaskClient, accounts: list[int]) -> None:
    ada, _, cleo = accounts

    response = client.get(COMPARE, query_string={"members": f"{cleo},{ada}"})

    assert response.status_code == 200
    assert response.get_json() == {
        "group_id": None,
        "name": None,
        "members": [
            {"account_id": ada, "name": "Ada", "avatar_url": "Ada.jpg", "left_out": None},
            {"account_id": cleo, "name": "Cleo", "avatar_url": "Cleo.jpg", "left_out": "profile_private"},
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
    for part in ("stats/overview", "stats/completion/history", "games"):
        assert _error(client.get(f"{GROUPS}/424242/{part}")) == (404, "not_found", {})
        assert _error(client.get(f"{COMPARE}/{part}")) == (400, "invalid_parameter", {"parameter": "members"})
    for part in ("stats/overview", "stats/completion/history", "games"):
        assert _error(client.get(f"{GROUPS}/424242/{part}", query_string={"lang": "xx"})) == (400, "invalid_parameter", {"parameter": "lang"})


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_shared_progress(client: FlaskClient, accounts: list[int], connection: Connection) -> None:
    ada, ben, cleo = accounts
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, sets=[make_set(achievements=[make_achievement("a"), make_achievement("b")])]))
        session.flush()
        for account_id, unlocked in ((ada, "a"), (ben, None), (cleo, "b")):
            fetched_at = None if unlocked is None else datetime(2026, 11, 1, tzinfo=UTC)
            session.add(OwnedGame(account_id=account_id, app_id=620, playtime_minutes=1, achievements_fetched_at=fetched_at))
            session.flush()
            if unlocked is not None:
                session.add(UnlockedAchievement(account_id=account_id, app_id=620, api_name=unlocked))
        session.commit()
    group_id = _send(client, "post", GROUPS, {"name": "Koop", "members": [ada, ben]}).get_json()["group_id"]
    figures = {
        "games": {"total": 1, "owned_by_all": 1, "complemented": 0},
        "completion": {"average": 50.0, "started_games": 1, "average_all": 50.0},
        "achievements": {"unlocked": 1, "total": 2},
        "perfect_games": {"total": 0, "only_together": 0},
        "not_counted_games": 0,
    }
    achievement = {"app_id": 620, "api_name": "a", "name": None, "game_name": None, "icon_url": "a.jpg"}
    # Nobody's unlock has a time
    unlocks = {"rarest": {"global_percent": 50.0, "count": 1, "achievement": achievement, "account_ids": [ada]}, "last_unlock": None}

    # Cleo is private: in the comparison she counts as little as outside of it
    for path, query in ((f"{GROUPS}/{group_id}", {}), (COMPARE, {"members": f"{ada},{ben},{cleo}"})):
        assert client.get(f"{path}/stats/overview", query_string=query).get_json() == figures | unlocks
        [game] = client.get(f"{path}/games", query_string=query | {"lang": "german"}).get_json()
        assert (game["app_id"], game["achievements"], game["unlocked"]) == (620, 2, 1)
        assert game["members"] == [{"account_id": ada, "unlocked": 1}, {"account_id": ben, "unlocked": None}]
        assert {"name", "name_english", "header_url"} < game.keys()
        history = client.get(f"{path}/stats/completion/history", query_string=query).get_json()
        assert (history["uncertain_points"], history["not_counted_games"]) == (5, 0)
        assert [game["app_id"] for game in history["games"]] == [620]
        # Without times there are no steps
        assert history["lines"] == [
            {"account_id": ada, "unlocks": 1, "games": []},
            {"account_id": ben, "unlocks": 0, "games": []},
            {"account_id": None, "unlocks": 1, "games": []},
        ]
    [entry] = client.get(GROUPS).get_json()
    assert {key: entry[key] for key in figures} == figures


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_no_figures_if_fewer_than_two_members_count(client: FlaskClient, accounts: list[int]) -> None:
    ada, _, cleo = accounts
    query = {"members": f"{ada},{cleo}"}

    assert client.get(f"{COMPARE}/stats/overview", query_string=query).get_json() == {
        "games": None,
        "completion": None,
        "achievements": None,
        "perfect_games": None,
        "not_counted_games": None,
        "rarest": None,
        "last_unlock": None,
    }
    assert client.get(f"{COMPARE}/games", query_string=query).get_json() == []
    assert client.get(f"{COMPARE}/stats/completion/history", query_string=query).get_json() == {
        "uncertain_points": 5, "games": [], "lines": [], "not_counted_games": None
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_writing_needs_the_csrf_token(client: FlaskClient, accounts: list[int]) -> None:
    body = {"name": "Koop", "members": accounts[:2]}
    group_id = _send(client, "post", GROUPS, body).get_json()["group_id"]

    for method, path in (("post", GROUPS), ("put", f"{GROUPS}/{group_id}"), ("delete", f"{GROUPS}/{group_id}")):
        assert client.open(path, method=method, json=body | {"name": "Other"}).status_code == 400

    assert [group["name"] for group in client.get(GROUPS).get_json()] == ["Koop"]
