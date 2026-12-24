"""GroupStatsRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, datetime
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.account_stats_dto import AccountCompletion, UnlockedAchievementName
from achievements_analyser.api_dto.group_dto import (
    AchievementsTogether,
    GamesTogether,
    GroupFigures,
    GroupGameMember,
    GroupLastUnlock,
    GroupOverview,
    GroupRarestUnlock,
    PerfectGames,
)
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_dto import AchievementText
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


def _unlock(session: Session, account_id: int, app_id: int, api_name: str, unlocked_at: Optional[datetime]) -> None:
    session.add(UnlockedAchievement(account_id=account_id, app_id=app_id, api_name=api_name, unlocked_at=unlocked_at))
    session.flush()


def test_fewer_than_two_accounts_have_nothing_together(session: Session, accounts: tuple[int, int, int]) -> None:
    repository = GroupStatsRepository(session)

    assert repository.figures([]) == []
    assert repository.figures([[], accounts[:1]]) == [GroupStatsRepository.NOT_TOGETHER] * 2
    assert repository.overview(accounts[:1], Language.ENGLISH) == GroupOverview.of(GroupStatsRepository.NOT_TOGETHER, None, None)
    assert repository.games(accounts[:1], Language.ENGLISH) == []


def test_without_a_shared_game_everything_is_zero(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, _ = accounts
    _add_game(session, 10, "ab")
    _add_game(session, 20, "", archived="x")  # counts as a game without achievements
    _own(session, first, 10, "a")
    _own(session, first, 20)
    _own(session, second, 20)

    # The unlock is in a game only one of them owns
    assert GroupStatsRepository(session).overview([first, second], Language.ENGLISH) == GroupOverview.of(GroupStatsRepository.NO_GAMES, None, None)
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
    [figures] = GroupStatsRepository(session).figures([accounts])
    assert figures == GroupFigures(
        games=GamesTogether(total=1, owned_by_all=1, complemented=1),
        completion=AccountCompletion(average=75.0, started_games=1, average_all=75.0),
        achievements=AchievementsTogether(unlocked=3, total=4),
        perfect_games=PerfectGames(total=0, only_together=0),
        not_counted_games=0,
    )


def test_figures_over_all_group_games(session: Session, accounts: tuple[int, int, int]) -> None:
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

    [figures] = repository.figures([accounts])
    assert figures == GroupFigures(
        games=GamesTogether(total=4, owned_by_all=1, complemented=1),
        # 100 % in two games; 0 % in the one nobody started, which only counts for average_all
        completion=AccountCompletion(average=100.0, started_games=2, average_all=200 / 3),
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

    figures = repository.figures(groups)

    assert figures == [repository.figures([group])[0] for group in groups]
    assert [(of_group.achievements, of_group.perfect_games) for of_group in figures] == [
        (AchievementsTogether(unlocked=2, total=3), PerfectGames(total=0, only_together=0)),
        (None, None),
        (AchievementsTogether(unlocked=3, total=3), PerfectGames(total=1, only_together=0)),
        (AchievementsTogether(unlocked=3, total=3), PerfectGames(total=1, only_together=0)),
    ]


def test_each_game_counts_the_same_for_the_completion(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, _ = accounts
    _add_game(session, 10, "abcdefgh")
    _add_game(session, 20, "ab")
    _own(session, first, 10, "a")
    _own(session, second, 10, "ab")
    _own(session, first, 20, "a")
    _own(session, second, 20, "b")

    [figures] = GroupStatsRepository(session).figures([[first, second]])

    assert figures.achievements == AchievementsTogether(unlocked=4, total=10)
    assert figures.completion == AccountCompletion(average=(25 + 100) / 2, started_games=2, average_all=(25 + 100) / 2)


def test_rarest_and_last_unlock_in_the_group_games(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, third = accounts
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "…")}
    session.add_all([
        make_game(
            620,
            names={Language.ENGLISH: "Portal 2"},
            sets=[make_set(achievements=[
                make_achievement("rare", global_percent=2.5, texts=texts),
                make_achievement("common", global_percent=80.0),
                make_achievement("x", global_percent=0.1, archived=True),
            ])],
        ),
        make_game(10, sets=[make_set(achievements=[make_achievement("alone", global_percent=0.2)])]),
    ])
    session.flush()
    early, late, latest = (datetime(2026, 10, day, tzinfo=UTC) for day in (1, 2, 3))
    for account_id in (first, second):
        _own(session, account_id, 620)
    _own(session, third, 620, fetched=False)
    _own(session, first, 10)
    _unlock(session, first, 620, "rare", early)
    _unlock(session, second, 620, "rare", late)  # the latest, although the first already had it
    _unlock(session, second, 620, "common", early)
    # None of these counts: archived, unknown and in a game only one of them owns
    _unlock(session, first, 620, "x", latest)
    _unlock(session, third, 620, "rare", latest)
    _unlock(session, first, 10, "alone", latest)

    overview = GroupStatsRepository(session).overview(accounts, Language.GERMAN)

    # The game has no German name: English instead
    rare = UnlockedAchievementName(620, "rare", "Weckruf", "Portal 2", "rare.jpg")
    assert overview.rarest == GroupRarestUnlock(2.5, 1, rare, [first, second])
    assert overview.last_unlock == GroupLastUnlock(late, 1, rare, second)


def test_ties_of_the_rarest_and_the_last_unlock(session: Session, accounts: tuple[int, int, int]) -> None:
    first, second, _ = accounts
    session.add(
        make_game(10, sets=[make_set(achievements=[
            make_achievement("a", global_percent=1.5),
            make_achievement("b", global_percent=1.5),
            make_achievement("c", global_percent=30.0),
            make_achievement("d", global_percent=20.0),
        ])])
    )
    session.flush()
    latest = datetime(2026, 10, 3, tzinfo=UTC)
    for account_id in (first, second):
        _own(session, account_id, 10)
        _unlock(session, account_id, 10, "a", None)  # one achievement, although both have it
    _unlock(session, second, 10, "b", None)

    repository = GroupStatsRepository(session)
    without_times = repository.overview([first, second], Language.ENGLISH)
    _unlock(session, first, 10, "c", latest)
    _unlock(session, second, 10, "d", latest)
    with_times = repository.overview([first, second], Language.ENGLISH)

    rarest = GroupRarestUnlock(1.5, 2, None, [first, second])
    assert (without_times.rarest, without_times.last_unlock) == (rarest, None)
    # Of the unlocks at the same time the rarest is named
    assert with_times.rarest == rarest
    assert with_times.last_unlock == GroupLastUnlock(latest, 2, UnlockedAchievementName(10, "d", None, None, "d.jpg"), second)
