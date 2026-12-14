"""The endpoints about rare unlocks (T9). Tests marked db run against the PostgreSQL test container.

The lists themselves are tested in tests/database/repositories/test_achievement_list_repository_rarest.py; here the answers' shape and parameters.
"""

from datetime import UTC, datetime
from typing import Final, NamedTuple

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login

RAREST: Final = "/api/stats/achievements/rarest"
RARE_UNLOCKS: Final = "/api/stats/accounts/rare-unlocks"
ACCOUNT_RAREST: Final = "/api/accounts/{id}/stats/achievements/rarest"
UNLOCKED_AT: Final = datetime(2026, 10, 3, 12, 30, tzinfo=UTC)


class World(NamedTuple):
    alice: int
    private: int


def _add_world(connection: Connection) -> World:
    """Alice has a rare achievement of Portal 2 with a date and a DLC achievement without one; Grace is private.

    Written through the test's connection, so the app sees it and it is rolled back afterwards.
    """
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "Wach auf")}
    base = make_set(achievements=[make_achievement("rare", global_percent=0.5, texts=texts), make_achievement("open", global_percent=0.1)])
    dlc = make_set(1, dlc_app_id=621, names={Language.ENGLISH: "Peer Review"}, achievements=[make_achievement("dlc", global_percent=7.0)])
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[base, dlc]))
        alice = PlayerAccount(platform=Platform.STEAM, external_id="1", name="Alice", display_name="A", is_public=True, game_details_public=True, avatar_url="a.jpg")
        private = PlayerAccount(platform=Platform.STEAM, external_id="2", name="Grace", display_name="G", is_public=False, game_details_public=False)
        session.add_all([alice, private])
        session.flush()
        for account in (alice, private):
            session.add(
                OwnedGame(
                    account_id=account.id,
                    app_id=620,
                    playtime_minutes=10,
                    achievements_playtime=10,
                    achievements_fetched_at=UNLOCKED_AT,
                    achievements_status=AchievementsStatus.FETCHED,
                )
            )
        session.flush()
        session.add_all([
            UnlockedAchievement(account_id=alice.id, app_id=620, api_name="rare", unlocked_at=UNLOCKED_AT),
            UnlockedAchievement(account_id=alice.id, app_id=620, api_name="dlc"),
            UnlockedAchievement(account_id=private.id, app_id=620, api_name="open"),
        ])
        session.commit()
        return World(alice.id, private.id)


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


@pytest.mark.parametrize("path", [RAREST, RARE_UNLOCKS, ACCOUNT_RAREST.format(id=1)])
def test_needs_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


# The row of the rare achievement without what differs between the two lists
RARE_ROW: Final = {
    "app_id": 620,
    "game_name": "Portal 2",
    "header_url": None,
    "api_name": "rare",
    "name": "Weckruf",
    "description": "Wach auf",
    "hidden": False,
    "icon_url": "rare.jpg",
    "icon_gray_url": "rare_gray.jpg",
    "global_percent": 0.5,
    "achievement_set": None,
    "owners": 1,
}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_rarest_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(RAREST, query_string={"lang": "german", "limit": "1"})

    assert response.status_code == 200
    unlocked_by = [{"account_id": world.alice, "name": "Alice", "avatar_url": "a.jpg", "unlocked_at": "2026-10-03T12:30:00Z"}]
    assert response.get_json() == {"items": [RARE_ROW | {"unlocked_by": unlocked_by}], "has_more": True, "not_counted_games": 0}
    [_, dlc] = client.get(RAREST).get_json()["items"]
    assert dlc["achievement_set"] == {"set_id": 1, "name": "Peer Review", "dlc_app_id": 621}
    assert dlc["unlocked_by"][0]["unlocked_at"] is None
    assert len(client.get(RAREST, query_string={"hide_dlc": "1"}).get_json()["items"]) == 1


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(("parameter", "value"), [("player", "424242"), ("app_id", "424242")])
def test_rarest_with_unknown_ids_is_not_found(client: FlaskClient, parameter: str, value: str) -> None:
    response = client.get(RAREST, query_string={parameter: value})

    assert response.status_code == 404
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("parameter", "value"),
    [("per_game", "0"), ("per_player", "x"), ("limit", "201"), ("limit", "0"), ("hide_dlc", "2"), ("player", "x"), ("lang", "klingon")],
)
def test_rarest_rejects_invalid_parameters(client: FlaskClient, parameter: str, value: str) -> None:
    response = client.get(RAREST, query_string={parameter: value})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_rare_unlocks_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(RARE_UNLOCKS)

    assert response.status_code == 200
    below = {"1": 1, "5": 1, "10": 2}
    assert response.get_json() == {
        "accounts": [{"account_id": world.alice, "name": "Alice", "avatar_url": "a.jpg", "lowest_percent": 0.5, "below": below}],
        "achievements": {"below": below},
        "not_counted_games": 0,
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_account_rarest_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(ACCOUNT_RAREST.format(id=world.alice), query_string={"lang": "german", "page_size": "1"})

    assert response.status_code == 200
    assert response.get_json() == {
        "items": [RARE_ROW | {"unlocked_at": "2026-10-03T12:30:00Z", "have": 1}],
        "total": 2,
        "page": 1,
        "page_size": 1,
        "not_counted_games": 0,
    }
    without_dlc = client.get(ACCOUNT_RAREST.format(id=world.alice), query_string={"hide_dlc": "1"}).get_json()
    assert (without_dlc["total"], without_dlc["page_size"]) == (1, 50)


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_rarest_of_a_private_account_is_empty(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(ACCOUNT_RAREST.format(id=world.private), query_string={"page": "2", "page_size": "10"})

    assert response.status_code == 200
    assert response.get_json() == {"items": [], "total": 0, "page": 2, "page_size": 10, "not_counted_games": None}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_account_rarest_with_unknown_ids_is_not_found(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    assert client.get(ACCOUNT_RAREST.format(id=424242)).status_code == 404
    response = client.get(ACCOUNT_RAREST.format(id=world.alice), query_string={"app_id": "424242"})
    assert response.status_code == 404
    assert response.get_json()["response"]["details"] == {"parameter": "app_id"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("parameter", "value"), [("page", "0"), ("page_size", "101"), ("per_game", "1001"), ("app_id", "x"), ("hide_dlc", "yes"), ("lang", "klingon")]
)
def test_account_rarest_rejects_invalid_parameters(client: FlaskClient, parameter: str, value: str) -> None:
    response = client.get(ACCOUNT_RAREST.format(id=424242), query_string={parameter: value})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}
