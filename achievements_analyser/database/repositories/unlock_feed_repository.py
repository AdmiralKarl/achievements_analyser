"""Read-only unlocks over time, for the web layer (CONVENTIONS.md §4: reading without logic).

- The database stores points in time; a day exists only in a time zone. Feed and calendar form the days with the same
  expression (_dated), so a day of the calendar always has exactly the unlocks the feed shows for it.
- The feed is grouped by account, game and day. A page counts groups, so no group is torn apart by the end of a page.
- Unlocks without a time are in no group and no day, but every answer says how many there are.
"""

from collections import defaultdict
from collections.abc import Collection, Sequence
from datetime import date, timedelta
from typing import Any, Final, Optional

from sqlalchemy import (
    CTE,
    ColumnElement,
    Date,
    Integer,
    Select,
    Subquery,
    and_,
    cast,
    distinct,
    extract,
    func,
    or_,
    select,
    tuple_,
)
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.account_stats_dto import AccountLabel
from achievements_analyser.api_dto.unlock_feed_dto import (
    DayCount,
    DayRange,
    FeedAchievement,
    RareAchievementCount,
    RecentUnlocks,
    UnlockFeedPage,
    UnlockFeedQuery,
    UnlockGroup,
    UnlockPeriod,
    UnlocksPerDay,
    UnlocksSummary,
)
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement, Game
from achievements_analyser.database.queries.account_visibility import public_accounts
from achievements_analyser.database.queries.listed_achievements import (
    RARE_BELOW,
    counted_unlocks,
    listed_achievement,
    listed_achievement_columns,
    not_counted_games,
)
from achievements_analyser.database.queries.translated_names import game_name

type _GroupKey = tuple[int, int, date]  # account id, app id, day


