"""GET /api/stats/... Tests marked db run against the PostgreSQL test container."""

from datetime import UTC, datetime
from typing import Final

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import AppType, Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login

SUMMARY = "/api/stats/games/summary"
MISSED = "/api/stats/achievements/missed"
FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)
PATHS = ["/api/stats/overview", "/api/stats/achievements/global-percentage-distribution", SUMMARY]


def test_missed_needs_a_login(offline_app: Flask) -> None:
    assert offline_app.test_client().get(MISSED).status_code == 401


@pytest.mark.parametrize("path", PATHS)
def test_stats_need_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


@pytest.mark.db
def test_overview_answer(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get("/api/stats/overview")

    assert response.status_code == 200
    assert response.get_json() == {
        "games": {"total": 0, "with_achievements": 0},
        "achievements": {"total": 0, "rare": 0},
        "accounts": {"total": 0},
        "groups": {"total": 0},
    }


@pytest.mark.db
def test_global_percentage_distribution_answer(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get("/api/stats/achievements/global-percentage-distribution")

    assert response.status_code == 200
    assert response.get_json() == {"bin_width": 0.1, "counts": [0] * 1000}


@pytest.mark.db
@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("account", ["x", "-1", "1.5", "", "99999999999"])
def test_invalid_account_filter_is_rejected(add_user: AddUser, login: Login, client: FlaskClient, path: str, account: str) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get(path, query_string={"account": account})

    assert response.status_code == 400
    assert response.get_json()["response"]["code"] == "invalid_parameter"
    assert response.get_json()["response"]["details"] == {"parameter": "account"}


@pytest.mark.db
@pytest.mark.parametrize("path", PATHS)
def test_unknown_account_in_filter_is_not_found(add_user: AddUser, login: Login, client: FlaskClient, path: str) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get(path, query_string={"account": "424242"})

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"


@pytest.mark.db
def test_account_filter_reaches_the_statistics(add_user: AddUser, login: Login, client: FlaskClient, connection: Connection) -> None:
    # Written through the test's connection, so the app sees it and it is rolled back afterwards
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add_all([make_game(620, sets=[make_set(achievements=[make_achievement("a", global_percent=12.0)])]), make_game(570)])
        account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="x", display_name="x", is_public=True, game_details_public=True)
        session.add(account)
        session.flush()
        session.add(OwnedGame(account_id=account.id, app_id=620, playtime_minutes=1))
        session.commit()
        account_id = account.id
    add_user()
    login("alice", PASSWORD)

    overview = client.get("/api/stats/overview", query_string={"account": account_id}).get_json()
    distribution = client.get("/api/stats/achievements/global-percentage-distribution", query_string={"account": account_id}).get_json()

    assert (overview["games"]["total"], overview["achievements"]["total"], overview["accounts"]["total"]) == (1, 1, 1)
    assert sum(distribution["counts"]) == 1
    assert client.get("/api/stats/overview").get_json()["games"]["total"] == 2


@pytest.mark.db
def test_game_summary_answer(add_user: AddUser, login: Login, client: FlaskClient, connection: Connection) -> None:
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "…")}
    english_only = {Language.ENGLISH: AchievementText("Tea Time", "…")}
    achievements = [
        make_achievement("rare", global_percent=2.5, texts=texts),
        make_achievement("common", global_percent=80.0, texts=english_only),
    ]
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, header_url="620.jpg", names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=achievements)]))
        session.add(make_game(431960, app_type=AppType.SOFTWARE))
        account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="x", display_name="x", is_public=True, game_details_public=True)
        session.add(account)
        session.flush()
        session.add(OwnedGame(account_id=account.id, app_id=620, playtime_minutes=1))
        session.commit()
    add_user()
    login("alice", PASSWORD)

    response = client.get(SUMMARY, query_string={"lang": "german"})

    assert response.status_code == 200
    # The game and the common achievement have no German name: English instead
    assert response.get_json() == [
        {
            "app_id": 620,
            "name": "Portal 2",
            "name_english": "Portal 2",
            "header_url": "620.jpg",
            "app_type": "game",
            "achievements": 2,
            "owners": 1,
            "percentages": {
                "average": 41.25,
                "rarest": {"api_name": "rare", "name": "Weckruf", "global_percent": 2.5},
                "most_common": {"api_name": "common", "name": "Tea Time", "global_percent": 80.0},
            },
        },
        {
            "app_id": 431960,
            "name": None,
            "name_english": None,
            "header_url": None,
            "app_type": "software",
            "achievements": 0,
            "owners": 0,
            "percentages": None,
        },
    ]


