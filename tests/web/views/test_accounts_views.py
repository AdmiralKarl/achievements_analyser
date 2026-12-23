"""GET /api/accounts/... Tests marked db run against the PostgreSQL test container.

The figures themselves are tested in tests/database/repositories/test_account_stats_repository.py; here the answers' shape.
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

DISTRIBUTION: Final = "/api/accounts/{id}/stats/achievements/global-percentage-distribution"
PATHS = [
    "/api/accounts",
    "/api/accounts/1",
    "/api/accounts/1/stats/overview",
    "/api/accounts/1/games",
    "/api/accounts/1/stats/achievements/open",
    "/api/accounts/1/stats/completion/history",
    DISTRIBUTION.format(id=1),
]
UNLOCKED_AT = datetime(2026, 10, 3, 12, 30, tzinfo=UTC)


@pytest.mark.parametrize("path", PATHS)
def test_accounts_need_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


def _add_world(connection: Connection) -> tuple[int, int]:
    """A public account that unlocked one of two achievements of Portal 2, and a private one. Returns both ids.

    Written through the test's connection, so the app sees it and it is rolled back afterwards.
    """
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "…")}
    achievements = [make_achievement("rare", global_percent=2.5, texts=texts), make_achievement("common", global_percent=80.0)]
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add_all([make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=achievements)]), make_game(570)])
        public = PlayerAccount(
            platform=Platform.STEAM,
            external_id="76561198000000001",
            name="Alice",
            display_name="AliceA",
            is_public=True,
            game_details_public=True,
            avatar_url="https://avatars.fastly.steamstatic.com/a_full.jpg",
        )
        private = PlayerAccount(platform=Platform.STEAM, external_id="76561198000000002", name="Grace", display_name="GraceY", is_public=False, game_details_public=False)
        session.add_all([public, private])
        session.flush()
        session.add_all([
            OwnedGame(
                account_id=public.id,
                app_id=620,
                playtime_minutes=10,
                achievements_playtime=10,
                achievements_fetched_at=UNLOCKED_AT,
                achievements_status=AchievementsStatus.FETCHED,
            ),
            OwnedGame(account_id=public.id, app_id=570, playtime_minutes=10, achievements_status=AchievementsStatus.FETCHED),
            OwnedGame(account_id=private.id, app_id=620, playtime_minutes=10),
        ])
        session.flush()
        session.add(UnlockedAchievement(account_id=public.id, app_id=620, api_name="rare", unlocked_at=UNLOCKED_AT))
        session.commit()
        return public.id, private.id


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_empty_list(client: FlaskClient) -> None:
    response = client.get("/api/accounts")

    assert response.status_code == 200
    assert response.get_json() == []


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_list_answer(client: FlaskClient, connection: Connection) -> None:
    public, private = _add_world(connection)

    [first, second] = client.get("/api/accounts").get_json()

    assert first.pop("last_fetched_at").endswith("Z")
    assert first == {
        "account_id": public,
        "platform": "steam",
        "external_id": "76561198000000001",
        "name": "Alice",
        "display_name": "AliceA",
        "avatar_url": "https://avatars.fastly.steamstatic.com/a_full.jpg",
        "visibility": "public",
        "data_shown": True,
    }
    assert (second["account_id"], second["visibility"], second["data_shown"]) == (private, "profile_private", False)
    # One account alone answers the same
    assert client.get(f"/api/accounts/{private}").get_json() == second


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_progress_answer_leaves_out_private_accounts(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    assert client.get("/api/stats/accounts/progress").get_json() == [
        {
            "account_id": public,
            "games_with_achievements": 1,
            "unlocked_achievements": 1,
            "average_completion": 50.0,
            "perfect_games": 0,
            "not_counted_games": 0,
        }
    ]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_overview_answer(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    response = client.get(f"/api/accounts/{public}/stats/overview", query_string={"lang": "german"})

    assert response.status_code == 200
    rare = {"app_id": 620, "api_name": "rare", "name": "Weckruf", "game_name": "Portal 2", "icon_url": "rare.jpg"}
    assert response.get_json() == {
        "games": {
            "total": 2,
            "with_achievements": 1,
            "without_achievements": 1,
            "by_status": {"fetched": 1, "pending": 0, "hidden": 0, "schema_outdated": 0},
            "counted": 1,
            "not_counted": 0,
        },
        "completion": {"average": 50.0, "started_games": 1, "average_all": 50.0},
        "achievements": {"unlocked": 1, "total": 2},
        "perfect_games": 0,
        "rarest": {"global_percent": 2.5, "count": 1, "achievement": rare},
        "average_rarity": 2.5,
        "last_unlock": {"unlocked_at": "2026-10-03T12:30:00Z", "count": 1, "achievement": rare},
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_overview_of_a_private_account_has_no_figures(client: FlaskClient, connection: Connection) -> None:
    _, private = _add_world(connection)

    response = client.get(f"/api/accounts/{private}/stats/overview")

    assert response.status_code == 200
    assert response.get_json() == dict.fromkeys(["games", "completion", "achievements", "perfect_games", "rarest", "average_rarity", "last_unlock"])


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    "path",
    [
        "/api/accounts/{id}",
        "/api/accounts/{id}/stats/overview",
        "/api/accounts/{id}/games",
        "/api/accounts/{id}/stats/achievements/open",
        "/api/accounts/{id}/stats/completion/history",
    ],
)
@pytest.mark.parametrize("account_id", ["424242", "99999999999", "x", "-1"])
def test_unknown_account_is_not_found(client: FlaskClient, path: str, account_id: str) -> None:
    response = client.get(path.format(id=account_id))

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_games_answer(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    response = client.get(f"/api/accounts/{public}/games", query_string={"lang": "german"})

    assert response.status_code == 200
    assert response.get_json() == [
        {
            "app_id": 570,
            # No name in the database at all
            "name": None,
            "name_english": None,
            "header_url": None,
            "playtime_minutes": 10,
            "achievements_status": "fetched",
            "achievements": 0,
            "unlocked": None,
            "last_unlocked_at": None,
        },
        {
            "app_id": 620,
            "name": "Portal 2",
            "name_english": "Portal 2",
            "header_url": None,
            "playtime_minutes": 10,
            "achievements_status": "fetched",
            "achievements": 2,
            "unlocked": 1,
            "last_unlocked_at": "2026-10-03T12:30:00Z",
        },
    ]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_games_of_a_private_account_are_empty(client: FlaskClient, connection: Connection) -> None:
    _, private = _add_world(connection)

    response = client.get(f"/api/accounts/{private}/games")

    assert response.status_code == 200
    assert response.get_json() == []


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    "path",
    [
        "/api/accounts/424242/stats/overview",
        "/api/accounts/424242/games",
        "/api/accounts/424242/stats/achievements/open",
        "/api/accounts/424242/stats/completion/history",
    ],
)
def test_rejects_unknown_language(client: FlaskClient, path: str) -> None:
    response = client.get(path, query_string={"lang": "klingon"})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": "lang"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_completion_history_answer(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    response = client.get(f"/api/accounts/{public}/stats/completion/history", query_string={"lang": "german"})

    assert response.status_code == 200
    answer = response.get_json()
    [line] = answer.pop("lines")
    assert answer == {
        "uncertain_points": 5,
        "games": [{"app_id": 620, "name": "Portal 2", "undated_achievements": 2, "undated_unlocks": 0, "added": []}],
        # 570 has no achievements, so nothing is missing
        "not_counted_games": 0,
    }
    [game] = line.pop("games")
    assert line == {"account_id": public, "unlocks": 1}
    # The second day is the one the test runs on: the other achievement was not seen before
    assert (game.pop("app_id"), game.pop("days")[0]) == (620, "2026-10-03")
    assert {name: counts[-1] for name, counts in game.items()} == {
        "unlocked": 1, "unlocked_at_least": 1, "unlocked_at_most": 1, "achievements": 2, "achievements_at_least": 2
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_completion_history_of_a_private_account_is_empty(client: FlaskClient, connection: Connection) -> None:
    _, private = _add_world(connection)

    response = client.get(f"/api/accounts/{private}/stats/completion/history")

    assert response.status_code == 200
    assert response.get_json() == {"uncertain_points": 5, "games": [], "lines": [], "not_counted_games": None}


OPEN = "/api/accounts/{id}/stats/achievements/open"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_open_achievements_answer(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    response = client.get(OPEN.format(id=public), query_string={"lang": "german"})

    assert response.status_code == 200
    assert response.get_json() == {
        "items": [
            {
                "app_id": 620,
                "game_name": "Portal 2",
                "header_url": None,
                "api_name": "common",
                "name": None,
                "description": None,
                "hidden": False,
                "icon_url": "common.jpg",
                "icon_gray_url": "common_gray.jpg",
                "global_percent": 80.0,
                "achievement_set": None,
                # Alice herself started the game and lacks it
                "owners": 1,
                "have": 0,
            }
        ],
        "total": 1,
        "page": 1,
        "page_size": 50,
        # 570 has no achievements, so nothing is missing
        "not_counted_games": 0,
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_open_achievements_of_a_private_account_are_empty(client: FlaskClient, connection: Connection) -> None:
    _, private = _add_world(connection)

    response = client.get(OPEN.format(id=private), query_string={"page": "2", "page_size": "10"})

    assert response.status_code == 200
    assert response.get_json() == {"items": [], "total": 0, "page": 2, "page_size": 10, "not_counted_games": None}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_open_achievements_of_an_unknown_game_are_not_found(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    response = client.get(OPEN.format(id=public), query_string={"app_id": "424242"})

    assert response.status_code == 404
    assert response.get_json()["response"]["details"] == {"parameter": "app_id"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("parameter", "value"),
    [("page", "0"), ("page_size", "101"), ("games", "some"), ("per_game", "0"), ("per_game", "1001"), ("app_id", "x")],
)
def test_open_achievements_reject_invalid_parameters(client: FlaskClient, parameter: str, value: str) -> None:
    response = client.get(OPEN.format(id=424242), query_string={parameter: value})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_distribution_answer(client: FlaskClient, connection: Connection) -> None:
    public, _ = _add_world(connection)

    response = client.get(DISTRIBUTION.format(id=public))

    assert response.status_code == 200
    answer = response.get_json()
    assert answer.keys() == {"bin_width", "unlocked", "open_started", "open_all"}
    assert answer["bin_width"] == 0.1
    assert (len(answer["unlocked"]), sum(answer["unlocked"]), answer["unlocked"][25]) == (1000, 1, 1)
    assert (len(answer["open_started"]), sum(answer["open_started"]), answer["open_started"][800]) == (1000, 1, 1)
    assert answer["open_all"] == answer["open_started"]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_distribution_of_a_private_account_is_empty(client: FlaskClient, connection: Connection) -> None:
    _, private = _add_world(connection)

    assert client.get(DISTRIBUTION.format(id=private)).get_json() == {"bin_width": 0.1, "unlocked": [], "open_started": [], "open_all": []}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_distribution_of_an_unknown_account_is_not_found(client: FlaskClient) -> None:
    assert client.get(DISTRIBUTION.format(id=424242)).status_code == 404
