"""Data classes for lists of single achievements, from the repository to the web layer (CONVENTIONS.md §4).

Used by the open achievements of an account and by "easily missed" over all accounts (T6), by the panel "who of us has
it" below a row of these lists (Nachbesserungen vor T9), and by the rarest unlocks of an account and over all accounts
(T9). Percentages are 0–100, like Steam's global unlock percentages.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.dto.base import ApiDto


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
    per_game: Optional[int]  # at most this many per game, the most common first; None: all. Not with app_id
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
    # Games with achievements whose unlocks were never fetched (CONVENTIONS.md §12); None for a private account
    not_counted_games: Optional[int]


@dataclass(slots=True, frozen=True)
class MissedAchievementQuery:
    """What "easily missed" shows; see AchievementListRepository.missed_achievements for the exact rules."""

    members: Optional[Collection[int]]  # only these accounts count (a group, T12); None: every public one
    per_game: Optional[int]  # None: no limit. Does not apply with app_id
    per_player: Optional[int]  # counts only rows with a single missing account; None: no limit. Not with player or app_id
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


class AchievementAccount(ApiDto, frozen=True):
    """A public account that started the achievement's game, and whether it has the achievement."""

    account_id: int
    name: str
    avatar_url: Optional[str]
    playtime_minutes: int
    unlocked: bool
    unlocked_at: Annotated[Optional[datetime], Meta(description="null if not unlocked, or if the platform gave no time")]


@dataclass(slots=True, frozen=True)
class AccountRarestQuery:
    """Which of an account's unlocks to list; see AchievementListRepository.account_rarest_achievements."""

    per_game: Optional[int]  # at most this many per game, the rarest first; None: all. Not with app_id
    app_id: Optional[int]  # only this game
    hide_dlc: bool
    rare_only: bool  # only below RARE_BELOW
    undated_only: bool  # only those the platform gave no time for (T10)
    page: int  # from 1
    page_size: int


@dataclass(slots=True, frozen=True)
class AccountRarestAchievement:
    achievement: ListedAchievement
    unlocked_at: Optional[datetime]  # None if the platform gave no time
    owners: int  # public accounts that started the game: the "n" of "k of n"
    have: int  # of those, how many have the achievement


@dataclass(slots=True, frozen=True)
class AccountRarestPage:
    items: list[AccountRarestAchievement]
    total: int  # rows over all pages, after per_game
    page: int
    page_size: int
    # Games with achievements whose unlocks were never fetched (CONVENTIONS.md §12); None for a private account
    not_counted_games: Optional[int]


@dataclass(slots=True, frozen=True)
class RarestAchievementQuery:
    """What the rarest unlocks over all accounts show; see AchievementListRepository.rarest_achievements."""

    members: Optional[Collection[int]]  # only these accounts count (a group, T12); None: every public one
    per_game: Optional[int]  # None: no limit. Does not apply with app_id
    per_player: Optional[int]  # counts only rows with a single account; None: no limit. Not with player or app_id
    player: Optional[int]  # only achievements this account has
    app_id: Optional[int]
    hide_dlc: bool
    limit: int


@dataclass(slots=True, frozen=True)
class UnlockingAccount:
    account_id: int
    name: str
    avatar_url: Optional[str]
    unlocked_at: Optional[datetime]  # None if the platform gave no time


@dataclass(slots=True, frozen=True)
class RarestAchievement:
    achievement: ListedAchievement
    unlocked_by: list[UnlockingAccount]  # earliest first, unknown times last
    owners: int  # public accounts that started the game


@dataclass(slots=True, frozen=True)
class RarestAchievementList:
    items: list[RarestAchievement]
    has_more: bool  # more rows than the limit
    not_counted_games: int  # owned games of public accounts whose unlocks were never fetched (CONVENTIONS.md §12)


class AccountRareUnlocks(ApiDto, frozen=True):
    """How many rare achievements a public account has."""

    account_id: int
    name: str
    avatar_url: Optional[str]
    lowest_percent: Annotated[Optional[float], Meta(description="of its rarest unlock; null without any unlock")]
    below: Annotated[
        dict[int, int], Meta(description="limit in percent -> unlocks below it, every limit of RARE_LIMITS")
    ]


class AchievementsBelow(ApiDto, frozen=True):
    below: Annotated[dict[int, int], Meta(description="different achievements at least one of the accounts has")]


class RareUnlocks(ApiDto, frozen=True):
    """Every limit at once, so switching between them needs no new request."""

    accounts: Annotated[list[AccountRareUnlocks], Meta(description="public accounts with known unlocks, by name")]
    achievements: AchievementsBelow
    not_counted_games: Annotated[
        int, Meta(description="owned games of public accounts whose unlocks were never fetched (CONVENTIONS.md §12)")
    ]
