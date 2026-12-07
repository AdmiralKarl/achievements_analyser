"""AchievementListRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.dto.achievement_list import (
    AchievementAccount,
    MissedAchievementQuery,
    OpenAchievementQuery,
    SetLabel,
)
from achievements_analyser.game_dto import AchievementText
from achievements_analyser.game_enums import Language, Platform
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)


def _add_game(session: Session, app_id: int, *percentages: float, archived: tuple[float, ...] = ()) -> None:
    """Achievements a0, a1, ... with the given global percentages; the archived ones are called x0, x1, ..."""
    achievements = [make_achievement(f"a{index}", global_percent=percent) for index, percent in enumerate(percentages)]
    achievements += [make_achievement(f"x{index}", global_percent=percent, archived=True) for index, percent in enumerate(archived)]
    session.add(make_game(app_id, sets=[make_set(achievements=achievements)]))
    session.flush()


def _add_account(session: Session, name: str, *, is_public: bool = True) -> int:
    account = PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=is_public)
    session.add(account)
    session.flush()
    return account.id


def _own(session: Session, account_id: int, app_id: int, *unlocked: str, fetched: bool = True, playtime: int = 1) -> None:
    session.add(
        OwnedGame(
            account_id=account_id,
            app_id=app_id,
            playtime_minutes=playtime,
            achievements_playtime=playtime if fetched else None,
            achievements_fetched_at=FETCHED_AT if fetched else None,
        )
    )
    session.flush()
    session.add_all(UnlockedAchievement(account_id=account_id, app_id=app_id, api_name=name) for name in unlocked)
    session.flush()


def _open_query(
    *, started_only: bool = True, per_game: Optional[int] = None, app_id: Optional[int] = None, page: int = 1, page_size: int = 50
) -> OpenAchievementQuery:
    return OpenAchievementQuery(started_only=started_only, per_game=per_game, app_id=app_id, page=page, page_size=page_size)


def _open(
    session: Session, account_id: int, *, started_only: bool = True, per_game: Optional[int] = None, app_id: Optional[int] = None
) -> list[tuple[int, str]]:
    query = _open_query(started_only=started_only, per_game=per_game, app_id=app_id)
    page = AchievementListRepository(session).open_achievements(account_id, Language.ENGLISH, query)
    return [(item.achievement.app_id, item.achievement.api_name) for item in page.items]


def _missed_query(
    *,
    members: Optional[Collection[int]] = None,
    per_game: Optional[int] = None,
    per_player: Optional[int] = None,
    player: Optional[int] = None,
    app_id: Optional[int] = None,
    most_of_us: bool = False,
    hide_dlc: bool = False,
    limit: int = 200,
) -> MissedAchievementQuery:
    return MissedAchievementQuery(
        members=members,
        per_game=per_game,
        per_player=per_player,
        player=player,
        app_id=app_id,
        most_of_us=most_of_us,
        hide_dlc=hide_dlc,
        limit=limit,
    )


def _missed(
    session: Session,
    *,
    per_game: Optional[int] = None,
    per_player: Optional[int] = None,
    player: Optional[int] = None,
    app_id: Optional[int] = None,
    most_of_us: bool = False,
    hide_dlc: bool = False,
    limit: int = 200,
) -> list[tuple[int, str]]:
    query = _missed_query(
        per_game=per_game, per_player=per_player, player=player, app_id=app_id, most_of_us=most_of_us, hide_dlc=hide_dlc, limit=limit
    )
    result = AchievementListRepository(session).missed_achievements(Language.ENGLISH, query)
    return [(item.achievement.app_id, item.achievement.api_name) for item in result.items]


# --- Open achievements of one account ---


def test_open_achievements_most_common_first(session: Session):
    _add_game(session, 1, 10.0, 90.0, 50.0, archived=(99.0,))
    _add_game(session, 2, 70.0, 5.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a2")
    _own(session, alice, 2, "a1")

    assert _open(session, alice) == [(1, "a1"), (2, "a0"), (1, "a0")]


def test_open_achievements_only_in_counted_and_started_games(session: Session):
    _add_game(session, 1, 50.0, 40.0)
    _add_game(session, 2, 60.0, archived=(10.0,))
    _add_game(session, 3, 70.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a0")
    # An unlock of an archived achievement does not start a game
    _own(session, alice, 2, "x0")
    # Never fetched: unknown, left out even with "all games"
    _own(session, alice, 3, fetched=False)

    assert _open(session, alice) == [(1, "a1")]
    assert _open(session, alice, started_only=False) == [(2, "a0"), (1, "a1")]
    assert AchievementListRepository(session).open_achievements(alice, Language.ENGLISH, _open_query()).not_counted_games == 1


def test_open_achievements_per_game_and_pages(session: Session):
    _add_game(session, 1, 90.0, 80.0, 70.0, 1.0)
    _add_game(session, 2, 85.0, 75.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a3")
    _own(session, alice, 2, "a1")
    repository = AchievementListRepository(session)

    capped = repository.open_achievements(alice, Language.ENGLISH, _open_query(per_game=2))

    assert [(item.achievement.app_id, item.achievement.api_name) for item in capped.items] == [(1, "a0"), (2, "a0"), (1, "a1")]
    assert capped.total == 3
    # The limit does not apply to a filtered game
    assert _open(session, alice, per_game=2, app_id=1) == [(1, "a0"), (1, "a1"), (1, "a2")]
    second = repository.open_achievements(alice, Language.ENGLISH, _open_query(page=2, page_size=2))
    assert [(item.achievement.app_id, item.achievement.api_name) for item in second.items] == [(1, "a1"), (1, "a2")]
    assert (second.total, second.page, second.page_size) == (4, 2, 2)
    assert _open(session, alice, app_id=2) == [(2, "a0")]


def test_open_achievements_count_who_of_us_has_them(session: Session):
    _add_game(session, 1, 90.0, 80.0, 1.0)
    _add_game(session, 2, 50.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    carol = _add_account(session, "carol", is_public=False)
    dave = _add_account(session, "dave")
    _own(session, alice, 1, "a2")
    _own(session, bob, 1, "a0")
    # Private, or owning without a start: neither counts
    _own(session, carol, 1, "a0", "a1")
    _own(session, dave, 1)
    # Only Alice owns game 2, without a start
    _own(session, alice, 2)

    page = AchievementListRepository(session).open_achievements(alice, Language.ENGLISH, _open_query(started_only=False))

    assert [(item.achievement.app_id, item.achievement.api_name, item.owners, item.have) for item in page.items] == [
        (1, "a0", 2, 1),
        (1, "a1", 2, 0),
        (2, "a0", 0, 0),
    ]


def test_achievement_accounts(session: Session):
    _add_game(session, 1, 90.0, 80.0, archived=(5.0,))
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    carol = _add_account(session, "carol", is_public=False)
    dave = _add_account(session, "dave")
    erin = _add_account(session, "erin")
    _own(session, bob, 1, "a1", playtime=300)
    _own(session, alice, 1, "a0", "a1", playtime=10)
    _own(session, carol, 1, "a0", "a1")
    # Owns the game without a start; Erin's only unlock is archived, which starts nothing
    _own(session, dave, 1)
    _own(session, erin, 1, "x0")
    unlocked_at = datetime(2026, 10, 3, tzinfo=UTC)
    session.query(UnlockedAchievement).filter_by(account_id=alice, api_name="a0").update({"unlocked_at": unlocked_at})
    repository = AchievementListRepository(session)

    accounts = repository.achievement_accounts(1, "a0")

    assert accounts == [
        AchievementAccount(alice, "alice", None, 10, True, unlocked_at),
        AchievementAccount(bob, "bob", None, 300, False, None),
    ]
    assert repository.achievement_accounts(1, "x0") is None
    assert repository.achievement_accounts(1, "unknown") is None
    assert repository.achievement_accounts(2, "a0") is None


def test_open_achievement_texts_and_sets(session: Session):
    texts = {Language.ENGLISH: AchievementText("Peer", "Finish it"), Language.GERMAN: AchievementText("Kollege", "")}
    session.add(
        make_game(
            620,
            names={Language.ENGLISH: "Portal 2"},
            sets=[
                make_set(achievements=[make_achievement("base", global_percent=90.0, texts=texts)]),
                make_set(1, dlc_app_id=621, names={Language.ENGLISH: "Peer Review"}, achievements=[make_achievement("dlc", global_percent=80.0)]),
                make_set(2, names={Language.GERMAN: "Koop", Language.ENGLISH: "Coop"}, achievements=[make_achievement("coop", global_percent=70.0)]),
                make_set(3, achievements=[make_achievement("done", global_percent=1.0)]),
            ],
        )
    )
    session.flush()
    alice = _add_account(session, "alice")
    _own(session, alice, 620, "done")

    page = AchievementListRepository(session).open_achievements(alice, Language.GERMAN, _open_query())

    base, dlc, coop = (item.achievement for item in page.items)
    assert (base.game_name, base.name, base.description, base.achievement_set) == ("Portal 2", "Kollege", "", None)
    assert (base.icon_url, base.icon_gray_url, base.hidden) == ("base.jpg", "base_gray.jpg", False)
    assert dlc.achievement_set == SetLabel(1, "Peer Review", 621)
    assert coop.achievement_set == SetLabel(2, "Koop", None)


# --- Easily missed, over all accounts ---


def test_missed_one_row_per_achievement(session: Session):
    _add_game(session, 1, 90.0, 80.0, 70.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    carol = _add_account(session, "carol", is_public=False)
    dave = _add_account(session, "dave")
    _own(session, alice, 1, "a0", playtime=10)
    _own(session, bob, 1, "a2", playtime=500)
    _own(session, carol, 1, "a2")
    # Owns the game, but never started it: lacks everything, which says nothing
    _own(session, dave, 1)

    result = AchievementListRepository(session).missed_achievements(Language.ENGLISH, _missed_query())

    rows = [(item.achievement.api_name, [account.name for account in item.missing], item.owners) for item in result.items]
    assert rows == [("a0", ["bob"], 2), ("a1", ["bob", "alice"], 2), ("a2", ["alice"], 2)]
    assert result.items[1].missing[0].playtime_minutes == 500
    assert result.has_more is False


def test_missed_per_game_then_per_player(session: Session):
    _add_game(session, 1, 99.0, 98.0, 97.0, 1.0)
    _add_game(session, 2, 96.0, 95.0, 1.0)
    _add_game(session, 3, 94.0, 1.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    # Alice lacks everything but the rare one; Bob has all in game 1 and 3, lacks 2/a0 like Alice
    _own(session, alice, 1, "a3")
    _own(session, alice, 2, "a2")
    _own(session, alice, 3, "a1")
    _own(session, bob, 1, "a0", "a1", "a2", "a3")
    _own(session, bob, 2, "a1", "a2")

    # Game 1 keeps two rows; of what is left, Alice keeps three single rows; the row with Bob does not count
    assert _missed(session, per_game=2, per_player=3) == [(1, "a0"), (1, "a1"), (2, "a0"), (2, "a1")]
    assert _missed(session, per_game=2) == [(1, "a0"), (1, "a1"), (2, "a0"), (2, "a1"), (3, "a0")]
    assert _missed(session, per_player=1) == [(1, "a0"), (2, "a0")]


def test_missed_limits_do_not_apply_to_what_is_filtered(session: Session):
    _add_game(session, 1, 99.0, 98.0, 97.0, 1.0)
    _add_game(session, 2, 96.0, 1.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a3")
    _own(session, alice, 2, "a1")

    assert _missed(session, per_game=2, per_player=1) == [(1, "a0")]
    # The whole list of the game
    assert _missed(session, per_game=2, per_player=1, app_id=1) == [(1, "a0"), (1, "a1"), (1, "a2")]
    # The whole list of the account, but still at most two per game
    assert _missed(session, per_game=2, per_player=1, player=alice) == [(1, "a0"), (1, "a1"), (2, "a0")]
    assert _missed(session, per_game=2, per_player=1, player=alice, app_id=1) == [(1, "a0"), (1, "a1"), (1, "a2")]


def test_missed_filters(session: Session):
    _add_game(session, 1, 90.0, 80.0, 1.0)
    base = make_set(achievements=[make_achievement("a0", global_percent=85.0)])
    session.add(make_game(2, sets=[base, make_set(1, dlc_app_id=3, achievements=[make_achievement("d0", global_percent=95.0)])]))
    session.flush()
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    _own(session, alice, 1, "a2")
    _own(session, bob, 1, "a0", "a2")
    _own(session, alice, 2, "a0")

    assert _missed(session) == [(2, "d0"), (1, "a0"), (1, "a1")]
    assert _missed(session, player=bob) == [(1, "a1")]
    assert _missed(session, app_id=1) == [(1, "a0"), (1, "a1")]
    assert _missed(session, hide_dlc=True) == [(1, "a0"), (1, "a1")]
    assert _missed(session, limit=1) == [(2, "d0")]
    assert AchievementListRepository(session).missed_achievements(Language.ENGLISH, _missed_query(limit=1)).has_more is True


def test_missed_most_of_us(session: Session):
    _add_game(session, 1, 90.0, 80.0, 1.0)
    _add_game(session, 2, 90.0, 1.0)
    accounts = [_add_account(session, name) for name in ("a", "b", "c", "d")]
    # Game 1: four started; a0 is had by three (kept), a1 by two of four (not more than half)
    _own(session, accounts[0], 1, "a2")
    _own(session, accounts[1], 1, "a0", "a1")
    _own(session, accounts[2], 1, "a0", "a1")
    _own(session, accounts[3], 1, "a0")
    # Game 2: only two started, too few to say what most of us have
    _own(session, accounts[0], 2, "a1")
    _own(session, accounts[1], 2, "a0")

    assert _missed(session, most_of_us=True) == [(1, "a0")]
    assert _missed(session) == [(1, "a0"), (2, "a0"), (1, "a1"), (1, "a2"), (2, "a1")]


def test_missed_counts_games_never_fetched(session: Session):
    _add_game(session, 1, 50.0)
    _add_game(session, 2)
    alice = _add_account(session, "alice")
    private = _add_account(session, "private", is_public=False)
    _own(session, alice, 1, fetched=False)
    _own(session, alice, 2, fetched=False)
    _own(session, private, 1, fetched=False)

    result = AchievementListRepository(session).missed_achievements(Language.ENGLISH, _missed_query())

    # Game 2 has no achievements; the private account does not count
    assert (result.items, result.not_counted_games) == ([], 1)


def test_missed_achievements_of_a_group(session: Session):
    _add_game(session, 1, 90.0, 80.0, 70.0)
    _add_game(session, 2, 50.0)
    alice, bob, carol = (_add_account(session, name) for name in ("alice", "bob", "carol"))
    _own(session, alice, 1, "a0")
    _own(session, bob, 1, "a0", "a1")
    _own(session, carol, 1, "a2")
    _own(session, carol, 2, fetched=False)
    repository = AchievementListRepository(session)

    group = repository.missed_achievements(Language.ENGLISH, _missed_query(members=[alice, bob]))

    # Both have a0, and Carol, who lacks it, counts nowhere: neither as missing nor in "k of n" nor with her unknown game
    assert [(item.achievement.api_name, [account.account_id for account in item.missing], item.owners) for item in group.items] == [
        ("a1", [alice], 2),
        ("a2", [alice, bob], 2),
    ]
    assert group.not_counted_games == 0
    assert repository.missed_achievements(Language.ENGLISH, _missed_query(members=[alice, bob], player=carol)).items == []
    assert repository.missed_achievements(Language.ENGLISH, _missed_query(members=[])).items == []
    everyone = repository.missed_achievements(Language.ENGLISH, _missed_query())
    assert ([item.owners for item in everyone.items], everyone.not_counted_games) == ([3, 3, 3], 1)


def test_achievement_accounts_of_a_group(session: Session):
    _add_game(session, 1, 90.0, 80.0)
    alice, bob, carol = (_add_account(session, name) for name in ("alice", "bob", "carol"))
    private = _add_account(session, "private", is_public=False)
    for account_id in (alice, bob, carol, private):
        _own(session, account_id, 1, "a0")

    accounts = AchievementListRepository(session).achievement_accounts(1, "a1", [alice, carol, private])

    # A member that is private does not come back through the group
    assert accounts is not None
    assert [account.account_id for account in accounts] == [alice, carol]


def test_exists(session: Session):
    _add_game(session, 1)
    alice = _add_account(session, "alice")
    repository = AchievementListRepository(session)

    assert (repository.game_exists(1), repository.game_exists(2)) == (True, False)
    assert (repository.account_exists(alice), repository.account_exists(alice + 1)) == (True, False)
