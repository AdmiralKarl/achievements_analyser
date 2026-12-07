"""AccountStatsRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, datetime
from typing import Final, Optional

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.database.account_stats_repository import AccountStatsRepository
from achievements_analyser.database.models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.dto.account_stats import LastUnlock, UnlockedAchievementName
from achievements_analyser.game_dto import AchievementText
from achievements_analyser.game_enums import AchievementsStatus, Language, Platform
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db

FETCHED_AT: Final = datetime(2026, 11, 1, tzinfo=UTC)


def _add_game(session: Session, app_id: int, *percentages: float, archived: tuple[float, ...] = ()) -> None:
    """Achievements a0, a1, ... with the given global percentages; the archived ones are called x0, x1, ..."""
    achievements = [make_achievement(f"a{index}", global_percent=percent) for index, percent in enumerate(percentages)]
    achievements += [make_achievement(f"x{index}", global_percent=percent, archived=True) for index, percent in enumerate(archived)]
    session.add(make_game(app_id, sets=[make_set(achievements=achievements)]))
    session.flush()


def _add_account(session: Session, external_id: str = "1", *, is_public: bool = True, avatar_url: Optional[str] = None) -> int:
    account = PlayerAccount(
        platform=Platform.STEAM,
        external_id=external_id,
        name=f"name {external_id}",
        display_name=f"steam {external_id}",
        is_public=is_public,
        avatar_url=avatar_url,
    )
    session.add(account)
    session.flush()
    return account.id


def _filled(counts: tuple[int, ...]) -> dict[int, int]:
    """The bins that are not empty."""
    return {index: count for index, count in enumerate(counts) if count}


def _own(
    session: Session,
    account_id: int,
    app_id: int,
    *unlocked: str,
    status: AchievementsStatus = AchievementsStatus.FETCHED,
    fetched: bool = True,
    unlocked_at: Optional[datetime] = None,
) -> None:
    session.add(
        OwnedGame(
            account_id=account_id,
            app_id=app_id,
            playtime_minutes=1,
            achievements_playtime=1 if fetched else None,
            achievements_fetched_at=FETCHED_AT if fetched else None,
            achievements_status=status,
        )
    )
    session.flush()
    session.add_all(UnlockedAchievement(account_id=account_id, app_id=app_id, api_name=name, unlocked_at=unlocked_at) for name in unlocked)
    session.flush()


def test_empty_database(session: Session):
    assert AccountStatsRepository(session).accounts() == []
    assert AccountStatsRepository(session).summaries() == []
    assert AccountStatsRepository(session).summary(1) is None
    assert AccountStatsRepository(session).account(1) is None


def test_account_is_the_one_of_its_summary(session: Session):
    _add_account(session, "1")
    private = _add_account(session, "2", is_public=False)
    repository = AccountStatsRepository(session)

    account = repository.account(private)
    summary = repository.summary(private)

    assert account is not None
    assert summary is not None
    assert (account.account_id, account.external_id, account.is_public) == (private, "2", False)
    assert account == summary.account


def test_hides_achievements_if_steam_shows_those_of_no_game(session: Session):
    _add_game(session, 10, 50.0)
    _add_game(session, 20, 50.0)
    _add_game(session, 30)  # no achievements: says nothing
    _add_game(session, 40, archived=(20.0,))  # likewise
    hides_all = _add_account(session, "1")
    hides_one = _add_account(session, "2")
    no_achievements = _add_account(session, "3")
    private = _add_account(session, "4", is_public=False)
    _add_account(session, "5")  # no games at all
    for account_id in (hides_all, private):
        _own(session, account_id, 10, status=AchievementsStatus.HIDDEN, fetched=False)
        _own(session, account_id, 20, status=AchievementsStatus.HIDDEN)  # also with an older state still stored
        _own(session, account_id, 30)
        _own(session, account_id, 40)
    _own(session, hides_one, 10, status=AchievementsStatus.HIDDEN, fetched=False)
    _own(session, hides_one, 20, status=AchievementsStatus.PENDING, fetched=False)
    _own(session, no_achievements, 30, status=AchievementsStatus.HIDDEN, fetched=False)

    accounts = AccountStatsRepository(session).accounts()

    assert [account.hides_achievements for account in accounts] == [True, False, False, False, False]


def test_account_without_games(session: Session):
    account_id = _add_account(session, avatar_url="https://avatars.example/a.jpg")

    [summary] = AccountStatsRepository(session).summaries()

    assert summary.account.account_id == account_id
    assert (summary.account.name, summary.account.display_name, summary.account.external_id) == ("name 1", "steam 1", "1")
    assert summary.account.avatar_url == "https://avatars.example/a.jpg"
    assert summary.games == AccountStatsRepository.NO_GAMES
    assert summary.progress == AccountStatsRepository.NO_PROGRESS


def test_games_by_status_count_only_games_with_achievements(session: Session):
    for app_id in (10, 20, 30, 40, 50):
        _add_game(session, app_id, 50.0)
    _add_game(session, 60)  # no achievements
    _add_game(session, 70, archived=(20.0,))  # only archived ones: counts as without
    account_id = _add_account(session)
    _own(session, account_id, 10)
    _own(session, account_id, 20, status=AchievementsStatus.PENDING, fetched=False)
    _own(session, account_id, 30, status=AchievementsStatus.HIDDEN)  # fetched before: still counted
    _own(session, account_id, 40, status=AchievementsStatus.HIDDEN, fetched=False)
    _own(session, account_id, 50, status=AchievementsStatus.SCHEMA_OUTDATED, fetched=False)
    _own(session, account_id, 60)
    _own(session, account_id, 70)

    games = AccountStatsRepository(session).summary(account_id)
    assert games is not None
    assert games.games is not None

    assert (games.games.total, games.games.with_achievements, games.games.without_achievements) == (7, 5, 2)
    assert games.games.by_status == {
        AchievementsStatus.FETCHED: 1,
        AchievementsStatus.PENDING: 1,
        AchievementsStatus.HIDDEN: 2,
        AchievementsStatus.SCHEMA_OUTDATED: 1,
    }
    assert (games.games.counted, games.games.not_counted) == (2, 3)


def test_progress_counts_only_fetched_games_and_not_archived_achievements(session: Session):
    _add_game(session, 10, 10.0, 50.0, archived=(1.0,))
    _add_game(session, 20, 5.0, 20.0, 30.0, 40.0)
    _add_game(session, 30, 60.0, 70.0, 80.0)
    _add_game(session, 40, 0.5)
    account_id = _add_account(session)
    _own(session, account_id, 10, "a0", "a1", "x0")  # all not archived ones: 100 %, the archived unlock does not count
    _own(session, account_id, 20, "a0")  # 25 %
    _own(session, account_id, 30)  # not started: left out of Steam's mean, 0 % in the mean over all games
    _own(session, account_id, 40, "a0", status=AchievementsStatus.PENDING, fetched=False)  # unknown: left out of everything

    summary = AccountStatsRepository(session).summary(account_id)
    assert summary is not None
    assert summary.progress is not None
    progress = summary.progress

    assert progress.average_completion == pytest.approx(62.5)
    assert progress.average_completion_all == pytest.approx(125 / 3)
    assert (progress.started_games, progress.unlocked, progress.achievements, progress.perfect_games) == (2, 3, 9, 1)


def test_progress_without_any_unlock_has_no_average(session: Session):
    _add_game(session, 10, 10.0)
    account_id = _add_account(session)
    _own(session, account_id, 10)

    summary = AccountStatsRepository(session).summary(account_id)
    assert summary is not None
    assert summary.progress is not None

    assert summary.progress.average_completion is None
    assert summary.progress.average_completion_all == 0.0
    assert (summary.progress.started_games, summary.progress.achievements, summary.progress.perfect_games) == (0, 1, 0)


def test_private_account_has_no_figures(session: Session):
    _add_game(session, 10, 10.0)
    private = _add_account(session, "1", is_public=False)
    public = _add_account(session, "2")
    _own(session, private, 10, "a0")
    _own(session, public, 10, "a0")

    first, second = AccountStatsRepository(session).summaries()

    assert (first.account.account_id, first.account.is_public, first.games, first.progress) == (private, False, None, None)
    assert second.account.account_id == public
    assert second.progress is not None
    assert second.progress.unlocked == 1


def test_summaries_keep_accounts_apart(session: Session):
    _add_game(session, 10, 10.0, 20.0)
    first = _add_account(session, "1")
    second = _add_account(session, "2")
    _own(session, first, 10, "a0", "a1")
    _own(session, second, 10, "a1")

    summaries = AccountStatsRepository(session).summaries()

    assert [summary.account.account_id for summary in summaries] == [first, second]
    assert [summary.progress.unlocked if summary.progress else None for summary in summaries] == [2, 1]
    assert AccountStatsRepository(session).summaries([second]) == summaries[1:]
    assert AccountStatsRepository(session).summaries([]) == []


def test_rarity_names_a_single_rarest_unlock(session: Session):
    texts = {Language.ENGLISH: AchievementText("Wake Up Call", "…"), Language.GERMAN: AchievementText("Weckruf", "…")}
    session.add(
        make_game(
            620,
            names={Language.ENGLISH: "Portal 2"},
            sets=[make_set(achievements=[make_achievement("rare", global_percent=2.5, texts=texts), make_achievement("common", global_percent=80.0)])],
        )
    )
    _add_game(session, 10, 0.1, archived=(0.01,))
    session.flush()
    account_id = _add_account(session)
    _own(session, account_id, 620, "rare", "common", unlocked_at=datetime(2026, 10, 3, tzinfo=UTC))
    _own(session, account_id, 10, "a0", "x0", status=AchievementsStatus.PENDING, fetched=False)  # unknown and archived: ignored

    rarity = AccountStatsRepository(session).rarity(account_id, Language.GERMAN)

    assert rarity is not None
    assert rarity.average_percent == pytest.approx(41.25)
    assert (rarity.rarest.global_percent, rarity.rarest.count) == (2.5, 1)
    # The game has no German name: English instead
    rare = UnlockedAchievementName(620, "rare", "Weckruf", "Portal 2", "rare.jpg")
    assert rarity.rarest.achievement == rare
    # Both unlocks share the latest time: the rarer one is named
    assert rarity.last_unlock == LastUnlock(datetime(2026, 10, 3, tzinfo=UTC), 2, rare)


def test_rarity_counts_ties_and_names_none(session: Session):
    _add_game(session, 10, 1.5, 1.5, 9.0)
    _add_game(session, 20, 1.5)
    account_id = _add_account(session)
    _own(session, account_id, 10, "a0", "a1", "a2")
    _own(session, account_id, 20, "a0")

    rarity = AccountStatsRepository(session).rarity(account_id, Language.ENGLISH)

    assert rarity is not None
    assert (rarity.rarest.global_percent, rarity.rarest.count, rarity.rarest.achievement) == (1.5, 3, None)
    assert rarity.last_unlock is None


def test_last_unlock_names_the_rarest_of_the_latest(session: Session):
    _add_game(session, 10, 50.0, 30.0, 40.0, 1.0)
    _add_game(session, 20, 0.5)
    account_id = _add_account(session)
    earlier, latest = datetime(2026, 9, 1, tzinfo=UTC), datetime(2026, 10, 3, tzinfo=UTC)
    _own(session, account_id, 10)
    _own(session, account_id, 20)
    session.add_all([
        UnlockedAchievement(account_id=account_id, app_id=10, api_name="a0", unlocked_at=latest),
        UnlockedAchievement(account_id=account_id, app_id=10, api_name="a1", unlocked_at=latest),
        UnlockedAchievement(account_id=account_id, app_id=10, api_name="a2", unlocked_at=earlier),
        # Without a time it is never the latest, however rare
        UnlockedAchievement(account_id=account_id, app_id=10, api_name="a3", unlocked_at=None),
        UnlockedAchievement(account_id=account_id, app_id=20, api_name="a0", unlocked_at=earlier),
    ])
    session.flush()

    rarity = AccountStatsRepository(session).rarity(account_id, Language.ENGLISH)

    assert rarity is not None
    assert rarity.last_unlock == LastUnlock(latest, 2, UnlockedAchievementName(10, "a1", None, None, "a1.jpg"))


def test_rarity_without_unlocks(session: Session):
    _add_game(session, 10, 1.5)
    account_id = _add_account(session)
    _own(session, account_id, 10)

    assert AccountStatsRepository(session).rarity(account_id, Language.ENGLISH) is None


def test_games_lists_every_owned_game_with_its_progress(session: Session):
    achievements = [
        make_achievement("a0", global_percent=10.0),
        make_achievement("a1", global_percent=20.0),
        make_achievement("x0", global_percent=1.0, archived=True),
    ]
    names = {Language.ENGLISH: "Portal 2", Language.GERMAN: "Portal 2 (de)"}
    session.add(make_game(620, names=names, sets=[make_set(achievements=achievements)]))
    session.flush()
    _add_game(session, 10, 50.0)  # no translation at all
    _add_game(session, 20)  # no achievements
    _add_game(session, 30, 50.0)
    account_id = _add_account(session)
    other = _add_account(session, "2")
    first, last = datetime(2026, 10, 1, tzinfo=UTC), datetime(2026, 10, 5, tzinfo=UTC)
    _own(session, account_id, 620, "a0", "x0", unlocked_at=first)  # the archived unlock counts nowhere
    session.add(UnlockedAchievement(account_id=account_id, app_id=620, api_name="a1", unlocked_at=last))
    _own(session, account_id, 10, "a0", status=AchievementsStatus.PENDING, fetched=False)  # never fetched: unknown
    _own(session, account_id, 20)
    _own(session, other, 30, "a0")  # another account's game

    games = AccountStatsRepository(session).games(account_id, Language.GERMAN)

    assert [game.app_id for game in games] == [10, 20, 620]
    unknown, without, portal = games
    assert (portal.name, portal.name_english, portal.achievements, portal.unlocked, portal.last_unlocked_at) == (
        "Portal 2 (de)",
        "Portal 2",
        2,
        2,
        last,
    )
    assert (portal.playtime_minutes, portal.achievements_status, portal.header_url) == (1, AchievementsStatus.FETCHED, None)
    assert (unknown.name, unknown.achievements, unknown.unlocked, unknown.last_unlocked_at) == (None, 1, None, None)
    assert unknown.achievements_status == AchievementsStatus.PENDING
    assert (without.achievements, without.unlocked) == (0, 0)


def test_games_keep_the_state_of_an_earlier_fetch(session: Session):
    _add_game(session, 10, 50.0, 60.0)
    account_id = _add_account(session)
    _own(session, account_id, 10, "a0", status=AchievementsStatus.HIDDEN)

    [game] = AccountStatsRepository(session).games(account_id, Language.ENGLISH)

    assert (game.achievements_status, game.unlocked, game.achievements) == (AchievementsStatus.HIDDEN, 1, 2)


def test_games_of_an_account_without_games(session: Session):
    assert AccountStatsRepository(session).games(_add_account(session), Language.ENGLISH) == []


def test_distribution_keeps_unlocked_and_open_apart(session: Session):
    _add_game(session, 620, 0.3, 0.3, 57.9, 100.0, archived=(5.0, 6.0))
    _add_game(session, 570, 0.3, 20.0)  # fetched, but nothing unlocked
    _add_game(session, 10, 30.0, archived=(1.0,))  # only an archived unlock: not started
    _add_game(session, 440, 40.0, 41.0)  # never fetched: its unlocks are unknown
    _add_game(session, 730, 50.0)  # owned by the other account only
    account, other = _add_account(session, "1"), _add_account(session, "2")
    _own(session, account, 620, "a0", "a3", "x0")
    _own(session, account, 570)
    _own(session, account, 10, "x0")
    _own(session, account, 440, "a0", fetched=False)
    _own(session, other, 730, "a0")
    _own(session, other, 620, "a1", "a2")  # must not count for the first account
    repository = AccountStatsRepository(session)

    started = repository.global_percentage_distribution(account, started_only=True)
    every = repository.global_percentage_distribution(account, started_only=False)

    assert (started.bin_width, len(started.unlocked), len(started.open)) == (0.1, 1000, 1000)
    assert _filled(started.unlocked) == _filled(every.unlocked) == {3: 1, 999: 1}
    assert _filled(started.open) == {3: 1, 579: 1}
    assert _filled(every.open) == {3: 2, 200: 1, 300: 1, 579: 1}


def test_distribution_of_an_account_without_games(session: Session):
    histogram = AccountStatsRepository(session).global_percentage_distribution(_add_account(session), started_only=False)

    assert histogram.unlocked == histogram.open == (0,) * 1000
