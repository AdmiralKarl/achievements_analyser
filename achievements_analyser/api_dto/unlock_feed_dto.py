"""The unlocks over time.

A day is a calendar day in the time zone the caller asks for; the points in time themselves stay in UTC. An unlock
without a time (the platform gives none for some) belongs to no day and is only counted, as `undated`.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.api_dto.achievement_list_dto import AchievementWithoutGame, ListedAchievement
from achievements_analyser.api_dto.api_dto import ApiDto


@dataclass(slots=True, frozen=True)
class DayRange:
    """All days from `first` to `last`, both included."""

    first: date
    last: date


@dataclass(slots=True, frozen=True)
class WeekdayOfWeek:
    """One weekday in one of the 52 fixed weeks, in every year; see UnlockFeedRepository.fixed_week."""

    week: int  # 1 to 52
    weekday: int  # 1 (Monday) to 7 (Sunday)


type UnlockPeriod = DayRange | WeekdayOfWeek


@dataclass(slots=True, frozen=True)
class UnlockFeedQuery:
    """Which unlocks the feed shows; see UnlockFeedRepository.feed."""

    members: Optional[Collection[int]]  # only these accounts count (a group, T12); None: every public one
    account_id: Optional[int]  # only this account of them
    time_zone: str  # IANA name, e.g. Europe/Berlin: where a day begins and ends
    period: Optional[UnlockPeriod]
    app_id: Optional[int]  # only this game
    rare_only: bool  # only achievements below RARE_BELOW
    with_account: bool  # name the account of each group
    page: int  # from 1
    page_size: int
    show_hidden: bool = False  # with account_id: also if the account is private


class FeedAchievement(AchievementWithoutGame, frozen=True):
    """An achievement of a group; the group names its game."""

    unlocked_at: datetime

    @classmethod
    def of(cls, achievement: ListedAchievement, unlocked_at: datetime) -> FeedAchievement:
        own = {name: getattr(achievement, name) for name in AchievementWithoutGame.__struct_fields__}
        return cls(**own, unlocked_at=unlocked_at)


class FeedAccount(ApiDto, frozen=True):
    account_id: int
    name: str
    avatar_url: Optional[str]


class UnlockGroup(ApiDto, frozen=True, omit_defaults=True):
    """What one account unlocked in one game on one day. The counts cover the whole group."""

    app_id: int
    game_name: Optional[str]
    header_url: Optional[str]
    day: date
    count: int
    rarest_percent: float
    first_unlocked_at: datetime
    last_unlocked_at: datetime
    achievements: Annotated[
        list[FeedAchievement],
        Meta(description="latest first, at most UnlockFeedRepository.MAX_PER_GROUP, so count can be higher"),
    ]
    account: Annotated[
        Optional[FeedAccount], Meta(description="only in the feed over all accounts; left out, not null, in the others")
    ] = None


class DayCount(ApiDto, frozen=True):
    day: date
    count: Annotated[int, Meta(description="unlocks, at least 1")]


class UnlockFeedPage(ApiDto, frozen=True):
    """A page counts groups, not achievements. The last three are null for the feed of a private account."""

    items: Annotated[list[UnlockGroup], Meta(description="latest first")]
    days: Annotated[
        list[DayCount],
        Meta(description="the days of `items`, latest first, with all their unlocks, also those on other pages"),
    ]
    total: Annotated[int, Meta(description="groups over all pages")]
    page: int
    page_size: int
    unlocks: Annotated[Optional[int], Meta(description="unlocks with a time over all pages")]
    undated: Annotated[
        Optional[int], Meta(description="unlocks without one that match the filters except the period; not in the list")
    ]
    not_counted_games: Annotated[
        Optional[int], Meta(description="games with achievements whose unlocks were never fetched (CONVENTIONS.md §12)")
    ]


class UnlocksPerDay(ApiDto, frozen=True):
    """An account's unlocks per day; the browser computes the calendar, the years and the key figures from it."""

    days: Annotated[list[DayCount], Meta(description="only days with unlocks, earliest first")]
    undated: Annotated[Optional[int], Meta(description="unlocks without a time; null for a private account")]
    not_counted_games: Annotated[Optional[int], Meta(description="as in UnlockFeedPage; null for a private account")]


class RecentUnlocks(ApiDto, frozen=True):
    days: int
    unlocks: Annotated[int, Meta(description="of the last `days` days")]


class RareAchievementCount(ApiDto, frozen=True):
    below: Annotated[int, Meta(description="a global percentage")]
    achievements: Annotated[int, Meta(description="different achievements below it that at least one account has")]


class UnlocksSummary(ApiDto, frozen=True):
    """How much and how rare: the figures of the tiles "Rarity" and "Activity", over the public accounts."""

    recent: RecentUnlocks
    rare: RareAchievementCount
    last_fetched_at: Annotated[Optional[datetime], Meta(description="latest sync of a public account; null without one")]
