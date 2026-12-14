"""What was stored of a private account: only admin sees it, and only on the account's own pages. Needs Docker."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, Final

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import AchievementsStatus, Platform
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from tests.factories import make_achievement, make_game, make_set
from tests.web.web_testing import PASSWORD, AddUser, Login

pytestmark = pytest.mark.db

UNLOCKED_AT: Final = datetime(2026, 10, 3, 12, 30, tzinfo=UTC)


def _add_hidden_account(connection: Connection) -> int:
    """An account with hidden game details that unlocked one of two achievements while it was public."""
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        session.add(make_game(620, sets=[make_set(achievements=[make_achievement("a", global_percent=2.5), make_achievement("b")])]))
        account = PlayerAccount(
            platform=Platform.STEAM, external_id="1", name="Henry", display_name="H", is_public=True, game_details_public=False
        )
        session.add(account)
        session.flush()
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
        session.add(UnlockedAchievement(account_id=account.id, app_id=620, api_name="a", unlocked_at=UNLOCKED_AT))
        session.commit()
        return account.id


def _get(client: FlaskClient, path: str, account_id: int) -> Any:
    response = client.get(path.format(id=account_id))
    assert response.status_code == 200
    return response.get_json()


@pytest.mark.parametrize(("roles", "shown"), [((), False), (("user_manager",), False), (("admin",), True)])
def test_only_admin_sees_the_stored_data_on_the_account_pages(
    client: FlaskClient, connection: Connection, add_user: AddUser, login: Login, roles: Sequence[str], shown: bool
) -> None:
    hidden = _add_hidden_account(connection)
    add_user(roles=roles)
    login("alice", PASSWORD)

    account = _get(client, "/api/accounts/{id}", hidden)
    assert (account["visibility"], account["data_shown"]) == ("game_details_hidden", shown)
    assert _get(client, "/api/accounts", hidden) == [account]

    assert len(_get(client, "/api/accounts/{id}/games", hidden)) == (1 if shown else 0)
    overview = _get(client, "/api/accounts/{id}/stats/overview", hidden)
    assert (overview["games"] is not None, overview["perfect_games"]) == ((True, 0) if shown else (False, None))
    assert _get(client, "/api/accounts/{id}/stats/achievements/open", hidden)["total"] == (1 if shown else 0)
    rarest = _get(client, "/api/accounts/{id}/stats/achievements/rarest", hidden)
    assert (rarest["total"], rarest["not_counted_games"]) == ((1, 0) if shown else (0, None))
    assert sum(_get(client, "/api/accounts/{id}/stats/achievements/global-percentage-distribution", hidden)["unlocked"]) == (1 if shown else 0)
    assert _get(client, "/api/accounts/{id}/stats/unlocks/recent", hidden)["total"] == (1 if shown else 0)
    assert len(_get(client, "/api/accounts/{id}/stats/unlocks/per-day", hidden)["days"]) == (1 if shown else 0)


def test_admin_still_sees_no_private_account_in_lists_over_all_players(
    client: FlaskClient, connection: Connection, add_user: AddUser, login: Login
) -> None:
    hidden = _add_hidden_account(connection)
    add_user(roles=("admin",))
    login("alice", PASSWORD)

    assert _get(client, "/api/stats/accounts/progress", hidden) == []
    assert _get(client, "/api/stats/unlocks/recent", hidden)["total"] == 0
    assert _get(client, "/api/stats/unlocks/recent?player={id}", hidden)["total"] == 0
    assert _get(client, "/api/stats/accounts/rare-unlocks", hidden)["accounts"] == []
