"""The statistics of single player accounts.

Percentages are 0–100, like Steam's global unlock percentages. Texts are in the requested language, else English; null
only if the database has neither.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.api_dto import ApiDto
from achievements_analyser.core.account_enums import AccountVisibility, AchievementsStatus, Platform


class AccountLabel(ApiDto, frozen=True):
    """How a row names a player account."""

    account_id: int
    name: Annotated[str, Meta(description="chosen by whoever added the account")]
    avatar_url: Optional[str]


class AccountBase(ApiDto, frozen=True):
    """A player account as stored by the last sync."""

    account_id: int
    platform: Platform
    external_id: Annotated[
        str, Meta(description="the platform's id, for Steam the SteamID64; the settings page searches by it too")
    ]
    name: Annotated[str, Meta(description="chosen by whoever added the account")]
    display_name: Annotated[str, Meta(description="chosen by the player on the platform")]
    avatar_url: Optional[str]
    visibility: AccountVisibility


class AccountInfo(AccountBase, frozen=True):
    """The account itself, without figures."""

    data_shown: Annotated[
        bool, Meta(description="whether the account's pages show its stored data to the caller: public, or the caller is admin")
    ]
    last_fetched_at: datetime


class AccountGames(ApiDto, frozen=True):
    """The games of an account and how far their unlocks are known (docs/conventions.md §12)."""

    total: int
    with_achievements: Annotated[int, Meta(description="at least one not archived achievement")]
    without_achievements: int
    by_status: Annotated[
        dict[AchievementsStatus, int], Meta(description="games with achievements; every status, also those with 0")
    ]
    counted: Annotated[
        int,
        Meta(
            description="games with achievements whose unlocks were fetched at least once: they count towards the "
            "figures, even if the last attempt failed (hidden, schema_outdated)"
        ),
    ]
    not_counted: Annotated[int, Meta(description="never fetched: left out of every figure")]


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
    """One account with its figures. games and progress are None for a private account."""

    account: AccountInfo
    games: Optional[AccountGames]
    progress: Optional[AccountProgress]


class AccountGame(ApiDto, frozen=True):
    """One owned game with the account's progress in it. Archived achievements count nowhere."""

    app_id: int
    name: Optional[str]
    name_english: Optional[str]
    header_url: Optional[str]
    playtime_minutes: int
    achievements_status: AchievementsStatus
    achievements: Annotated[int, Meta(description="not archived achievements; 0 for a game without any")]
    unlocked: Annotated[
        Optional[int],
        Meta(description="null while the unlocks were never fetched: unknown, not 0. After an earlier fetch its state."),
    ]
    last_unlocked_at: Annotated[
        Optional[datetime], Meta(description="like unlocked; also null if the platform gave no time for any unlock")
    ]


class UnlockedAchievementName(ApiDto, frozen=True):
    app_id: int
    api_name: str
    name: Optional[str]
    game_name: Optional[str]
    icon_url: str


class RarestUnlock(ApiDto, frozen=True):
    """The lowest global percentage among the account's unlocks and how many unlocks share it.

    Steam rounds to one decimal, so ties are common. Only a single one is named; the sub-page "Rarity" lists them all.
    """

    global_percent: float
    count: int
    achievement: Annotated[Optional[UnlockedAchievementName], Meta(description="null if count > 1")]


class LastUnlock(ApiDto, frozen=True):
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


class AccountCompletion(ApiDto, frozen=True):
    average: Annotated[
        Optional[float],
        Meta(description="mean completion per game over the started games, as Steam computes it; null without any"),
    ]
    started_games: Annotated[int, Meta(description="games with at least one unlock")]
    average_all: Annotated[
        Optional[float], Meta(description="over all counted games, also those without an unlock; null without any")
    ]


class AccountAchievements(ApiDto, frozen=True):
    unlocked: int
    total: Annotated[int, Meta(description="all achievements of the counted games")]


class AccountOverview(ApiDto, frozen=True):
    """The key figures of a profile over the counted games. Every field is null for a private account."""

    games: Optional[AccountGames]
    completion: Optional[AccountCompletion]
    achievements: Optional[AccountAchievements]
    perfect_games: Optional[int]
    rarest: Annotated[Optional[RarestUnlock], Meta(description="null without any unlock")]
    average_rarity: Annotated[
        Optional[float], Meta(description="mean global percentage of all unlocks, smaller is rarer; null without any")
    ]
    last_unlock: Annotated[Optional[LastUnlock], Meta(description="null without an unlock with a known time")]

    @classmethod
    def of(cls, games: AccountGames, progress: AccountProgress, rarity: Optional[AccountRarity]) -> AccountOverview:
        """The figures of a public account; rarity is None without any unlock."""
        return cls(
            games=games,
            completion=AccountCompletion(
                average=progress.average_completion,
                started_games=progress.started_games,
                average_all=progress.average_completion_all,
            ),
            achievements=AccountAchievements(unlocked=progress.unlocked, total=progress.achievements),
            perfect_games=progress.perfect_games,
            rarest=None if rarity is None else rarity.rarest,
            average_rarity=None if rarity is None else rarity.average_percent,
            last_unlock=None if rarity is None else rarity.last_unlock,
        )


class AccountFigures(ApiDto, frozen=True):
    """A public account in the list of players, over the counted games. Names and avatars come from AccountInfo."""

    account_id: int
    games_with_achievements: int
    unlocked_achievements: int
    average_completion: Annotated[Optional[float], Meta(description="as in AccountCompletion.average")]
    perfect_games: int
    not_counted_games: Annotated[int, Meta(description="games with achievements whose unlocks were never fetched")]

    @classmethod
    def of(cls, account_id: int, games: AccountGames, progress: AccountProgress) -> AccountFigures:
        return cls(
            account_id=account_id,
            games_with_achievements=games.with_achievements,
            unlocked_achievements=progress.unlocked,
            average_completion=progress.average_completion,
            perfect_games=progress.perfect_games,
            not_counted_games=games.not_counted,
        )


class AccountPercentageHistogram(ApiDto, frozen=True):
    """The account's not archived achievements by global unlock percentage, in two series over the same bins.

    Bins as in PercentageHistogram (api_dto/stats_dto.py): bin i starts at i * bin_width percent, 100 % is in the last one.
    """

    bin_width: float
    unlocked: tuple[int, ...]
    open_started: Annotated[tuple[int, ...], Meta(description="not unlocked, in the games with at least one unlock")]
    open_all: Annotated[tuple[int, ...], Meta(description="not unlocked, in every counted game")]
