"""Lists of single achievements: open, easily missed, rarest, and who of us has one.

A row of these lists is an achievement (ListedAchievement) with what the list adds. Percentages are 0–100, like Steam's
global unlock percentages. Texts are in the requested language, else English; null only if the database has neither.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Optional

from msgspec import Meta, structs

from achievements_analyser.api_dto.api_dto import ApiDto


class SetLabel(ApiDto, frozen=True):
    """The set of an achievement unless it is the default set: either a DLC (dlc_app_id) or a category of the base game."""

    set_id: int
    name: Optional[str]
    dlc_app_id: Optional[int]


class AchievementWithoutGame(ApiDto, frozen=True):
    """An achievement as a row shows it, where its game stands beside the rows (the groups of the unlock feed)."""

    api_name: str
    name: Optional[str]
    description: Optional[str]
    hidden: Annotated[bool, Meta(description="Steam hides the description until unlocked; the frontend covers it until clicked")]
    icon_url: str
    icon_gray_url: str
    global_percent: float
    achievement_set: Annotated[Optional[SetLabel], Meta(description="null for the default set")]


class ListedAchievement(AchievementWithoutGame, frozen=True):
    """One achievement with what a row of a list shows."""

    app_id: int
    game_name: Optional[str]
    header_url: Optional[str]

    def fields(self) -> dict[str, Any]:
        """The fields of the achievement, for a row that adds its own."""
        return structs.asdict(self)


@dataclass(slots=True, frozen=True)
class OpenAchievementQuery:
    """What the list of an account's open achievements shows; see AchievementListRepository.open_achievements."""

    started_only: bool  # only games with at least one unlock
    per_game: Optional[int]  # at most this many per game, the most common first; None: all. Not with app_id
    app_id: Optional[int]  # only this game
    page: int  # from 1
    page_size: int


class OpenAchievement(ListedAchievement, frozen=True):
    owners: Annotated[int, Meta(description='public accounts that started the game: the "n" of "k of n"')]
    have: Annotated[int, Meta(description="of those, how many have the achievement")]

    @classmethod
    def of(cls, achievement: ListedAchievement, owners: int, have: int) -> OpenAchievement:
        return cls(**achievement.fields(), owners=owners, have=have)


class OpenAchievementPage(ApiDto, frozen=True):
    """An account's open achievements, most common first. Empty for a private account."""

    items: list[OpenAchievement]
    total: Annotated[int, Meta(description="rows over all pages, after per_game")]
    page: int
    page_size: int
    not_counted_games: Annotated[
        Optional[int],
        Meta(description="games with achievements whose unlocks were never fetched (CONVENTIONS.md §12); null for a private account"),
    ]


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


class MissingAccount(ApiDto, frozen=True):
    """An account lacking an achievement in a game it started."""

    account_id: int
    name: str
    avatar_url: Optional[str]
    playtime_minutes: int


class MissedAchievement(ListedAchievement, frozen=True):
    missing: Annotated[list[MissingAccount], Meta(description="most playtime first")]
    owners: Annotated[
        int, Meta(description="public accounts that started the game; owners - len(missing) have the achievement")
    ]

    @classmethod
    def of(cls, achievement: ListedAchievement, missing: list[MissingAccount], owners: int) -> MissedAchievement:
        return cls(**achievement.fields(), missing=missing, owners=owners)


class MissedAchievementList(ApiDto, frozen=True):
    """ "Easily missed": achievements most players have, but some of ours lack in a game they started. A top list."""

    items: list[MissedAchievement]
    has_more: Annotated[bool, Meta(description="more rows than the limit")]
    not_counted_games: Annotated[
        int, Meta(description="owned games of public accounts whose unlocks were never fetched (CONVENTIONS.md §12)")
    ]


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


class AccountRarestAchievement(ListedAchievement, frozen=True):
    unlocked_at: Annotated[Optional[datetime], Meta(description="null if the platform gave no time")]
    owners: Annotated[int, Meta(description="as in OpenAchievement")]
    have: Annotated[int, Meta(description="as in OpenAchievement")]

    @classmethod
    def of(
        cls, achievement: ListedAchievement, unlocked_at: Optional[datetime], owners: int, have: int
    ) -> AccountRarestAchievement:
        return cls(**achievement.fields(), unlocked_at=unlocked_at, owners=owners, have=have)


class AccountRarestPage(ApiDto, frozen=True):
    """An account's unlocks, rarest first (AchievementListRepository._rarest_order). Empty for a private account."""

    items: list[AccountRarestAchievement]
    total: Annotated[int, Meta(description="rows over all pages, after per_game")]
    page: int
    page_size: int
    not_counted_games: Annotated[Optional[int], Meta(description="as in OpenAchievementPage")]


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


class UnlockingAccount(ApiDto, frozen=True):
    """An account that has an achievement."""

    account_id: int
    name: str
    avatar_url: Optional[str]
    unlocked_at: Annotated[Optional[datetime], Meta(description="null if the platform gave no time")]


class RarestAchievement(ListedAchievement, frozen=True):
    unlocked_by: Annotated[list[UnlockingAccount], Meta(description="earliest first, unknown times last")]
    owners: Annotated[int, Meta(description="public accounts that started the game")]

    @classmethod
    def of(cls, achievement: ListedAchievement, unlocked_by: list[UnlockingAccount], owners: int) -> RarestAchievement:
        return cls(**achievement.fields(), unlocked_by=unlocked_by, owners=owners)


class RarestAchievementList(ApiDto, frozen=True):
    """The rarest achievements our public accounts have, as a top list like MissedAchievementList."""

    items: list[RarestAchievement]
    has_more: Annotated[bool, Meta(description="more rows than the limit")]
    not_counted_games: Annotated[int, Meta(description="as in MissedAchievementList")]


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