class UnlockFeedRepository:
    # A group can have hundreds (276 on one day happened); the rest is only counted (PLAN.md T10)
    MAX_PER_GROUP: Final = 100
    # What "recent" and "rare" mean in the tiles (summary). Steam calls below 10 % rare, but that are thousands
    RECENT_DAYS: Final = 30
    SUMMARY_RARE_BELOW: Final = 1
    # The fixed weeks are laid out in a leap year, so that a date is in the same week in every year
    LEAP_YEAR: Final = 2024
    WEEKS: Final = 52

    def __init__(self, session: Session) -> None:
        self._session = session

    def feed(self, language: Language, query: UnlockFeedQuery) -> UnlockFeedPage:
        """One page of the unlocks, latest first, grouped by account, game and day."""
        accounts = public_accounts(query.members)
        if query.account_id is not None:
            account = PlayerAccount.id == query.account_id
            accounts = account if query.show_hidden else and_(accounts, account)
        matching = self._matching(accounts, query)
        unlocks = self._in_period(self._dated(matching, query.time_zone), query.period).cte("in_period")
        groups = (
            select(
                unlocks.c.account_id,
                unlocks.c.app_id,
                unlocks.c.day,
                func.count().label("unlocks"),
                func.min(unlocks.c.global_percent).label("rarest_percent"),
                func.min(unlocks.c.unlocked_at).label("first_unlocked_at"),
                func.max(unlocks.c.unlocked_at).label("last_unlocked_at"),
            )
            .group_by(unlocks.c.account_id, unlocks.c.app_id, unlocks.c.day)
            .subquery("groups")
        )
        # sum() of a count is numeric in PostgreSQL, which would arrive as Decimal
        total, unlock_count = self._session.execute(
            select(func.count(), cast(func.coalesce(func.sum(groups.c.unlocks), 0), Integer)).select_from(groups)
        ).one()
        rows = self._session.execute(
            select(
                groups,
                PlayerAccount.name.label("account_name"),
                PlayerAccount.avatar_url,
                game_name(groups.c.app_id, language).label("game_name"),
                Game.header_url,
            )
            .join(PlayerAccount, PlayerAccount.id == groups.c.account_id)
            .join(Game, Game.app_id == groups.c.app_id)
            # The ids make the order unique, so pages do not overlap
            .order_by(groups.c.day.desc(), groups.c.last_unlocked_at.desc(), groups.c.account_id, groups.c.app_id)
            .limit(query.page_size)
            .offset((query.page - 1) * query.page_size)
        ).all()
        achievements = self._achievements(unlocks, [(row.account_id, row.app_id, row.day) for row in rows], language)
        return UnlockFeedPage(
            items=[
                UnlockGroup(
                    app_id=row.app_id,
                    game_name=row.game_name,
                    header_url=row.header_url,
                    day=row.day,
                    count=row.unlocks,
                    rarest_percent=row.rarest_percent,
                    first_unlocked_at=row.first_unlocked_at,
                    last_unlocked_at=row.last_unlocked_at,
                    achievements=achievements[row.account_id, row.app_id, row.day],
                    account=AccountLabel(row.account_id, row.account_name, row.avatar_url) if query.with_account else None,
                )
                for row in rows
            ],
            days=self._day_counts(unlocks, {row.day for row in rows}),
            total=total,
            page=query.page,
            page_size=query.page_size,
            unlocks=unlock_count,
            undated=self._undated(matching),
            not_counted_games=not_counted_games(self._session, accounts),
        )

    def per_day(self, account_id: int, time_zone: str) -> UnlocksPerDay:
        """How many achievements the account unlocked on each day."""
        account = PlayerAccount.id == account_id
        unlocks = self._dated(counted_unlocks(account), time_zone)
        rows = self._session.execute(select(unlocks.c.day, func.count()).group_by(unlocks.c.day).order_by(unlocks.c.day)).all()
        return UnlocksPerDay(
            days=[DayCount(day, count) for day, count in rows],
            undated=self._undated(counted_unlocks(account)),
            not_counted_games=not_counted_games(self._session, account),
        )

    def summary(self, members: Optional[Collection[int]] = None) -> UnlocksSummary:
        """The figures of the tiles over all public accounts or the members of a group, see UnlocksSummary."""
        accounts = public_accounts(members)
        is_rare = Achievement.global_percent < float(self.SUMMARY_RARE_BELOW)
        # To the second, so no time zone is needed; NULL (never counted) without a time
        is_recent = UnlockedAchievement.unlocked_at > func.now() - timedelta(days=self.RECENT_DAYS)
        unlocks = (
            counted_unlocks(accounts)
            .add_columns(is_rare.label("is_rare"), is_recent.label("is_recent"))
            .where(or_(is_rare, is_recent))
            .subquery("unlocks")
        )
        rare, recent = self._session.execute(
            select(
                func.count(distinct(tuple_(unlocks.c.app_id, unlocks.c.api_name))).filter(unlocks.c.is_rare),
                func.count().filter(unlocks.c.is_recent),
            )
        ).one()
        return UnlocksSummary(
            recent=RecentUnlocks(days=self.RECENT_DAYS, unlocks=recent),
            rare=RareAchievementCount(below=self.SUMMARY_RARE_BELOW, achievements=rare),
            last_fetched_at=self._session.scalar(select(func.max(PlayerAccount.last_fetched_at)).where(accounts)),
        )

    def knows_time_zone(self, name: str) -> bool:
        """Whether PostgreSQL has this time zone; the other methods fail with a name it does not have.

        It would also accept abbreviations and formulas ("CET-1CEST"). Asks by parsing a time, which unlike a look into
        pg_timezone_names does not read all zones.
        """
        return bool(self._session.scalar(select(func.pg_input_is_valid(f"2000-01-01 00:00 {name}", "timestamptz"))))

    @classmethod
    def fixed_week(cls, week: int) -> tuple[tuple[int, int], tuple[int, int]]:
        """First and last day of one of the 52 fixed weeks as (month, day), both included.

        Week 1 begins on January 1 in every year, the last week is December 23 to 31. So Christmas is always in the same
        week, unlike with ISO weeks. The frontend draws the same weeks (frontend/src/activityCalendar.ts).
        """
        first = date(cls.LEAP_YEAR, 1, 1) + timedelta(weeks=week - 1)
        last = date(cls.LEAP_YEAR, 12, 31) if week == cls.WEEKS else first + timedelta(days=6)
        return (first.month, first.day), (last.month, last.day)

    @staticmethod
    def _matching(accounts: ColumnElement[bool], query: UnlockFeedQuery) -> Select[*tuple[Any, ...]]:
        """The counted unlocks with the filters that apply with and without a time."""
        matching = counted_unlocks(accounts)
        if query.app_id is not None:
            matching = matching.where(Achievement.app_id == query.app_id)
        if query.rare_only:
            matching = matching.where(Achievement.global_percent < RARE_BELOW)
        return matching

    @staticmethod
    def _dated(unlocks: Select[*tuple[Any, ...]], time_zone: str) -> Subquery:
        """The unlocks with a time, and the day it was in the time zone."""
        # A subquery, so that the day is a plain column for GROUP BY; the expression with its bound parameter is not
        day = cast(func.timezone(time_zone, UnlockedAchievement.unlocked_at), Date).label("day")
        return unlocks.add_columns(day).where(UnlockedAchievement.unlocked_at.is_not(None)).subquery("dated")

    @classmethod
    def _in_period(cls, unlocks: Subquery, period: Optional[UnlockPeriod]) -> Select[*tuple[Any, ...]]:
        query = select(unlocks)
        if period is None:
            return query
        if isinstance(period, DayRange):
            return query.where(unlocks.c.day.between(period.first, period.last))
        first, last = cls.fixed_week(period.week)
        # One comparable number per date of a year: 1223 is December 23
        month_and_day = extract("month", unlocks.c.day) * 100 + extract("day", unlocks.c.day)
        return query.where(
            month_and_day.between(first[0] * 100 + first[1], last[0] * 100 + last[1]),
            extract("isodow", unlocks.c.day) == period.weekday,
        )

    def _achievements(self, unlocks: CTE, groups: Sequence[_GroupKey], language: Language) -> dict[_GroupKey, list[FeedAchievement]]:
        """The latest MAX_PER_GROUP achievements of each group; of several at the same time the rarest first."""
        result: defaultdict[_GroupKey, list[FeedAchievement]] = defaultdict(list)
        if not groups:
            return result
        key = (unlocks.c.account_id, unlocks.c.app_id, unlocks.c.day)
        rank = func.row_number().over(
            partition_by=key, order_by=(unlocks.c.unlocked_at.desc(), unlocks.c.global_percent, unlocks.c.api_name)
        )
        ranked = select(unlocks, rank.label("rank")).where(tuple_(*key).in_(groups)).subquery("ranked")
        rows = self._session.execute(
            listed_achievement_columns(ranked.c.app_id, ranked.c.api_name, language)
            .add_columns(ranked.c.account_id, ranked.c.day, ranked.c.unlocked_at)
            .join(ranked, and_(ranked.c.app_id == Achievement.app_id, ranked.c.api_name == Achievement.api_name))
            .where(ranked.c.rank <= self.MAX_PER_GROUP)
            .order_by(ranked.c.rank)
        ).all()
        for row in rows:
            result[row.account_id, row.app_id, row.day].append(FeedAchievement.of(listed_achievement(row), row.unlocked_at))
        return result

    def _day_counts(self, unlocks: CTE, days: set[date]) -> list[DayCount]:
        if not days:
            return []
        rows = self._session.execute(
            select(unlocks.c.day, func.count()).where(unlocks.c.day.in_(days)).group_by(unlocks.c.day).order_by(unlocks.c.day.desc())
        ).all()
        return [DayCount(day, count) for day, count in rows]

    def _undated(self, unlocks: Select[*tuple[Any, ...]]) -> int:
        return self._count(unlocks.where(UnlockedAchievement.unlocked_at.is_(None)))

    def _count(self, unlocks: Select[*tuple[Any, ...]]) -> int:
        return self._session.scalar(select(func.count()).select_from(unlocks.subquery("unlocks"))) or 0
