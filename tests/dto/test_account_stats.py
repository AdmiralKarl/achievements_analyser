from datetime import UTC, datetime

from achievements_analyser.dto.account_stats import (
    AccountAchievements,
    AccountCompletion,
    AccountGames,
    AccountOverview,
    AccountProgress,
    AccountRarity,
    LastUnlock,
    RarestUnlock,
    UnlockedAchievementName,
)
from achievements_analyser.game_enums import AchievementsStatus

GAMES = AccountGames(
    total=3,
    with_achievements=2,
    without_achievements=1,
    by_status=dict.fromkeys(AchievementsStatus, 0) | {AchievementsStatus.FETCHED: 2},
    counted=2,
    not_counted=0,
)
PROGRESS = AccountProgress(
    average_completion=50.0, started_games=1, average_completion_all=25.0, unlocked=4, achievements=8, perfect_games=0
)


def test_overview_of_puts_each_figure_in_its_place() -> None:
    name = UnlockedAchievementName(620, "rare", "Weckruf", "Portal 2", "rare.jpg")
    rarest = RarestUnlock(global_percent=1.5, count=1, achievement=name)
    last = LastUnlock(unlocked_at=datetime(2026, 10, 3, tzinfo=UTC), count=2, achievement=name)
    overview = AccountOverview.of(GAMES, PROGRESS, AccountRarity(average_percent=30.0, rarest=rarest, last_unlock=last))
    assert overview == AccountOverview(
        games=GAMES,
        completion=AccountCompletion(average=50.0, started_games=1, average_all=25.0),
        achievements=AccountAchievements(unlocked=4, total=8),
        perfect_games=0,
        rarest=rarest,
        average_rarity=30.0,
        last_unlock=last,
    )


def test_overview_without_unlocks_has_no_rarity() -> None:
    overview = AccountOverview.of(GAMES, PROGRESS, None)
    assert (overview.rarest, overview.average_rarity, overview.last_unlock) == (None, None, None)


def test_games_by_status_are_keyed_by_value() -> None:
    assert GAMES.to_json()["by_status"] == {"pending": 0, "fetched": 2, "hidden": 0, "schema_outdated": 0}
