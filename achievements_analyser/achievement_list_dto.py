"""Data classes for lists of single achievements, from the repository to the web layer (CONVENTIONS.md §4).

Used by the open achievements of an account and by "easily missed" over all accounts (T6), and by the panel "who of
us has it" below a row of these lists (Nachbesserungen vor T9). Percentages are 0–100, like Steam's global unlock
percentages.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(slots=True, frozen=True)
class SetLabel:
    """The set of an achievement unless it is the default set: either a DLC (dlc_app_id) or a category of the base game."""

    set_id: int
    name: Optional[str]  # in the requested language, else English; None (or "") if the database has none
    dlc_app_id: Optional[int]


@dataclass(slots=True, frozen=True)
class ListedAchievement:
    """One achievement with what a row of a list shows. Texts in the requested language, else English."""

    app_id: int
    game_name: Optional[str]
    header_url: Optional[str]
    api_name: str
    name: Optional[str]
    description: Optional[str]
    hidden: bool  # Steam hides the description until unlocked; the frontend covers it until clicked
    icon_url: str
    icon_gray_url: str
    global_percent: float
    achievement_set: Optional[SetLabel]  # None for the default set


@dataclass(slots=True, frozen=True)
class OpenAchievementQuery:
    """What the list of an account's open achievements shows; see AchievementListRepository.open_achievements."""

    started_only: bool  # only games with at least one unlock
    per_game: Optional[int]  # at most this many per game, the most common first; None: all
    app_id: Optional[int]  # only this game
    page: int  # from 1
    page_size: int


@dataclass(slots=True, frozen=True)
class OpenAchievement:
    achievement: ListedAchievement
    owners: int  # public accounts that started the game: the "n" of "k of n"
    have: int  # of those, how many have the achievement


@dataclass(slots=True, frozen=True)
class OpenAchievementPage:
    items: list[OpenAchievement]
    total: int  # rows over all pages, after per_game
    page: int
    page_size: int
    not_counted_games: int  # games with achievements whose unlocks were never fetched (CONVENTIONS.md §12)


@dataclass(slots=True, frozen=True)
class MissedAchievementQuery:
    """What "easily missed" shows; see AchievementListRepository.missed_achievements for the exact rules."""

    per_game: Optional[int]  # None: no limit
    per_player: Optional[int]  # counts only rows with a single missing account; None: no limit
    player: Optional[int]  # only achievements this account misses
    app_id: Optional[int]
    most_of_us: bool  # beta: only achievements most of our players with a start in the game have
    hide_dlc: bool
    limit: int


@dataclass(slots=True, frozen=True)
class MissingAccount:
    account_id: int
    name: str
    avatar_url: Optional[str]
    playtime_minutes: int


@dataclass(slots=True, frozen=True)
class MissedAchievement:
    achievement: ListedAchievement
    missing: list[MissingAccount]  # most playtime first
    owners: int  # public accounts that started the game; owners - len(missing) have the achievement


@dataclass(slots=True, frozen=True)
class MissedAchievementList:
    items: list[MissedAchievement]
    has_more: bool  # more rows than the limit
    not_counted_games: int  # owned games of public accounts whose unlocks were never fetched (CONVENTIONS.md §12)


@dataclass(slots=True, frozen=True)
class AchievementAccount:
    """A public account that started the achievement's game, and whether it has the achievement."""

    account_id: int
    name: str
    avatar_url: Optional[str]
    playtime_minutes: int
    unlocked: bool
    unlocked_at: Optional[datetime]  # None if not unlocked, or if the platform gave no time
