"""The achievement search (T13). Tests marked db run against the PostgreSQL test container.

What is found and in which order is tested in tests/database/repositories/test_achievement_search_repository.py; here the answer's
shape and the parameters.
"""

from typing import Final

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_dto import AchievementText
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import PlayerAccount
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login

SEARCH: Final = "/api/achievements/search"


def _add_games(connection: Connection) -> list[int]:
    """Two games with a "Wake Up Call" each, the second one only in English; returns the ids of two accounts without games.

    Written through the test's connection, so the app sees it and it is rolled back afterwards.
    """
    english = AchievementText("Wake Up Call", "Finish the chapter")
    texts = {Language.ENGLISH: english, Language.GERMAN: AchievementText("Weckruf", "Beende das Kapitel")}
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        wake = make_achievement("wake", global_percent=70.0, texts=texts, hidden=True)
        session.add(make_game(620, names={Language.ENGLISH: "Portal 2"}, sets=[make_set(achievements=[wake])]))
        other = make_achievement("other", global_percent=5.0, texts={Language.ENGLISH: english})
        session.add(make_game(400, sets=[make_set(achievements=[other])]))
        accounts = [
            PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=True, game_details_public=True) for name in ("a", "b")
        ]
        session.add_all(accounts)
        session.commit()
        return [account.id for account in accounts]


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


def test_needs_a_login(offline_app: Flask) -> None:
    assert offline_app.test_client().get(SEARCH, query_string={"q": "portal"}).status_code == 401


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_search_answer(client: FlaskClient, connection: Connection) -> None:
    _add_games(connection)

    response = client.get(SEARCH, query_string={"q": "  wake  up ", "lang": "german", "page_size": "1"})

    assert response.status_code == 200
    assert response.get_json() == {
        "items": [
            {
                "app_id": 620,
                "game_name": "Portal 2",
                "header_url": None,
                "api_name": "wake",
                "name": "Weckruf",
                "description": "Beende das Kapitel",
                "hidden": True,
                "icon_url": "wake.jpg",
                "icon_gray_url": "wake_gray.jpg",
                "global_percent": 70.0,
                "achievement_set": None,
                "name_english": "Wake Up Call",
                "found_in": "name_english",
                "owners": 0,
                "have": 0,
            }
        ],
        "total": 2,
        "games": 2,
        "page": 1,
        "page_size": 1,
    }


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_search_filters(client: FlaskClient, connection: Connection) -> None:
    accounts = _add_games(connection)

    def names(**parameters: str) -> list[str]:
        response = client.get(SEARCH, query_string={"lang": "german", **parameters})
        assert response.status_code == 200
        return [item["api_name"] for item in response.get_json()["items"]]

    assert names(q="wake up", app_id="400") == ["other"]
    assert names(q="kapitel") == []
    assert names(q="kapitel", descriptions="1") == ["wake"]
    # A group changes who is counted, not the hits
    assert names(q="wake up", members=",".join(map(str, accounts))) == ["wake", "other"]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(("parameter", "value"), [("app_id", "424242"), ("group", "424242"), ("members", "424242,424243")])
def test_search_with_unknown_ids_is_not_found(client: FlaskClient, parameter: str, value: str) -> None:
    response = client.get(SEARCH, query_string={"q": "portal", parameter: value})

    assert response.status_code == 404
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize(
    ("parameter", "value"),
    [("q", "ab"), ("q", "a" * 101), ("descriptions", "2"), ("app_id", "x"), ("page", "0"), ("page_size", "101"), ("lang", "klingon")],
)
def test_search_rejects_invalid_parameters(client: FlaskClient, parameter: str, value: str) -> None:
    response = client.get(SEARCH, query_string={"q": "portal", parameter: value})

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_search_needs_a_text(client: FlaskClient) -> None:
    assert client.get(SEARCH).get_json()["response"]["details"] == {"parameter": "q"}
