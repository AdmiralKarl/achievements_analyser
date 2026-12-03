"""Data classes for the page of one game (T7), from the repository to the web layer (CONVENTIONS.md §4).

Archived achievements count nowhere; only their number is given. Percentages are 0–100, like Steam's global unlock
percentages. Texts are in the requested language, else English; None only if the database has neither.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from achievements_analyser.game_enums import AchievementsStatus, AppType


@dataclass(slots=True, frozen=True)
class GameNames:
    app_id: int
    name: Optional[str]  # in the requested language, else English; None only if the database has neither
    name_english: Optional[str]


@dataclass(slots=True, frozen=True)
class NamedAchievement:
    api_name: str
    name: Optional[str]
    icon_url: str


@dataclass(slots=True, frozen=True)
class RarestAchievement:
    """The lowest global percentage of the game and how many achievements share it (Steam rounds to one decimal)."""

    global_percent: float
    count: int
    achievement: Optional[NamedAchievement]  # None if count > 1


@dataclass(slots=True, frozen=True)
class GameAchievementFigures:
    total: int  # not archived achievements
    archived: int  # removed by the developer, hidden on the page
    sets: int  # sets with at least one not archived achievement
    average_percent: Optional[float]  # mean global percentage; None without achievements
    rarest: Optional[RarestAchievement]  # None without achievements


@dataclass(slots=True, frozen=True)
class GameHead:
    """The head of the game page. Release dates as in StoreItem (game_dto.py)."""

    app_id: int
    name: Optional[str]
    header_url: Optional[str]
    app_type: AppType
    release_date: Optional[datetime]
    original_release_date: Optional[datetime]
    is_early_access: bool
    achievements: GameAchievementFigures


@dataclass(slots=True, frozen=True)
class GameAchievement:
    api_name: str
    name: Optional[str]
    description: Optional[str]
    hidden: bool  # Steam hides the description until unlocked; the frontend covers it until clicked
    icon_url: str
    icon_gray_url: str
    global_percent: float


@dataclass(slots=True, frozen=True)
class GameAchievementSet:
    """A set with its not archived achievements in Steam's order. set_id 0 is the default set (name "")."""

    set_id: int
    name: Optional[str]
    dlc_app_id: Optional[int]  # a DLC; None for the default set and categories of the base game
    achievements: list[GameAchievement]


@dataclass(slots=True, frozen=True)
class GameOwner:
    """A public account owning the game, with its unlocks of not archived achievements.

    unlocks is None while the unlocks were never fetched (CONVENTIONS.md §12): unknown, not none. With HIDDEN or
    SCHEMA_OUTDATED after an earlier fetch it holds that fetch's state. The time of an unlock is None if the platform
    gave none.
    """

    account_id: int
    name: str
    avatar_url: Optional[str]
    playtime_minutes: int
    achievements_status: AchievementsStatus
    unlocks: Optional[Mapping[str, Optional[datetime]]]  # by api_name
