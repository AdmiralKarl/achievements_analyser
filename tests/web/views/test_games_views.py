"""GET /api/games/... Tests marked db run against the PostgreSQL test container.

The data itself is tested in tests/database/repositories/test_game_stats_repository.py; here the answers' shape.
"""

from datetime import UTC, datetime
from typing import Final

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

PATHS: Final = [
    "/api/games",
    "/api/games/620",
    "/api/games/620/achievements",
    "/api/games/620/accounts",
    "/api/games/620/achievements/wake/accounts",
]
RELEASED: Final = datetime(2011, 4, 19, tzinfo=UTC)
UNLOCKED_AT: Final = datetime(2026, 10, 3, 12, 30, tzinfo=UTC)


@pytest.mark.parametrize("path", PATHS)
def test_games_need_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


def _add_world(connection: Connection) -> int:
    """Portal 2 with a DLC set, an archived achievement and one public owner with one unlock. Returns the owner's id."""
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "Survive"), Language.GERMAN: AchievementText("Weckruf", "Überlebe")}
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        base = make_set(achievements=[make_achievement("wake", global_percent=70.0, display_order=0, texts=texts, hidden=True)])
        dlc = make_set(
            1,
            dlc_app_id=9001,
            display_order=1,
            names={Language.ENGLISH: "Extra"},
            achievements=[make_achievement("dlc", global_percent=2.5, display_order=1), make_achievement("gone", archived=True)],
        )
        game = make_game(620, names={Language.ENGLISH: "Portal 2"}, release_date=RELEASED, sets=[base, dlc])
        game.header_url = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/620/header.jpg"
        account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="Alice", display_name="A", is_public=True, game_details_public=True, avatar_url="a.jpg")
        session.add_all([game, account])
        session.flush()
        session.add(
            OwnedGame(
                account_id=account.id,
                app_id=620,
                playtime_minutes=90,
                achievements_playtime=90,
                achievements_fetched_at=UNLOCKED_AT,
                achievements_status=AchievementsStatus.FETCHED,
            )
        )
        session.flush()
        session.add(UnlockedAchievement(account_id=account.id, app_id=620, api_name="wake", unlocked_at=UNLOCKED_AT))
        session.commit()
        return account.id


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_names_answer(client: FlaskClient, connection: Connection) -> None:
    _add_world(connection)

    response = client.get("/api/games", query_string={"lang": "german"})

    assert response.status_code == 200
    assert response.get_json() == [{"app_id": 620, "name": "Portal 2", "name_english": "Portal 2"}]
    assert client.get("/api/games", query_string={"lang": "klingon"}).status_code == 400


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_game_answer(client: FlaskClient, connection: Connection) -> None:
    _add_world(connection)

    response = client.get("/api/games/620", query_string={"lang": "german"})

    assert response.status_code == 200
    assert response.get_json() == {
        "app_id": 620,
        "name": "Portal 2",
        "header_url": "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/620/header.jpg",
        "app_type": "game",
        "release_date": "2011-04-19T00:00:00Z",
        "original_release_date": None,
        "is_early_access": False,
        "achievements": {
            "total": 2,
            "archived": 1,
            "sets": 2,
            "average_percent": pytest.approx(36.25),
            "rarest": {"global_percent": 2.5, "count": 1, "achievement": {"api_name": "dlc", "name": None, "icon_url": "dlc.jpg"}},
        },
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_achievements_answer(client: FlaskClient, connection: Connection) -> None:
    _add_world(connection)

    response = client.get("/api/games/620/achievements", query_string={"lang": "german"})

    assert response.status_code == 200
    assert response.get_json() == [
        {
            "set_id": 0,
            "name": None,  # the factory's default set has no translation; Steam's has ""
            "dlc_app_id": None,
            "achievements": [
                {
                    "api_name": "wake",
                    "name": "Weckruf",
                    "description": "Überlebe",
                    "hidden": True,
                    "icon_url": "wake.jpg",
                    "icon_gray_url": "wake_gray.jpg",
                    "global_percent": 70.0,
                }
            ],
        },
        {
            "set_id": 1,
            "name": "Extra",
            "dlc_app_id": 9001,
            "achievements": [
                {
                    "api_name": "dlc",
                    "name": None,
                    "description": None,
                    "hidden": False,
                    "icon_url": "dlc.jpg",
                    "icon_gray_url": "dlc_gray.jpg",
                    "global_percent": 2.5,
                }
            ],
        },
    ]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_accounts_answer(client: FlaskClient, connection: Connection) -> None:
    account_id = _add_world(connection)

    response = client.get("/api/games/620/accounts")

    assert response.status_code == 200
    assert response.get_json() == [
        {
            "account_id": account_id,
            "name": "Alice",
            "avatar_url": "a.jpg",
            "playtime_minutes": 90,
            "achievements_status": "fetched",
            "unlocks": {"wake": "2026-10-03T12:30:00Z"},
        }
    ]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_achievement_accounts_answer(client: FlaskClient, connection: Connection) -> None:
    account_id = _add_world(connection)

    have = client.get("/api/games/620/achievements/wake/accounts")
    lack = client.get("/api/games/620/achievements/dlc/accounts")

    assert have.status_code == 200
    alice = {"account_id": account_id, "name": "Alice", "avatar_url": "a.jpg", "playtime_minutes": 90}
    assert have.get_json() == [alice | {"unlocked": True, "unlocked_at": "2026-10-03T12:30:00Z"}]
    assert lack.get_json() == [alice | {"unlocked": False, "unlocked_at": None}]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("path", ["/api/games/620/achievements/gone/accounts", "/api/games/620/achievements/nope/accounts", "/api/games/621/achievements/wake/accounts"])
def test_unknown_or_archived_achievement_is_not_found(client: FlaskClient, connection: Connection, path: str) -> None:
    _add_world(connection)

    response = client.get(path)

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("path", ["/api/games/{id}", "/api/games/{id}/achievements", "/api/games/{id}/accounts", "/api/games/{id}/achievements/wake/accounts"])
@pytest.mark.parametrize("app_id", ["424242", "99999999999", "x", "-1"])
def test_unknown_game_is_not_found(client: FlaskClient, path: str, app_id: str) -> None:
    response = client.get(path.format(id=app_id))

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("path", ["/api/games/620", "/api/games/620/achievements"])
def test_unknown_language_is_invalid(client: FlaskClient, connection: Connection, path: str) -> None:
    _add_world(connection)

    response = client.get(path, query_string={"lang": "klingon"})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": "lang"}
