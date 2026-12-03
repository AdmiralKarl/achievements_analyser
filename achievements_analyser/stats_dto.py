"""Data classes for the statistics, passed from the repository to the web layer (CONVENTIONS.md §4)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Optional

from achievements_analyser.game_enums import AppType


@dataclass(slots=True, frozen=True)
class GameFilter:
    """Which games a statistic covers. The statistics themselves stay the same, only their games change.

    account_ids None: every game in the database. Otherwise the games owned by at least one of these accounts.
    """

    account_ids: Optional[frozenset[int]] = None


@dataclass(slots=True, frozen=True)
class GameCounts:
    """Games of every app type. "With achievements" means at least one that is not archived."""

    total: int
    with_achievements: int
    without_achievements: int
    by_app_type: Mapping[AppType, int]  # every AppType, also those with 0


@dataclass(slots=True, frozen=True)
class AchievementCounts:
    """Not archived achievements."""

    total: int
    rare: int  # below RARE_BELOW (database/listed_achievements.py)


@dataclass(slots=True, frozen=True)
class StatsOverview:
    games: GameCounts
    achievements: AchievementCounts
    accounts: int  # always all accounts, also when the games are filtered
    groups: int  # stored groups of accounts, always all as well


@dataclass(slots=True, frozen=True)
class AchievementPercent:
    api_name: str
    name: Optional[str]  # in the requested language, else English; None only if the database has neither
    global_percent: float


@dataclass(slots=True, frozen=True)
class GamePercentages:
    """Global unlock percentages of one game's not archived achievements: their mean, the rarest and the most common.

    Ties (Steam rounds to one decimal) are broken by api_name, so the same achievement is picked every time.
    """

    average: float
    rarest: AchievementPercent
    most_common: AchievementPercent


@dataclass(slots=True, frozen=True)
class GameSummary:
    """A game in the list of all games."""

    app_id: int
    name: Optional[str]  # in the requested language, else English; None only if the database has neither
    name_english: Optional[str]
    header_url: Optional[str]
    app_type: AppType
    achievements: int  # not archived
    owners: int  # public accounts that own the game
    percentages: Optional[GamePercentages]  # None without achievements


@dataclass(slots=True, frozen=True)
class PercentageHistogram:
    """Not archived achievements by global unlock percentage, in bins of bin_width percent (database/percentage_bins.py).

    counts[i] holds the achievements with i * bin_width percent, rounded to a bin as Steam rounds its values;
    100 % is in the last bin.
    """

    bin_width: float
    counts: tuple[int, ...]
