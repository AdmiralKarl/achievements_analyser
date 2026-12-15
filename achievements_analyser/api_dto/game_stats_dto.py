"""The page of one game.

Archived achievements count nowhere; only their number is given. Percentages are 0–100, like Steam's global unlock
percentages. Texts are in the requested language, else English; null only if the database has neither.
"""

from datetime import datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.account_stats_dto import AccountLabel
from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.account_enums import AchievementsStatus
from achievements_analyser.core.game_enums import AppType


class GameNames(ApiDto, frozen=True):
    """A game with achievements, for choosing one in a filter."""

    app_id: int
    name: Optional[str]
    name_english: Optional[str]


class GameRarest(ApiDto, frozen=True):
    """The lowest global percentage of the game and how many achievements share it (Steam rounds to one decimal)."""

    global_percent: float
    count: int
    api_name: Annotated[Optional[str], Meta(description="null if count > 1; its texts are in sets of the same answer")]


class GameAchievementFigures(ApiDto, frozen=True):
    total: Annotated[int, Meta(description="not archived achievements")]
    archived: Annotated[int, Meta(description="removed by the developer, hidden on the page")]
    sets: Annotated[int, Meta(description="sets with at least one not archived achievement")]
    average_percent: Annotated[Optional[float], Meta(description="mean global percentage; null without achievements")]
    rarest: Annotated[Optional[GameRarest], Meta(description="null without achievements")]


class GameAchievement(ApiDto, frozen=True):
    api_name: str
    name: Optional[str]
    description: Optional[str]
    hidden: Annotated[bool, Meta(description="Steam hides the description until unlocked; the frontend covers it until clicked")]
    icon_url: str
    icon_gray_url: str
    global_percent: float


class GameAchievementSet(ApiDto, frozen=True):
    """A set with its not archived achievements in Steam's order. set_id 0 is the default set (name "")."""

    set_id: int
    name: Optional[str]
    dlc_app_id: Annotated[Optional[int], Meta(description="a DLC; null for the default set and categories of the base game")]
    achievements: list[GameAchievement]


class GameHead(ApiDto, frozen=True):
    """The game page: its head and its achievements. Release dates as in StoreItem (core/game_dto.py)."""

    app_id: int
    name: Optional[str]
    header_url: Optional[str]
    app_type: AppType
    release_date: Optional[datetime]
    original_release_date: Optional[datetime]
    is_early_access: bool
    achievements: GameAchievementFigures
    sets: Annotated[list[GameAchievementSet], Meta(description="every set at once, even for 5000 achievements")]


class GameOwner(AccountLabel, frozen=True):
    """A public account owning the game, with its unlocks of not archived achievements."""

    playtime_minutes: int
    achievements_status: AchievementsStatus
    unlocks: Annotated[
        Optional[dict[str, Optional[datetime]]],
        Meta(
            description="by api_name; null while never fetched (docs/conventions.md §12), with hidden or schema_outdated the "
            "state of an earlier fetch. The time is null if the platform gave none."
        ),
    ]