@pytest.mark.db
def test_game_summary_rejects_unknown_language(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get(SUMMARY, query_string={"lang": "klingon"})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": "lang"}


@pytest.mark.db
def test_missed_answer(add_user: AddUser, login: Login, client: FlaskClient, connection: Connection) -> None:
    add_user()
    login("alice", PASSWORD)
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        achievements = [make_achievement("easy", global_percent=90.0), make_achievement("first", global_percent=95.0)]
        dlc = make_set(1, dlc_app_id=621, names={Language.ENGLISH: "Peer Review"}, achievements=[make_achievement("dlc", global_percent=70.0)])
        session.add(make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=achievements), dlc]))
        alice = PlayerAccount(platform=Platform.STEAM, external_id="1", name="Alice", display_name="A", is_public=True, game_details_public=True, avatar_url="a.jpg")
        bob = PlayerAccount(platform=Platform.STEAM, external_id="2", name="Bob", display_name="B", is_public=True, game_details_public=True)
        session.add_all([alice, bob])
        session.flush()
        for account, playtime in ((alice, 600), (bob, 30)):
            session.add(
                OwnedGame(
                    account_id=account.id,
                    app_id=620,
                    playtime_minutes=playtime,
                    achievements_playtime=playtime,
                    achievements_fetched_at=FETCHED_AT,
                    achievements_status=AchievementsStatus.FETCHED,
                )
            )
        session.flush()
        session.add_all([
            UnlockedAchievement(account_id=alice.id, app_id=620, api_name="first"),
            UnlockedAchievement(account_id=bob.id, app_id=620, api_name="first"),
            UnlockedAchievement(account_id=bob.id, app_id=620, api_name="easy"),
        ])
        session.commit()
        alice_id = alice.id

    response = client.get(MISSED, query_string={"limit": "1"})

    assert response.status_code == 200
    assert response.get_json() == {
        "items": [
            {
                "app_id": 620,
                "game_name": "Portal 2",
                "header_url": None,
                "api_name": "easy",
                # No translation in the database
                "name": None,
                "description": None,
                "hidden": False,
                "icon_url": "easy.jpg",
                "icon_gray_url": "easy_gray.jpg",
                "global_percent": 90.0,
                "achievement_set": None,
                "missing": [{"account_id": alice_id, "name": "Alice", "avatar_url": "a.jpg", "playtime_minutes": 600}],
                "owners": 2,
            }
        ],
        # The DLC achievement both lack
        "has_more": True,
        "not_counted_games": 0,
    }
    dlc_row = client.get(MISSED).get_json()["items"][1]
    assert dlc_row["achievement_set"] == {"set_id": 1, "name": "Peer Review", "dlc_app_id": 621}
    assert [account["name"] for account in dlc_row["missing"]] == ["Alice", "Bob"]
    assert len(client.get(MISSED, query_string={"hide_dlc": "1"}).get_json()["items"]) == 1


@pytest.mark.db
@pytest.mark.parametrize(("parameter", "value"), [("player", "424242"), ("app_id", "424242")])
def test_missed_with_unknown_ids_is_not_found(add_user: AddUser, login: Login, client: FlaskClient, parameter: str, value: str) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get(MISSED, query_string={parameter: value})

    assert response.status_code == 404
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.db
@pytest.mark.parametrize(
    ("parameter", "value"),
    [("per_game", "0"), ("per_player", "x"), ("limit", "201"), ("limit", "0"), ("most_of_us", "yes"), ("hide_dlc", "2"), ("lang", "klingon")],
)
def test_missed_rejects_invalid_parameters(add_user: AddUser, login: Login, client: FlaskClient, parameter: str, value: str) -> None:
    add_user()
    login("alice", PASSWORD)

    response = client.get(MISSED, query_string={parameter: value})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}
