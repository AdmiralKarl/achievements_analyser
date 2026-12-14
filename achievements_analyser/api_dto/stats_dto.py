"""The statistics over the database.

Percentages are 0–100, like Steam's global unlock percentages. Texts are in the requested language, else English; null
only if the database has neither.
"""

from dataclasses import dataclass
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.game_enums import AppType


@dataclass(slots=True, frozen=True)
class GameFilter:
    """Which games a statistic covers. The statistics themselves stay the same, only their games change.

    account_ids None: every game in the database. Otherwise the games owned by at least one of these accounts.
    """

    account_ids: Optional[frozenset[int]] = None


class GameCounts(ApiDto, frozen=True):
    """Games of every app type."""

    total: int
    with_achievements: Annotated[int, Meta(description="at least one not archived achievement")]


class AchievementCounts(ApiDto, frozen=True):
    """Not archived achievements."""

    total: int
    rare: Annotated[int, Meta(description="below RARE_BELOW (database/queries/listed_achievements.py)")]


class TotalCount(ApiDto, frozen=True):
    total: int


class StatsOverview(ApiDto, frozen=True):
    """The figures of the start page. Filtered by games, only games and achievements change."""

    games: GameCounts
    achievements: AchievementCounts
    accounts: Annotated[TotalCount, Meta(description="always all accounts")]
    groups: Annotated[TotalCount, Meta(description="stored groups, always all")]


class AchievementPercent(ApiDto, frozen=True):
    api_name: str
    name: Optional[str]
    global_percent: float


class GamePercentages(ApiDto, frozen=True):
    """Global unlock percentages of one game's not archived achievements: their mean, the rarest and the most common.

    Ties (Steam rounds to one decimal) are broken by api_name, so the same achievement is picked every time.
    """

    average: float
    rarest: AchievementPercent
    most_common: AchievementPercent


class GameSummary(ApiDto, frozen=True):
    """A game in the list of all games."""

    app_id: int
    name: Optional[str]
    name_english: Optional[str]
    header_url: Optional[str]
    app_type: AppType
    achievements: Annotated[int, Meta(description="not archived")]
    owners: Annotated[int, Meta(description="public accounts that own the game")]
    percentages: Annotated[Optional[GamePercentages], Meta(description="null without achievements")]


class PercentageHistogram(ApiDto, frozen=True):
    """Not archived achievements by global unlock percentage, in bins of bin_width percent (database/queries/percentage_bins.py).

    counts[i] holds the achievements with i * bin_width percent, rounded to a bin as Steam rounds its values;
    100 % is in the last bin.
    """

    bin_width: float
    counts: tuple[int, ...]
