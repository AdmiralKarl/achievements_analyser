"""The endpoints about unlocks over time (T10). Tests marked db run against the PostgreSQL test container.

The queries are tested in tests/database/repositories/test_unlock_feed_repository.py; here the answers' shape and parameters.
"""

from datetime import UTC, datetime
from typing import Final, NamedTuple, Optional

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.web.time_zones import CURRENT_NAMES
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login

FEED: Final = "/api/stats/unlocks/recent"
SUMMARY: Final = "/api/stats/unlocks/summary"
ACCOUNT_FEED: Final = "/api/accounts/{id}/stats/unlocks/recent"
PER_DAY: Final = "/api/accounts/{id}/stats/unlocks/per-day"
UNDATED: Final = "/api/accounts/{id}/stats/unlocks/undated"
FETCHED_AT: Final = datetime(2026, 10, 20, 8, 0, tzinfo=UTC)
# In Berlin it is already October 4, 0:30
UNLOCKED_AT: Final = datetime(2026, 10, 3, 22, 30, tzinfo=UTC)


class World(NamedTuple):
    alice: int
    private: int


def _add_world(connection: Connection) -> World:
    """Alice has one achievement of Portal 2 with a time and one without; Grace is private.

    Written through the test's connection, so the app sees it and it is rolled back afterwards.
    """
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "Wach auf")}
    achievements = [make_achievement("dated", global_percent=0.5, texts=texts), make_achievement("undated", global_percent=70.0)]
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=achievements)]))
        alice, private = (
            PlayerAccount(
                platform=Platform.STEAM,
                external_id=name,
                name=name,
                display_name=name,
                is_public=is_public,
                game_details_public=is_public,
                avatar_url="a.jpg",
                last_fetched_at=FETCHED_AT,
            )
            for name, is_public in (("Alice", True), ("Grace", False))
        )
        session.add_all([alice, private])
        session.flush()
        for account in (alice, private):
            session.add(
                OwnedGame(
                    account_id=account.id,
                    app_id=620,
                    playtime_minutes=10,
                    achievements_playtime=10,
                    achievements_fetched_at=FETCHED_AT,
                    achievements_status=AchievementsStatus.FETCHED,
                )
            )
        session.flush()
        for account in (alice, private):
            session.add_all([
                UnlockedAchievement(account_id=account.id, app_id=620, api_name="dated", unlocked_at=UNLOCKED_AT),
                UnlockedAchievement(account_id=account.id, app_id=620, api_name="undated"),
            ])
        session.commit()
        return World(alice.id, private.id)


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


@pytest.mark.parametrize("path", [FEED, SUMMARY, ACCOUNT_FEED.format(id=1), PER_DAY.format(id=1), UNDATED.format(id=1)])
def test_needs_a_login(offline_app: Flask, path: str) -> None:
    assert offline_app.test_client().get(path).status_code == 401


