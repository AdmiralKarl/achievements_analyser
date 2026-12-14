"""?group= and ?members= on every endpoint that takes them. Tests marked db run against the PostgreSQL test container.

What the filter does to a list is tested with the repositories in tests/database.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Final

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token

pytestmark = [pytest.mark.db, pytest.mark.usefixtures("logged_in")]

# Per endpoint: the accounts its answer is about
ACCOUNTS: Final[dict[str, Callable[[Any], list[int]]]] = {
    "/api/stats/achievements/missed": lambda answer: [account["account_id"] for item in answer["items"] for account in item["missing"]],
    "/api/stats/achievements/rarest": lambda answer: [account["account_id"] for item in answer["items"] for account in item["unlocked_by"]],
    "/api/stats/accounts/progress": lambda answer: [account["account_id"] for account in answer],
    "/api/stats/accounts/rare-unlocks": lambda answer: [account["account_id"] for account in answer["accounts"]],
    "/api/stats/unlocks/recent": lambda answer: [group["account"]["account_id"] for group in answer["items"]],
    "/api/games/620/accounts": lambda answer: [account["account_id"] for account in answer],
    "/api/games/620/achievements/a/accounts": lambda answer: [account["account_id"] for account in answer],
}
SUMMARY: Final = "/api/stats/unlocks/summary"
PATHS: Final = [*ACCOUNTS, SUMMARY]


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


@pytest.fixture
def accounts(connection: Connection) -> list[int]:
    """Ada, Ben, Cleo and Dora, who is private. Each has one of two achievements of a game and lacks the other."""
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, sets=[make_set(achievements=[make_achievement("a", global_percent=0.5), make_achievement("b")])]))
        added = [
            PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=name != "Dora", game_details_public=name != "Dora")
            for name in ("Ada", "Ben", "Cleo", "Dora")
        ]
        session.add_all(added)
        session.flush()
        now = datetime.now(UTC)
        session.add_all(OwnedGame(account_id=account.id, app_id=620, playtime_minutes=1, achievements_fetched_at=now) for account in added)
        session.flush()
        session.add_all(UnlockedAchievement(account_id=account.id, app_id=620, api_name="a", unlocked_at=now) for account in added)
        session.commit()
        return [account.id for account in added]


def _error(client: FlaskClient, path: str, query: dict[str, str]) -> tuple[int, str, dict[str, str]]:
    response = client.get(path, query_string=query)
    answer = response.get_json()["response"]
    return response.status_code, answer["code"], answer["details"]


@pytest.mark.parametrize("path", ACCOUNTS)
def test_only_the_members_count(client: FlaskClient, accounts: list[int], path: str) -> None:
    ada, ben, cleo, dora = accounts
    body = {"name": "Koop", "members": [ada, ben]}
    group = client.post("/api/groups", json=body, headers={"X-XSRF-Token": csrf_token(client)}).get_json()["group_id"]

    def listed(query: dict[str, str]) -> list[int]:
        return sorted(ACCOUNTS[path](client.get(path, query_string=query).get_json()))

    assert listed({}) == [ada, ben, cleo]
    assert listed({"group": str(group)}) == [ada, ben]
    assert listed({"members": f"{cleo},{ben}"}) == [ben, cleo]
    # Private, so she is left out
    assert listed({"members": f"{ada},{dora}"}) == [ada]


def test_the_summary_counts_the_members(client: FlaskClient, accounts: list[int]) -> None:
    ada, ben, *_ = accounts

    assert client.get(SUMMARY).get_json()["recent"]["unlocks"] == 3
    assert client.get(SUMMARY, query_string={"members": f"{ada},{ben}"}).get_json()["recent"]["unlocks"] == 2


@pytest.mark.parametrize("path", PATHS)
def test_refused_groups(client: FlaskClient, accounts: list[int], path: str) -> None:
    ada, ben, *_ = accounts
    invalid_members = (400, "invalid_parameter", {"parameter": "members"})

    assert _error(client, path, {"group": "x"}) == (400, "invalid_parameter", {"parameter": "group"})
    assert _error(client, path, {"group": "424242"}) == (404, "not_found", {"parameter": "group"})
    assert _error(client, path, {"members": ""}) == invalid_members
    assert _error(client, path, {"members": f"{ada},{ada}"}) == invalid_members
    assert _error(client, path, {"members": ",".join(str(number) for number in range(1, 12))}) == invalid_members
    assert _error(client, path, {"members": f"{ada},424242"}) == (404, "not_found", {"parameter": "members"})
    assert _error(client, path, {"group": "1", "members": f"{ada},{ben}"}) == invalid_members
