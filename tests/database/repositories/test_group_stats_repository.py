"""GroupStatsRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, datetime
from typing import Final

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.group_dto import (
    AchievementsTogether,
    GamesTogether,
    GroupGameMember,
    GroupOverview,
    PerfectGames,
)
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.repositories.group_stats_repository import GroupStatsRepository
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)


@pytest.fixture
def accounts(session: Session) -> tuple[int, int, int]:
    added = [PlayerAccount(platform=Platform.STEAM, external_id=name, name=name, display_name=name, is_public=True, game_details_public=True) for name in "ABC"]
    session.add_all(added)
    session.flush()
    first, second, third = (account.id for account in added)
    return first, second, third


def _add_game(session: Session, app_id: int, achievements: str, archived: str = "") -> None:
    """One achievement per letter."""
    both = [make_achievement(name) for name in achievements] + [make_achievement(name, archived=True) for name in archived]
    session.add(make_game(app_id, sets=[make_set(achievements=both)]))
    session.flush()


def _own(session: Session, account_id: int, app_id: int, unlocked: str = "", *, fetched: bool = True) -> None:
    session.add(
        OwnedGame(account_id=account_id, app_id=app_id, playtime_minutes=1, achievements_fetched_at=FETCHED_AT if fetched else None)
    )
    session.flush()
    session.add_all(UnlockedAchievement(account_id=account_id, app_id=app_id, api_name=name) for name in unlocked)
    session.flush()


def test_fewer_than_two_accounts_have_nothing_together(session: Session, accounts: tuple[int, int, int]) -> None:
    repository = GroupStatsRepository(session)

    assert repository.overview([]) == GroupStatsRepository.NOT_TOGETHER
    assert repository.overview(accounts[:1]) == GroupStatsRepository.NOT_TOGETHER
    assert repository.overviews([]) == []
    assert repository.games(accounts[:1], Language.ENGLISH) == []


def test_without_a_shared_game_everything_is_zero(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, _ = accounts
    _add_game(session, 10, "ab")
    _add_game(session, 20, "", archived="x")  # counts as a game without achievements
    _own(session, first, 10, "a")
    _own(session, first, 20)
    _own(session, second, 20)

    assert GroupStatsRepository(session).overview([first, second]) == GroupStatsRepository.NO_GAMES
    assert GroupStatsRepository(session).games([first, second], Language.ENGLISH) == []


def test_achievements_reached_together(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, third = accounts
    _add_game(session, 10, "abcd", archived="x")
    _own(session, first, 10, "abx")  # the archived one counts nowhere
    _own(session, second, 10, "bc")
    _own(session, third, 10, "d", fetched=False)  # left over from an older state: not counted

    [game] = GroupStatsRepository(session).games(accounts, Language.ENGLISH)

    assert (game.app_id, game.achievements, game.unlocked) == (10, 4, 3)
    assert game.members == [GroupGameMember(first, 2), GroupGameMember(second, 2), GroupGameMember(third, None)]
    assert GroupStatsRepository(session).overview(accounts) == GroupOverview(
        games=GamesTogether(total=1, owned_by_all=1, complemented=1),
        achievements=AchievementsTogether(unlocked=3, total=4),
        perfect_games=PerfectGames(total=0, only_together=0),
        not_counted_games=0,
    )


def test_overview_over_all_group_games(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, third = accounts
    for app_id in (10, 20, 30, 40, 50):
        _add_game(session, app_id, "ab")
    _own(session, first, 10, "a")  # complete only together
    _own(session, second, 10, "b")
    _own(session, first, 20, "ab")  # the first completed it alone
    _own(session, second, 20, "a")
    _own(session, third, 20)
    _own(session, second, 30, fetched=False)  # nobody's unlocks are known
    _own(session, third, 30, fetched=False)
    _own(session, first, 40)  # known, but nobody has anything
    _own(session, third, 40, fetched=False)
    _own(session, first, 50, "ab")  # only one owns it

    repository = GroupStatsRepository(session)

    assert repository.overview(accounts) == GroupOverview(
        games=GamesTogether(total=4, owned_by_all=1, complemented=1),
        achievements=AchievementsTogether(unlocked=4, total=6),
        perfect_games=PerfectGames(total=2, only_together=1),
        not_counted_games=1,
    )
    games = repository.games(accounts, Language.ENGLISH)
    assert [(game.app_id, game.unlocked) for game in games] == [(10, 2), (20, 2), (30, None), (40, 0)]
    assert [member.account_id for member in games[0].members] == [first, second]


def test_several_groups_at_once(session: Session, accounts: tuple[int, int, int]) -> None:
    """An account may be in several groups, and each of them is counted on its own."""
    first, second, third = accounts
    _add_game(session, 10, "abc")
    _own(session, first, 10, "a")
    _own(session, second, 10, "b")
    _own(session, third, 10, "abc")

    repository = GroupStatsRepository(session)
    groups = [[first, second], [first], [first, second, third], [second, third]]

    overviews = repository.overviews(groups)

    assert overviews == [repository.overview(group) for group in groups]
    assert [(overview.achievements, overview.perfect_games) for overview in overviews] == [
        (AchievementsTogether(unlocked=2, total=3), PerfectGames(total=0, only_together=0)),
        (None, None),
        (AchievementsTogether(unlocked=3, total=3), PerfectGames(total=1, only_together=0)),
        (AchievementsTogether(unlocked=3, total=3), PerfectGames(total=1, only_together=0)),
    ]
