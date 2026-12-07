"""Data classes for the unlocks over time (T10), from the repository to the web layer (CONVENTIONS.md §4).

A day is a calendar day in the time zone the caller asks for; the points in time themselves stay in UTC. An unlock
without a time (the platform gives none for some) belongs to no day and is only counted, as `undated`.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.dto.achievement_list import ListedAchievement
from achievements_analyser.dto.base import ApiDto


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
    page: int  # from 1
    page_size: int


@dataclass(slots=True, frozen=True)
class FeedAchievement:
    achievement: ListedAchievement
    unlocked_at: datetime


@dataclass(slots=True, frozen=True)
class UnlockGroup:
    """What one account unlocked in one game on one day. The counts cover the whole group."""

    account_id: int
    account_name: str
    avatar_url: Optional[str]
    app_id: int
    game_name: Optional[str]
    header_url: Optional[str]
    day: date
    count: int
    rarest_percent: float
    first_unlocked_at: datetime
    last_unlocked_at: datetime
    achievements: list[FeedAchievement]  # latest first, at most UnlockFeedRepository.MAX_PER_GROUP


@dataclass(slots=True, frozen=True)
class DayCount:
    day: date
    count: int  # unlocks, at least 1


@dataclass(slots=True, frozen=True)
class UnlockFeedPage:
    """The last three are None for the feed of one private account."""

    groups: list[UnlockGroup]  # latest first
    days: list[DayCount]  # the days of `groups`, latest first, with all their unlocks, also those on other pages
    total: int  # groups over all pages
    page: int
    page_size: int
    unlocks: Optional[int]  # unlocks with a time over all pages
    undated: Optional[int]  # unlocks without one that match the filters except the period
    not_counted_games: Optional[int]  # games with achievements whose unlocks were never fetched (CONVENTIONS.md §12)


@dataclass(slots=True, frozen=True)
class UnlocksPerDay:
    days: list[DayCount]  # only days with unlocks, earliest first
    undated: int  # unlocks without a time
    not_counted_games: int  # games with achievements whose unlocks were never fetched (CONVENTIONS.md §12)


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
