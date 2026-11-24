"""Read-only statistics over the whole database, for the web layer (CONVENTIONS.md §4: reading without logic).

Each statistic is a single SQL statement that only returns counts; no ORM objects are loaded.
"""

from typing import Final

from sqlalchemy import Integer, cast, exists, func, select
from sqlalchemy.orm import Session

from achievements_analyser.database.models import Achievement, Game, PlayerAccount
from achievements_analyser.game_enums import AppType
from achievements_analyser.stats_dto import GameCounts, PercentageHistogram, StatsOverview

class StatsRepository:
    # The only setting of the distribution; the number of bins follows from it. 1 % lets the frontend merge the
    # bins into 5 % or 10 % without asking again. Must divide 100, otherwise the last bin would be cut short.
    PERCENT_BIN_WIDTH: Final = 1

    def __init__(self, session: Session) -> None:
        if self.PERCENT_BIN_WIDTH <= 0 or 100 % self.PERCENT_BIN_WIDTH != 0:
            raise ValueError(f"PERCENT_BIN_WIDTH {self.PERCENT_BIN_WIDTH} does not divide 100")
        self._session = session

    @classmethod
    def percent_bins(cls) -> int:
        """Number of bins of global_percentage_distribution()"""
        return 100 // cls.PERCENT_BIN_WIDTH

    def overview(self) -> StatsOverview:
        has_achievement = exists().where(Achievement.app_id == Game.app_id, Achievement.archived.is_(False))
        achievements = select(func.count()).select_from(Achievement).where(Achievement.archived.is_(False))
        accounts = select(func.count()).select_from(PlayerAccount)
        # One row per app type in the database; the totals of achievements and accounts ride along in each row
        rows = self._session.execute(
            select(
                Game.app_type,
                func.count(),
                func.count().filter(has_achievement),
                achievements.scalar_subquery(),
                accounts.scalar_subquery(),
            ).group_by(Game.app_type)
        ).all()

        by_app_type = dict.fromkeys(AppType, 0) | {app_type: games for app_type, games, _, _, _ in rows}
        total = sum(by_app_type.values())
        with_achievements = sum(with_ach for _, _, with_ach, _, _ in rows)
        if rows:
            achievement_count, account_count = rows[0][3], rows[0][4]
        else:
            # No games at all; the subqueries had no row to ride along with
            achievement_count = 0
            account_count = self._session.scalar(accounts) or 0
        return StatsOverview(
            games=GameCounts(
                total=total,
                with_achievements=with_achievements,
                without_achievements=total - with_achievements,
                by_app_type=by_app_type,
            ),
            achievements=achievement_count,
            accounts=account_count,
        )

    def global_percentage_distribution(self) -> PercentageHistogram:
        # floor() puts 9.99 into bin 9 and 10.0 into bin 10; least() moves 100 % into the last bin,
        # greatest() guards against a value below 0, which Steam never sends
        # A float divisor: the column is double precision, an integer would be sent as numeric
        bins = self.percent_bins()
        floored = cast(func.floor(Achievement.global_percent / float(self.PERCENT_BIN_WIDTH)), Integer)
        bin_index = func.greatest(func.least(floored, bins - 1), 0).label("bin")
        rows = self._session.execute(
            select(bin_index, func.count()).where(Achievement.archived.is_(False)).group_by(bin_index)
        ).all()

        counts = [0] * bins
        for index, count in rows:
            counts[index] = count
        return PercentageHistogram(bin_width=self.PERCENT_BIN_WIDTH, counts=tuple(counts))
