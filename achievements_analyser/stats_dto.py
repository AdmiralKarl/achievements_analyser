"""Data classes for the statistics, passed from the repository to the web layer (CONVENTIONS.md §4)."""

from collections.abc import Mapping
from dataclasses import dataclass

from achievements_analyser.game_enums import AppType


@dataclass(slots=True, frozen=True)
class GameCounts:
    """Games of every app type. "With achievements" means at least one that is not archived."""

    total: int
    with_achievements: int
    without_achievements: int
    by_app_type: Mapping[AppType, int]  # every AppType, also those with 0


@dataclass(slots=True, frozen=True)
class StatsOverview:
    games: GameCounts
    achievements: int  # not archived
    accounts: int


@dataclass(slots=True, frozen=True)
class PercentageHistogram:
    """Not archived achievements by global unlock percentage, in bins of bin_width percent.

    counts[i] holds the achievements with i * bin_width <= percent < (i + 1) * bin_width; 100 % is in the last bin.
    """

    bin_width: int
    counts: tuple[int, ...]
