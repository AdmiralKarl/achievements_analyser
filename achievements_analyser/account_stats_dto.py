"""Data classes for the statistics of single player accounts, from the repository to the web layer (CONVENTIONS.md §4).

Percentages are 0–100, like Steam's global unlock percentages.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from achievements_analyser.game_enums import AchievementsStatus, Platform


@dataclass(slots=True, frozen=True)
class AccountInfo:
    """The account itself, as stored by the last sync."""

    id: int
    platform: Platform
    external_id: str  # for Steam the SteamID64 as text
    name: str  # chosen by whoever added the account
    display_name: str  # chosen by the player on the platform
    avatar_url: Optional[str]
    is_public: bool
    # The platform shows the profile, but no achievement of any game (on Steam: game details private). False for a
    # private profile, and for an account without games with achievements: it has nothing to hide.
    hides_achievements: bool
    last_fetched_at: datetime


@dataclass(slots=True, frozen=True)
class AccountGames:
    """The games of an account and how far their unlocks are known (CONVENTIONS.md §12).

    "With achievements" means at least one that is not archived. by_status and both counts below only cover games
    with achievements: a game without any has nothing to fetch.
    """

    total: int
    with_achievements: int
    without_achievements: int
    by_status: Mapping[AchievementsStatus, int]  # every AchievementsStatus, also those with 0
    # Unlocks fetched at least once: they count towards the figures, even if the last attempt failed (hidden, schema_outdated)
    counted: int
    not_counted: int  # never fetched: their unlocks are unknown and left out of every figure


@dataclass(slots=True, frozen=True)
class AccountProgress:
    """Unlocks over the counted games (AccountGames.counted); archived achievements count nowhere."""

    # Mean completion percentage per game over the games with at least one unlock, as Steam computes it.
    # None while no game has an unlock.
    average_completion: Optional[float]
    started_games: int  # games with at least one unlock: what average_completion is the mean of
    # Mean completion percentage over all counted games, also those without an unlock.
    average_completion_all: Optional[float]
    unlocked: int
    achievements: int  # all achievements of the counted games, unlocked or not
    perfect_games: int  # every achievement unlocked


@dataclass(slots=True, frozen=True)
class AccountSummary:
    """One account with its figures. games and progress are None for a private profile, see AccountStatsRepository."""

    account: AccountInfo
    games: Optional[AccountGames]
    progress: Optional[AccountProgress]


@dataclass(slots=True, frozen=True)
class AccountGame:
    """One owned game with the account's progress in it. Archived achievements count nowhere.

    unlocked and last_unlocked_at are None while the unlocks were never fetched (CONVENTIONS.md §12): unknown, not 0.
    With HIDDEN or SCHEMA_OUTDATED after an earlier fetch they hold that fetch's state.
    """

    app_id: int
    name: Optional[str]  # in the requested language, else English; None only if the database has neither
    name_english: Optional[str]
    header_url: Optional[str]
    playtime_minutes: int
    achievements_status: AchievementsStatus
    achievements: int  # not archived achievements of the game; 0 for a game without any
    unlocked: Optional[int]
    last_unlocked_at: Optional[datetime]  # also None if the platform gave no time for any unlock


@dataclass(slots=True, frozen=True)
class UnlockedAchievementName:
    app_id: int
    api_name: str
    name: Optional[str]  # in the requested language, else English; None only if the database has neither
    game_name: Optional[str]  # likewise
    icon_url: str


@dataclass(slots=True, frozen=True)
class RarestUnlock:
    """The lowest global percentage among the account's unlocks and how many unlocks share it.

    Steam rounds to one decimal, so ties are common. Only a single one is named; the sub-page "Rarity" lists them all.
    """

    global_percent: float
    count: int
    achievement: Optional[UnlockedAchievementName]  # None if count > 1


@dataclass(slots=True, frozen=True)
class LastUnlock:
    """The account's latest unlock with a known time, for the tile "Last unlocked" of the profile.

    Several unlocks can share that time (Steam gives seconds; a game may unlock several at once). Then the rarest of
    them is named (lowest global percentage, then app id and api name), and count says how many share the time.
    """

    unlocked_at: datetime
    count: int
    achievement: UnlockedAchievementName


@dataclass(slots=True, frozen=True)
class AccountRarity:
    """How rare the account's unlocks are, over the counted games, and the latest of them (it reads the same unlocks).

    Only for an account with at least one unlock.
    """

    average_percent: float  # mean global percentage over all unlocks: smaller is rarer
    rarest: RarestUnlock
    last_unlock: Optional[LastUnlock]  # None if the platform gave no time for any unlock


@dataclass(slots=True, frozen=True)
class AccountPercentageHistogram:
    """The account's not archived achievements by global unlock percentage, in two series over the same bins.

    Bins as in PercentageHistogram (stats_dto.py): bin i starts at i * bin_width percent, 100 % is in the last one.
    """

    bin_width: float
    unlocked: tuple[int, ...]
    open: tuple[int, ...]  # not unlocked, in the games the caller asked for