# The group names the game
ACHIEVEMENT: Final = {
    "api_name": "dated",
    "name": "Weckruf",
    "description": "Wach auf",
    "hidden": False,
    "icon_url": "dated.jpg",
    "icon_gray_url": "dated_gray.jpg",
    "global_percent": 0.5,
    "achievement_set": None,
}
GROUP: Final = {
    "app_id": 620,
    "game_name": "Portal 2",
    "header_url": None,
    "day": "2026-10-04",
    "count": 1,
    "rarest_percent": 0.5,
    "first_unlocked_at": "2026-10-03T22:30:00Z",
    "last_unlocked_at": "2026-10-03T22:30:00Z",
    "achievements": [ACHIEVEMENT | {"unlocked_at": "2026-10-03T22:30:00Z"}],
}
PAGE: Final = {
    "days": [{"day": "2026-10-04", "count": 1}],
    "total": 1,
    "page": 1,
    "page_size": 50,
    "unlocks": 1,
    "undated": 1,
    "not_counted_games": 0,
}
EMPTY_PAGE: Final = {"items": [], "days": [], "total": 0, "page": 1, "page_size": 50, "unlocks": 0, "undated": 0, "not_counted_games": 0}
IN_GERMANY: Final = {"lang": "german", "tz": "Europe/Berlin"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_feed_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(FEED, query_string=IN_GERMANY)

    assert response.status_code == 200
    account = {"account_id": world.alice, "name": "Alice", "avatar_url": "a.jpg"}
    assert response.get_json() == PAGE | {"items": [GROUP | {"account": account}]}
    # Without tz the days are those of UTC
    assert client.get(FEED).get_json()["days"] == [{"day": "2026-10-03", "count": 1}]
    assert client.get(FEED, query_string={"player": str(world.alice)}).get_json()["total"] == 1
    assert client.get(FEED, query_string={"player": str(world.private)}).get_json() == EMPTY_PAGE
    assert client.get(FEED, query_string={"rare": "1", "app_id": "620"}).get_json()["undated"] == 0


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_account_feed_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(ACCOUNT_FEED.format(id=world.alice), query_string=IN_GERMANY)

    assert response.status_code == 200
    assert response.get_json() == PAGE | {"items": [GROUP]}
    unknown = dict.fromkeys(["unlocks", "undated", "not_counted_games"])
    assert client.get(ACCOUNT_FEED.format(id=world.private)).get_json() == EMPTY_PAGE | unknown


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("period", "unlocks"),
    [
        ({"year": "2026"}, 1),
        ({"year": "2025"}, 0),
        ({"day": "2026-10-04"}, 1),
        ({"day": "2026-10-03"}, 0),
        # October 4, 2026 is a Sunday; week 40 is September 30 to October 6
        ({"week": "40", "weekday": "7"}, 1),
        ({"week": "40", "weekday": "6"}, 0),
        ({"week": "41", "weekday": "7"}, 0),
    ],
)
def test_account_feed_periods(client: FlaskClient, connection: Connection, period: dict[str, str], unlocks: int) -> None:
    world = _add_world(connection)

    answer = client.get(ACCOUNT_FEED.format(id=world.alice), query_string={"tz": "Europe/Berlin"} | period).get_json()

    assert (answer["unlocks"], answer["undated"]) == (unlocks, 1)


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_per_day_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(PER_DAY.format(id=world.alice), query_string={"tz": "Europe/Berlin"})

    assert response.status_code == 200
    assert response.get_json() == {"days": [{"day": "2026-10-04", "count": 1}], "undated": 1, "not_counted_games": 0}
    private = client.get(PER_DAY.format(id=world.private))
    assert (private.status_code, private.get_json()) == (200, {"days": [], "undated": None, "not_counted_games": None})


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_the_database_knows_the_time_zones_of_browsers(client: FlaskClient, connection: Connection) -> None:
    """Also the old names Chrome reports: PostgreSQL itself fails on them."""
    world = _add_world(connection)
    names = ["UTC", "Etc/GMT+5", "Europe/Berlin", "Asia/Kolkata", *CURRENT_NAMES]

    answers = {name: client.get(PER_DAY.format(id=world.alice), query_string={"tz": name}).status_code for name in names}

    assert answers == dict.fromkeys(names, 200)


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_undated_answer(client: FlaskClient, connection: Connection) -> None:
    world = _add_world(connection)

    response = client.get(UNDATED.format(id=world.alice))

    assert response.status_code == 200
    answer = response.get_json()
    assert [(item["api_name"], item["unlocked_at"], item["owners"], item["have"]) for item in answer["items"]] == [("undated", None, 1, 1)]
    assert (answer["total"], answer["page"], answer["page_size"]) == (1, 1, 50)
    assert client.get(UNDATED.format(id=world.alice), query_string={"rare": "1"}).get_json()["items"] == []
    assert client.get(UNDATED.format(id=world.private)).get_json()["items"] == []


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_summary_answer(client: FlaskClient, connection: Connection) -> None:
    assert client.get(SUMMARY).get_json() == {
        "recent": {"days": 30, "unlocks": 0},
        "rare": {"below": 1, "achievements": 0},
        "last_fetched_at": None,
    }
    _add_world(connection)

    response = client.get(SUMMARY)

    assert response.status_code == 200
    # How many are recent depends on today; the repository's test covers that
    assert response.get_json()["last_fetched_at"] == "2026-10-20T08:00:00Z"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("path", "query", "parameter"),
    [
        (FEED, {"player": "424242"}, "player"),
        (FEED, {"app_id": "424242"}, "app_id"),
        (ACCOUNT_FEED, {"app_id": "424242"}, "app_id"),
        (UNDATED, {"app_id": "424242"}, "app_id"),
        (ACCOUNT_FEED.format(id=424242), {}, None),
        (PER_DAY.format(id=424242), {}, None),
        (UNDATED.format(id=424242), {}, None),
    ],
)
def test_unknown_ids_are_not_found(
    client: FlaskClient, connection: Connection, path: str, query: dict[str, str], parameter: Optional[str]
) -> None:
    world = _add_world(connection)

    response = client.get(path.format(id=world.alice), query_string=query)

    assert response.status_code == 404
    assert response.get_json()["response"]["details"] == ({} if parameter is None else {"parameter": parameter})


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("path", "query", "parameter"),
    [
        (FEED, "tz=Europe/Nowhere", "tz"),
        (FEED, "page=0", "page"),
        (FEED, "page_size=101", "page_size"),
        (FEED, "rare=2", "rare"),
        (FEED, "player=x", "player"),
        (FEED, "lang=klingon", "lang"),
        (PER_DAY, "tz=", "tz"),
        (UNDATED, "rare=x", "rare"),
        (ACCOUNT_FEED, "tz=CET-1CEST", "tz"),
        # Python knows this second name, the database does not
        (FEED, "tz=US/Eastern", "tz"),
        (ACCOUNT_FEED, "tz=US/Eastern", "tz"),
        (PER_DAY, "tz=US/Eastern", "tz"),
        (ACCOUNT_FEED, "year=0", "year"),
        (ACCOUNT_FEED, "day=2026-02-30", "day"),
        (ACCOUNT_FEED, "week=53&weekday=1", "week"),
        (ACCOUNT_FEED, "week=1&weekday=0", "weekday"),
        (ACCOUNT_FEED, "week=1", "weekday"),
        (ACCOUNT_FEED, "weekday=1", "week"),
        (ACCOUNT_FEED, "year=2026&day=2026-01-01", "day"),
        (ACCOUNT_FEED, "year=2026&week=1&weekday=1", "week"),
        (ACCOUNT_FEED, "day=2026-01-01&week=1&weekday=1", "week"),
    ],
)
def test_invalid_parameters(client: FlaskClient, path: str, query: str, parameter: str) -> None:
    response = client.get(f"{path.format(id=424242)}?{query}")

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}
