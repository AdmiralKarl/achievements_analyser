from datetime import UTC, datetime
from typing import Optional

import pytest

from achievements_analyser.api_dto.account_stats_dto import AccountLabel
from achievements_analyser.api_dto.group_dto import (
    AchievementsTogether,
    GamesTogether,
    Group,
    GroupListEntry,
    GroupMember,
    GroupOverview,
    PerfectGames,
)
from achievements_analyser.core.account_enums import AccountVisibility


def _member(account_id: int, left_out: Optional[AccountVisibility] = None) -> GroupMember:
    return GroupMember(account_id, f"name {account_id}", "display", f"{account_id}.jpg", datetime(2026, 12, 1, tzinfo=UTC), left_out)


def _overview() -> GroupOverview:
    return GroupOverview.of_figures(
        games=1, owned_by_all=2, complemented=3, unlocked=4, achievements=5, perfect_games=6, only_together=7, not_counted_games=8
    )


def test_overview_of_figures_puts_each_figure_in_its_place() -> None:
    assert _overview() == GroupOverview(
        games=GamesTogether(total=1, owned_by_all=2, complemented=3),
        achievements=AchievementsTogether(unlocked=4, total=5),
        perfect_games=PerfectGames(total=6, only_together=7),
        not_counted_games=8,
    )


def test_left_out_members_are_not_counted() -> None:
    group = Group(1, "Koop", [_member(1), _member(2, AccountVisibility.PROFILE_PRIVATE), _member(3, AccountVisibility.GAME_DETAILS_HIDDEN), _member(4)])

    assert group.counted_accounts == {1, 4}


def test_list_entry_has_the_group_and_its_overview() -> None:
    entry = GroupListEntry.of(Group(1, "Koop", [_member(1, AccountVisibility.PROFILE_PRIVATE), _member(2)]), _overview())

    assert (entry.group_id, entry.name) == (1, "Koop")
    assert entry.members == [AccountLabel(1, "name 1", "1.jpg"), AccountLabel(2, "name 2", "2.jpg")]
    assert GroupOverview(entry.games, entry.achievements, entry.perfect_games, entry.not_counted_games) == _overview()


def test_a_comparison_has_no_list_entry() -> None:
    with pytest.raises(ValueError, match="comparison"):
        GroupListEntry.of(Group(None, None, [_member(1), _member(2)]), _overview())
