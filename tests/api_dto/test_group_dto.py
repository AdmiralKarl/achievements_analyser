from datetime import UTC, datetime
from typing import Optional

import pytest

from achievements_analyser.api_dto.account_stats_dto import AccountCompletion, AccountLabel, UnlockedAchievementName
from achievements_analyser.api_dto.group_dto import (
    AchievementsTogether,
    GamesTogether,
    Group,
    GroupFigures,
    GroupLastUnlock,
    GroupListEntry,
    GroupMember,
    GroupOverview,
    GroupRarestUnlock,
    PerfectGames,
)
from achievements_analyser.core.account_enums import AccountVisibility


def _member(account_id: int, left_out: Optional[AccountVisibility] = None) -> GroupMember:
    return GroupMember(account_id, f"name {account_id}", f"{account_id}.jpg", left_out)


def _figures() -> GroupFigures:
    return GroupFigures.of_figures(
        games=1,
        owned_by_all=2,
        complemented=3,
        average_completion=9.5,
        started_games=10,
        average_completion_all=11.5,
        unlocked=4,
        achievements=5,
        perfect_games=6,
        only_together=7,
        not_counted_games=8,
    )


def test_of_figures_puts_each_figure_in_its_place() -> None:
    assert _figures() == GroupFigures(
        games=GamesTogether(total=1, owned_by_all=2, complemented=3),
        completion=AccountCompletion(average=9.5, started_games=10, average_all=11.5),
        achievements=AchievementsTogether(unlocked=4, total=5),
        perfect_games=PerfectGames(total=6, only_together=7),
        not_counted_games=8,
    )


def test_overview_has_the_figures_and_the_notable_unlocks() -> None:
    figures = _figures()
    rarest = GroupRarestUnlock(0.1, 3, None, [1, 2])
    last = GroupLastUnlock(datetime(2026, 12, 1, tzinfo=UTC), 1, UnlockedAchievementName(620, "a", None, None, "a.jpg"), 2)

    overview = GroupOverview.of(figures, rarest, last)

    assert (overview.games, overview.completion, overview.achievements) == (figures.games, figures.completion, figures.achievements)
    assert (overview.perfect_games, overview.not_counted_games) == (figures.perfect_games, figures.not_counted_games)
    assert (overview.rarest, overview.last_unlock) == (rarest, last)


def test_left_out_members_are_not_counted() -> None:
    group = Group(1, "Koop", [_member(1), _member(2, AccountVisibility.PROFILE_PRIVATE), _member(3, AccountVisibility.GAME_DETAILS_HIDDEN), _member(4)])

    assert group.counted_accounts == {1, 4}


def test_list_entry_has_the_group_and_its_figures() -> None:
    entry = GroupListEntry.of(Group(1, "Koop", [_member(1, AccountVisibility.PROFILE_PRIVATE), _member(2)]), _figures())

    assert (entry.group_id, entry.name) == (1, "Koop")
    assert entry.members == [AccountLabel(1, "name 1", "1.jpg"), AccountLabel(2, "name 2", "2.jpg")]
    assert GroupFigures(entry.games, entry.completion, entry.achievements, entry.perfect_games, entry.not_counted_games) == _figures()


def test_a_comparison_has_no_list_entry() -> None:
    with pytest.raises(ValueError, match="comparison"):
        GroupListEntry.of(Group(None, None, [_member(1), _member(2)]), _figures())
