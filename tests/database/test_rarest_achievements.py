"""The rarest unlocks in AchievementListRepository (T9) against a real PostgreSQL test container. Needs Docker."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.database.achievement_list_repository import AchievementListRepository
from achievements_analyser.database.models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.dto.achievement_list import (
    AccountRarestQuery,
    AccountRareUnlocks,
    AchievementsBelow,
    RarestAchievementQuery,
    RareUnlocks,
    UnlockingAccount,
)
from achievements_analyser.game_enums import Language, Platform
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)
EARLY: Final = datetime(2020, 1, 1, tzinfo=UTC)
LATE: Final = datetime(2025, 1, 1, tzinfo=UTC)


def _add_game(session: Session, app_id: int, *percentages: float, archived: tuple[float, ...] = (), dlc: tuple[float, ...] = ()) -> None:
    """Achievements a0, a1, ... with the given global percentages; archived ones are x0, ..., those of a DLC d0, ..."""
    achievements = [make_achievement(f"a{index}", global_percent=percent) for index, percent in enumerate(percentages)]
    achievements += [make_achievement(f"x{index}", global_percent=percent, archived=True) for index, percent in enumerate(archived)]
    sets = [make_set(achievements=achievements)]
    if dlc:
        dlc_achievements = [make_achievement(f"d{index}", global_percent=percent) for index, percent in enumerate(dlc)]
        sets.append(make_set(1, dlc_app_id=app_id + 1000, achievements=dlc_achievements))
    session.add(make_game(app_id, sets=sets))
    session.flush()


def _add_account(session: Session, name: str, *, is_public: bool = True) -> int:
    account = PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=is_public)
    session.add(account)
    session.flush()
    return account.id


def _own(session: Session, account_id: int, app_id: int, *unlocked: str, fetched: bool = True, at: Optional[datetime] = None) -> None:
    session.add(
        OwnedGame(
            account_id=account_id,
            app_id=app_id,
            playtime_minutes=1,
            achievements_playtime=1 if fetched else None,
            achievements_fetched_at=FETCHED_AT if fetched else None,
        )
    )
    session.flush()
    session.add_all(UnlockedAchievement(account_id=account_id, app_id=app_id, api_name=name, unlocked_at=at) for name in unlocked)
    session.flush()


def _account_query(
    *, per_game: Optional[int] = None, app_id: Optional[int] = None, hide_dlc: bool = False, page: int = 1, page_size: int = 50
) -> AccountRarestQuery:
    return AccountRarestQuery(
        per_game=per_game, app_id=app_id, hide_dlc=hide_dlc, rare_only=False, undated_only=False, page=page, page_size=page_size
    )


def _of_account(
    session: Session, account_id: int, *, per_game: Optional[int] = None, app_id: Optional[int] = None, hide_dlc: bool = False
) -> list[tuple[int, str]]:
    query = _account_query(per_game=per_game, app_id=app_id, hide_dlc=hide_dlc)
    page = AchievementListRepository(session).account_rarest_achievements(account_id, Language.ENGLISH, query)
    return [(item.achievement.app_id, item.achievement.api_name) for item in page.items]


def _query(
    *,
    members: Optional[Collection[int]] = None,
    per_game: Optional[int] = None,
    per_player: Optional[int] = None,
    player: Optional[int] = None,
    app_id: Optional[int] = None,
    hide_dlc: bool = False,
    limit: int = 200,
) -> RarestAchievementQuery:
    return RarestAchievementQuery(
        members=members, per_game=per_game, per_player=per_player, player=player, app_id=app_id, hide_dlc=hide_dlc, limit=limit
    )


def _of_all(session: Session, query: RarestAchievementQuery) -> list[tuple[int, str]]:
    result = AchievementListRepository(session).rarest_achievements(Language.ENGLISH, query)
    return [(item.achievement.app_id, item.achievement.api_name) for item in result.items]


# --- The rarest unlocks of one account ---


def test_account_rarest_first_with_date_and_who_of_us_has_it(session: Session):
    _add_game(session, 1, 10.0, 0.3, 50.0)
    _add_game(session, 2, 5.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    carol = _add_account(session, "carol", is_public=False)
    _own(session, alice, 1, "a0", "a1", at=EARLY)
    _own(session, alice, 2, "a0")
    _own(session, bob, 1, "a2", "a0")
    # Private: counts nowhere
    _own(session, carol, 1, "a1")

    page = AchievementListRepository(session).account_rarest_achievements(alice, Language.ENGLISH, _account_query())

    assert [(item.achievement.app_id, item.achievement.api_name, item.unlocked_at, item.owners, item.have) for item in page.items] == [
        (1, "a1", EARLY, 2, 1),
        (2, "a0", None, 1, 1),
        (1, "a0", EARLY, 2, 2),
    ]
    assert (page.total, page.page, page.page_size, page.not_counted_games) == (3, 1, 50, 0)


def test_account_rarest_only_counted_unlocks(session: Session):
    _add_game(session, 1, 10.0, archived=(0.1,))
    _add_game(session, 2, 0.2)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a0", "x0")
    # Never fetched: unknown, even if an unlock is stored
    _own(session, alice, 2, "a0", fetched=False)

    page = AchievementListRepository(session).account_rarest_achievements(alice, Language.ENGLISH, _account_query())

    assert [(item.achievement.app_id, item.achievement.api_name) for item in page.items] == [(1, "a0")]
    assert page.not_counted_games == 1


def test_ties_are_in_the_order_of_steams_showcase(session: Session):
    # Same percentage: by app id, then the developer's order, achievements without one last, those by api name
    unsorted = [
        make_achievement("no_order_b", global_percent=0.3),
        make_achievement("no_order_a", global_percent=0.3),
        make_achievement("second", global_percent=0.3, display_order=7),
        make_achievement("z_first", global_percent=0.3, display_order=2),
        make_achievement("rarer", global_percent=0.2, display_order=9),
    ]
    session.add(make_game(2, sets=[make_set(achievements=unsorted)]))
    session.add(make_game(1, sets=[make_set(achievements=[make_achievement("other_game", global_percent=0.3, display_order=50)])]))
    session.flush()
    alice = _add_account(session, "alice")
    _own(session, alice, 2, *(achievement.api_name for achievement in unsorted))
    _own(session, alice, 1, "other_game")

    expected = [(2, "rarer"), (1, "other_game"), (2, "z_first"), (2, "second"), (2, "no_order_a"), (2, "no_order_b")]
    assert _of_account(session, alice) == expected
    assert _of_all(session, _query()) == expected
    # The limits keep the first ones in the same order
    assert _of_account(session, alice, per_game=2) == [(2, "rarer"), (1, "other_game"), (2, "z_first")]
    assert _of_all(session, _query(per_game=2)) == [(2, "rarer"), (1, "other_game"), (2, "z_first")]
    # Pages continue where the one before ended, also within a tie
    repository = AchievementListRepository(session)
    pages = [repository.account_rarest_achievements(alice, Language.ENGLISH, _account_query(page=page, page_size=2)) for page in (1, 2, 3, 4)]
    assert [(item.achievement.app_id, item.achievement.api_name) for page in pages for item in page.items] == expected
    assert [page.total for page in pages] == [6, 6, 6, 6]


def test_account_rarest_filters(session: Session):
    _add_game(session, 1, 10.0, dlc=(1.0,))
    _add_game(session, 2, 5.0, 6.0)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a0", "d0")
    _own(session, alice, 2, "a0", "a1")

    assert _of_account(session, alice) == [(1, "d0"), (2, "a0"), (2, "a1"), (1, "a0")]
    assert _of_account(session, alice, hide_dlc=True) == [(2, "a0"), (2, "a1"), (1, "a0")]
    assert _of_account(session, alice, app_id=2) == [(2, "a0"), (2, "a1")]
    assert _of_account(session, alice, per_game=1) == [(1, "d0"), (2, "a0")]
    # The DLC achievement is gone before the limit counts
    assert _of_account(session, alice, per_game=1, hide_dlc=True) == [(2, "a0"), (1, "a0")]


# --- The rarest unlocks over all accounts ---


def test_rarest_one_row_per_achievement_with_everyone_who_has_it(session: Session):
    _add_game(session, 1, 0.5, 2.0, 0.1, archived=(0.1,))
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    carol = _add_account(session, "carol")
    private = _add_account(session, "private", is_public=False)
    _own(session, alice, 1, "a0", "a1", "x0")
    _own(session, bob, 1, "a1", at=LATE)
    _own(session, carol, 1, "a1", at=EARLY)
    _own(session, private, 1, "a0", "a1", "a2")

    result = AchievementListRepository(session).rarest_achievements(Language.ENGLISH, _query())

    assert [(item.achievement.api_name, item.unlocked_by, item.owners) for item in result.items] == [
        ("a0", [UnlockingAccount(alice, "alice", None, None)], 3),
        # Earliest first, an unknown time last
        (
            "a1",
            [UnlockingAccount(carol, "carol", None, EARLY), UnlockingAccount(bob, "bob", None, LATE), UnlockingAccount(alice, "alice", None, None)],
            3,
        ),
    ]
    assert (result.has_more, result.not_counted_games) == (False, 0)


def test_rarest_per_game_then_per_player(session: Session):
    _add_game(session, 1, 0.1, 0.2, 0.3)
    _add_game(session, 2, 0.4, 0.5)
    _add_game(session, 3, 0.6)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    _own(session, alice, 1, "a0", "a1", "a2")
    _own(session, alice, 2, "a0", "a1")
    _own(session, alice, 3, "a0")
    _own(session, bob, 2, "a0")

    # Game 1 keeps two rows; of what is left, Alice keeps three she has alone; the row with Bob does not count
    assert _of_all(session, _query(per_game=2, per_player=3)) == [(1, "a0"), (1, "a1"), (2, "a0"), (2, "a1")]
    assert _of_all(session, _query(per_game=2)) == [(1, "a0"), (1, "a1"), (2, "a0"), (2, "a1"), (3, "a0")]
    assert _of_all(session, _query(per_player=1)) == [(1, "a0"), (2, "a0")]


def test_rarest_limits_do_not_apply_to_what_is_filtered(session: Session):
    _add_game(session, 1, 0.1, 0.2, 0.3)
    _add_game(session, 2, 0.4)
    alice = _add_account(session, "alice")
    _own(session, alice, 1, "a0", "a1", "a2")
    _own(session, alice, 2, "a0")

    assert _of_all(session, _query(per_game=2, per_player=1)) == [(1, "a0")]
    # The whole list of the game
    assert _of_all(session, _query(per_game=2, per_player=1, app_id=1)) == [(1, "a0"), (1, "a1"), (1, "a2")]
    assert _of_account(session, alice, per_game=2, app_id=1) == [(1, "a0"), (1, "a1"), (1, "a2")]
    # The whole list of the account, but still at most two per game
    assert _of_all(session, _query(per_game=2, per_player=1, player=alice)) == [(1, "a0"), (1, "a1"), (2, "a0")]


def test_rarest_filters(session: Session):
    _add_game(session, 1, 10.0, 20.0, dlc=(1.0,))
    _add_game(session, 2, 5.0)
    alice = _add_account(session, "alice")
    bob = _add_account(session, "bob")
    _own(session, alice, 1, "a0", "d0")
    _own(session, alice, 2, "a0")
    _own(session, bob, 1, "a0", "a1")

    assert _of_all(session, _query()) == [(1, "d0"), (2, "a0"), (1, "a0"), (1, "a1")]
    assert _of_all(session, _query(player=bob)) == [(1, "a0"), (1, "a1")]
    assert _of_all(session, _query(app_id=2)) == [(2, "a0")]
    assert _of_all(session, _query(hide_dlc=True)) == [(2, "a0"), (1, "a0"), (1, "a1")]
    assert _of_all(session, _query(limit=1)) == [(1, "d0")]
    repository = AchievementListRepository(session)
    assert repository.rarest_achievements(Language.ENGLISH, _query(limit=1)).has_more is True
    # The row of a filtered player still lists the others who have it
    [shared, _] = repository.rarest_achievements(Language.ENGLISH, _query(player=bob)).items
    assert [account.name for account in shared.unlocked_by] == ["alice", "bob"]


def test_rarest_counts_games_never_fetched(session: Session):
    _add_game(session, 1, 0.1)
    alice = _add_account(session, "alice")
    private = _add_account(session, "private", is_public=False)
    _own(session, alice, 1, "a0", fetched=False)
    _own(session, private, 1, fetched=False)

    result = AchievementListRepository(session).rarest_achievements(Language.ENGLISH, _query())

    assert (result.items, result.has_more, result.not_counted_games) == ([], False, 1)


# --- Rare unlocks per account ---


def test_rare_unlocks(session: Session):
    # Below the limit means below: 1.0 is not below 1
    _add_game(session, 1, 0.3, 0.9, 1.0, 4.9, 5.0, 9.9, 10.0, archived=(0.1,))
    _add_game(session, 2, 0.2)
    bob = _add_account(session, "bob")
    alice = _add_account(session, "alice")
    beginner = _add_account(session, "beginner")
    unknown = _add_account(session, "unknown")
    private = _add_account(session, "private", is_public=False)
    _own(session, alice, 1, "a0", "a1", "a2", "a3", "a4", "a5", "a6", "x0")
    _own(session, bob, 1, "a0", "a6")
    # Known, but nothing unlocked yet: there with zeros
    _own(session, beginner, 1)
    # Nothing known, so nothing to say; private accounts are left out
    _own(session, unknown, 2, "a0", fetched=False)
    _own(session, private, 2, "a0")

    result = AchievementListRepository(session).rare_unlocks()

    assert result == RareUnlocks(
        accounts=[
            AccountRareUnlocks(alice, "alice", None, 0.3, {1: 2, 5: 4, 10: 6}),
            AccountRareUnlocks(beginner, "beginner", None, None, {1: 0, 5: 0, 10: 0}),
            AccountRareUnlocks(bob, "bob", None, 0.3, {1: 1, 5: 1, 10: 1}),
        ],
        # Alice and Bob share a0: it counts once
        achievements=AchievementsBelow({1: 2, 5: 4, 10: 6}),
        not_counted_games=1,
    )


def test_rarest_achievements_of_a_group(session: Session):
    _add_game(session, 1, 0.1, 5.0, 20.0, 30.0)
    alice, bob, carol = (_add_account(session, name) for name in ("alice", "bob", "carol"))
    _own(session, alice, 1, "a1", "a2", "a3")
    _own(session, bob, 1, "a2")
    _own(session, carol, 1, "a0", "a1", "a3")
    _add_game(session, 2, 1.0)
    _own(session, carol, 2, fetched=False)
    repository = AchievementListRepository(session)

    result = repository.rarest_achievements(Language.ENGLISH, _query(members=[alice, bob]))

    # Only Carol has the rarest one, and she is not in the group; nor does she count in "k of n"
    assert [(item.achievement.api_name, [account.account_id for account in item.unlocked_by], item.owners) for item in result.items] == [
        ("a1", [alice], 2),
        ("a2", [alice, bob], 2),
        ("a3", [alice], 2),
    ]
    assert result.not_counted_games == 0
    # a1 and a3 are about Alice alone, so only one of them is left; over all players each has two accounts
    assert _of_all(session, _query(members=[alice, bob], per_player=1)) == [(1, "a1"), (1, "a2")]
    assert _of_all(session, _query(per_player=1)) == [(1, "a0"), (1, "a1"), (1, "a2"), (1, "a3")]


def test_rare_unlocks_of_a_group(session: Session):
    _add_game(session, 1, 0.1, 5.0, 20.0)
    alice, bob, carol = (_add_account(session, name) for name in ("alice", "bob", "carol"))
    _own(session, alice, 1, "a1", "a2")
    _own(session, bob, 1, "a1")
    _own(session, carol, 1, "a0")

    assert AchievementListRepository(session).rare_unlocks([alice, bob]) == RareUnlocks(
        accounts=[
            AccountRareUnlocks(alice, "alice", None, 5.0, {1: 0, 5: 0, 10: 1}),
            AccountRareUnlocks(bob, "bob", None, 5.0, {1: 0, 5: 0, 10: 1}),
        ],
        achievements=AchievementsBelow({1: 0, 5: 0, 10: 1}),
        not_counted_games=0,
    )


def test_rare_unlocks_without_accounts(session: Session):
    assert AchievementListRepository(session).rare_unlocks() == RareUnlocks([], AchievementsBelow({1: 0, 5: 0, 10: 0}), 0)
