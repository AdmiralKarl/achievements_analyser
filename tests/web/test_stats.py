"""GET /api/stats/... Tests marked db run against the PostgreSQL test container."""

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.database.models import OwnedGame, PlayerAccount
from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.game_dto import AchievementText
from achievements_analyser.game_enums import Language, Platform
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login


SUMMARY = "/api/stats/games/global-percentage-summary"
PATHS = ["/api/stats/overview", "/api/stats/achievements/global-percentage-distribution", SUMMARY]


@pytest.mark.parametrize("path", PATHS)
def test_stats_need_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


@pytest.mark.db
def test_overview_answer(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get("/api/stats/overview")

    assert response.status_code == 200
    assert response.get_json() == {
        "games": {
            "total": 0,
            "with_achievements": 0,
            "without_achievements": 0,
            "by_app_type": {"beta": 0, "demo": 0, "game": 0, "mod": 0, "software": 0},
        },
        "achievements": {"total": 0},
        "accounts": {"total": 0},
    }


@pytest.mark.db
def test_global_percentage_distribution_answer(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get("/api/stats/achievements/global-percentage-distribution")

    assert response.status_code == 200
    assert response.get_json() == {"bin_width": StatsRepository.PERCENT_BIN_WIDTH, "counts": [0] * StatsRepository.percent_bins()}


@pytest.mark.db
@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("account", ["x", "-1", "1.5", "", "99999999999"])
def test_invalid_account_filter_is_rejected(add_user: AddUser, login: Login, client: FlaskClient, path: str, account: str) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get(path, query_string={"account": account})

    assert response.status_code == 400
    assert response.get_json()["response"]["code"] == "invalid_parameter"
    assert response.get_json()["response"]["details"] == {"parameter": "account"}


@pytest.mark.db
@pytest.mark.parametrize("path", PATHS)
def test_unknown_account_in_filter_is_not_found(add_user: AddUser, login: Login, client: FlaskClient, path: str) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get(path, query_string={"account": "424242"})

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"


@pytest.mark.db
def test_account_filter_reaches_the_statistics(add_user: AddUser, login: Login, client: FlaskClient, connection: Connection) -> None:
    # Written through the test's connection, so the app sees it and it is rolled back afterwards
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add_all([make_game(620, sets=[make_set(achievements=[make_achievement("a", global_percent=12.0)])]), make_game(570)])
        account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="x", display_name="x", is_public=True)
        session.add(account)
        session.flush()
        session.add(OwnedGame(account_id=account.id, app_id=620, playtime_minutes=1))
        session.commit()
        account_id = account.id
    add_user()
    login("georg", PASSWORD)

    overview = client.get("/api/stats/overview", query_string={"account": account_id}).get_json()
    distribution = client.get("/api/stats/achievements/global-percentage-distribution", query_string={"account": account_id}).get_json()

    assert (overview["games"]["total"], overview["achievements"]["total"], overview["accounts"]["total"]) == (1, 1, 1)
    assert sum(distribution["counts"]) == 1
    assert client.get("/api/stats/overview").get_json()["games"]["total"] == 2


@pytest.mark.db
def test_global_percentage_summary_answer(add_user: AddUser, login: Login, client: FlaskClient, connection: Connection) -> None:
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "…")}
    english_only = {Language.ENGLISH: AchievementText("Tea Time", "…")}
    achievements = [
        make_achievement("rare", global_percent=2.5, texts=texts),
        make_achievement("common", global_percent=80.0, texts=english_only),
    ]
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=achievements)]))
        session.commit()
    add_user()
    login("georg", PASSWORD)

    response = client.get(SUMMARY, query_string={"lang": "german"})

    assert response.status_code == 200
    # The game and the common achievement have no German name: English instead
    assert response.get_json() == [
        {
            "app_id": 620,
            "name": "Portal 2",
            "achievement_count": 2,
            "average": 41.25,
            "rarest": {"api_name": "rare", "name": "Weckruf", "global_percent": 2.5},
            "most_common": {"api_name": "common", "name": "Tea Time", "global_percent": 80.0},
        }
    ]


@pytest.mark.db
def test_global_percentage_summary_rejects_unknown_language(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("georg", PASSWORD)

    response = client.get(SUMMARY, query_string={"lang": "klingon"})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": "lang"}
