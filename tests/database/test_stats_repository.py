"""StatsRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

import pytest
from sqlalchemy.orm import Session

from achievements_analyser.database.models import PlayerAccount
from achievements_analyser.database.stats_repository import StatsRepository
from achievements_analyser.game_enums import AppType, Platform
from tests.factories import make_achievement, make_game, make_set

pytestmark = pytest.mark.db


def _add_account(session: Session, external_id: str) -> None:
    session.add(
        PlayerAccount(platform=Platform.STEAM, external_id=external_id, name="x", display_name="x", is_public=True)
    )


def _add_game(session: Session, app_id: int, *percentages: float, app_type: AppType = AppType.GAME, archived: bool = False) -> None:
    achievements = [make_achievement(f"a{index}", global_percent=percent, archived=archived) for index, percent in enumerate(percentages)]
    session.add(make_game(app_id, app_type=app_type, sets=[make_set(achievements=achievements)]))


def test_empty_database(session: Session):
    overview = StatsRepository(session).overview()

    assert (overview.games.total, overview.games.with_achievements, overview.games.without_achievements) == (0, 0, 0)
    assert overview.games.by_app_type == dict.fromkeys(AppType, 0)
    assert (overview.achievements, overview.accounts) == (0, 0)
    assert StatsRepository(session).global_percentage_distribution().counts == (0,) * StatsRepository.percent_bins()


def test_accounts_are_counted_without_any_game(session: Session):
    _add_account(session, "1")
    session.flush()

    assert StatsRepository(session).overview().accounts == 1


def test_overview_counts_games_achievements_and_accounts(session: Session):
    _add_game(session, 620, 50.0, 10.0)  # two achievements
    _add_game(session, 570)  # Dota 2: no achievements
    _add_game(session, 1, 30.0, archived=True)  # only archived achievements: counts as without
    _add_game(session, 431960, 5.0, app_type=AppType.SOFTWARE)
    _add_account(session, "1")
    _add_account(session, "2")
    session.flush()

    overview = StatsRepository(session).overview()

    assert (overview.games.total, overview.games.with_achievements, overview.games.without_achievements) == (4, 2, 2)
    assert overview.games.by_app_type == dict.fromkeys(AppType, 0) | {AppType.GAME: 3, AppType.SOFTWARE: 1}
    assert overview.achievements == 3  # the archived one is left out
    assert overview.accounts == 2


def test_percentages_lower_bound_is_inclusive_and_100_is_in_the_last_bin(session: Session):
    _add_game(session, 620, 0.0, 0.3, 9.99, 10.0, 99.5, 100.0)
    _add_game(session, 1, 50.0, archived=True)
    session.flush()

    histogram = StatsRepository(session).global_percentage_distribution()

    def bin_of(percent: float) -> int:
        return min(int(percent // StatsRepository.PERCENT_BIN_WIDTH), StatsRepository.percent_bins() - 1)

    expected: dict[int, int] = {}
    for percent in (0.0, 0.3, 9.99, 10.0, 99.5, 100.0):
        expected[bin_of(percent)] = expected.get(bin_of(percent), 0) + 1
    assert histogram.bin_width == StatsRepository.PERCENT_BIN_WIDTH
    assert len(histogram.counts) == StatsRepository.percent_bins()
    assert {index: count for index, count in enumerate(histogram.counts) if count} == expected
    # With 1 % bins: 0.0 and 0.3 in bin 0, 9.99 in bin 9, 10.0 in bin 10, 99.5 and 100.0 in the last one
    if StatsRepository.PERCENT_BIN_WIDTH == 1:
        assert expected == {0: 2, 9: 1, 10: 1, 99: 2}
