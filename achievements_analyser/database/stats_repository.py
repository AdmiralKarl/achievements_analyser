"""Read-only statistics over the database, for the web layer (CONVENTIONS.md §4: reading without logic).

Each statistic is a single SQL statement that only returns counts; no ORM objects are loaded.
Every statistic takes a GameFilter: over all games, or only over the games some accounts own.
"""

from collections.abc import Collection
from typing import Final

from sqlalchemy import ColumnElement, Subquery, exists, func, select, true
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import InstrumentedAttribute, Session

from achievements_analyser.database.account_visibility import public_accounts
from achievements_analyser.database.group_models import AccountGroup
from achievements_analyser.database.listed_achievements import RARE_BELOW
from achievements_analyser.database.models import Achievement, Game, OwnedGame, PlayerAccount
from achievements_analyser.database.percentage_bins import BIN_WIDTH, bin_counts, percentage_bin
from achievements_analyser.database.translated_names import achievement_name, game_name
from achievements_analyser.game_enums import AppType, Language
from achievements_analyser.stats_dto import (
    AchievementCounts,
    AchievementPercent,
    GameCounts,
    GameFilter,
    GamePercentages,
    GameSummary,
    PercentageHistogram,
    StatsOverview,
)


class StatsRepository:
    # Default of every statistic; usable as a default argument below, the class body has it already
    ALL_GAMES: Final = GameFilter()

    def __init__(self, session: Session) -> None:
        self._session = session

    def known_accounts(self, account_ids: Collection[int]) -> frozenset[int]:
        """Those of the ids that belong to an account in the database."""
        return frozenset(self._session.scalars(select(PlayerAccount.id).where(PlayerAccount.id.in_(account_ids))))

    def overview(self, games: GameFilter = ALL_GAMES) -> StatsOverview:
        has_achievement = exists().where(Achievement.app_id == Game.app_id, Achievement.archived.is_(False))
        achievements = (
            select(func.count())
            .select_from(Achievement)
            .where(Achievement.archived.is_(False), self._game_condition(games, Achievement.app_id))
        )
        rare = achievements.where(Achievement.global_percent < RARE_BELOW)
        accounts = select(func.count()).select_from(PlayerAccount)
        groups = select(func.count()).select_from(AccountGroup)
        # One row per app type in the database; the totals of achievements, accounts and groups ride along in each row
        rows = self._session.execute(
            select(
                Game.app_type,
                func.count(),
                func.count().filter(has_achievement),
                achievements.scalar_subquery(),
                rare.scalar_subquery(),
                accounts.scalar_subquery(),
                groups.scalar_subquery(),
            )
            .where(self._game_condition(games, Game.app_id))
            .group_by(Game.app_type)
        ).all()

        by_app_type = dict.fromkeys(AppType, 0) | {app_type: count for app_type, count, *_ in rows}
        total = sum(by_app_type.values())
        with_achievements = sum(with_ach for _, _, with_ach, *_ in rows)
        if rows:
            _, _, _, achievement_count, rare_count, account_count, group_count = rows[0]
        else:
            # No (filtered) games at all; the subqueries had no row to ride along with
            achievement_count = rare_count = 0
            account_count = self._session.scalar(accounts) or 0
            group_count = self._session.scalar(groups) or 0
        return StatsOverview(
            games=GameCounts(
                total=total,
                with_achievements=with_achievements,
                without_achievements=total - with_achievements,
                by_app_type=by_app_type,
            ),
            achievements=AchievementCounts(total=achievement_count, rare=rare_count),
            accounts=account_count,
            groups=group_count,
        )

    def global_percentage_distribution(self, games: GameFilter = ALL_GAMES) -> PercentageHistogram:
        bin_index = percentage_bin(Achievement.global_percent.expression).label("bin")
        rows = self._session.execute(
            select(bin_index, func.count())
            .where(Achievement.archived.is_(False), self._game_condition(games, Achievement.app_id))
            .group_by(bin_index)
        ).all()
        return PercentageHistogram(bin_width=BIN_WIDTH, counts=bin_counts(rows))

    def game_summaries(self, language: Language, games: GameFilter = ALL_GAMES) -> list[GameSummary]:
        """Every game, also those without achievements, sorted by app_id.

        Names are in `language`; a missing translation falls back to English (decided in TODO.md, Analysen). Owners are
        public accounts only, as on the game page, and all of them, also when the games are filtered.
        """
        active = (Achievement.archived.is_(False), self._game_condition(games, Achievement.app_id))
        per_game = (
            select(Achievement.app_id, func.count().label("count"), func.avg(Achievement.global_percent).label("average"))
            .where(*active)
            .group_by(Achievement.app_id)
            .subquery("per_game")
        )
        owners = (
            select(OwnedGame.app_id, func.count().label("count"))
            .join(PlayerAccount, PlayerAccount.id == OwnedGame.account_id)
            .where(public_accounts())
            .group_by(OwnedGame.app_id)
            .subquery("owners")
        )
        rarest = self._extreme_achievement(active, Achievement.global_percent.asc(), "rarest")
        most_common = self._extreme_achievement(active, Achievement.global_percent.desc(), "most_common")
        app_id = Game.app_id.expression

        rows = self._session.execute(
            select(
                Game.app_id,
                game_name(app_id, language).label("name"),
                game_name(app_id, Language.ENGLISH).label("name_english"),
                Game.header_url,
                Game.app_type,
                func.coalesce(per_game.c.count, 0).label("achievements"),
                func.coalesce(owners.c.count, 0).label("owners"),
                per_game.c.average,
                rarest.c.api_name.label("rarest_api_name"),
                achievement_name(rarest.c.app_id, rarest.c.api_name, language).label("rarest_name"),
                rarest.c.global_percent.label("rarest_percent"),
                most_common.c.api_name.label("common_api_name"),
                achievement_name(most_common.c.app_id, most_common.c.api_name, language).label("common_name"),
                most_common.c.global_percent.label("common_percent"),
            )
            # Outer joins: the first three have no row for a game without achievements, owners none for a game no public account owns
            .outerjoin(per_game, per_game.c.app_id == Game.app_id)
            .outerjoin(rarest, rarest.c.app_id == Game.app_id)
            .outerjoin(most_common, most_common.c.app_id == Game.app_id)
            .outerjoin(owners, owners.c.app_id == Game.app_id)
            .where(self._game_condition(games, Game.app_id))
            .order_by(Game.app_id)
        ).all()
        return [
            GameSummary(
                app_id=row.app_id,
                name=row.name,
                name_english=row.name_english,
                header_url=row.header_url,
                app_type=row.app_type,
                achievements=row.achievements,
                owners=row.owners,
                percentages=None
                if row.average is None
                else GamePercentages(
                    average=row.average,
                    rarest=AchievementPercent(row.rarest_api_name, row.rarest_name, row.rarest_percent),
                    most_common=AchievementPercent(row.common_api_name, row.common_name, row.common_percent),
                ),
            )
            for row in rows
        ]

    @staticmethod
    def _extreme_achievement(active: tuple[ColumnElement[bool], ...], order: ColumnElement[float], name: str) -> Subquery:
        """Per game the first achievement in `order`; ties go to the smallest api_name (DISTINCT ON keeps the first row)."""
        return (
            select(Achievement.app_id, Achievement.api_name, Achievement.global_percent)
            .where(*active)
            .ext(distinct_on(Achievement.app_id))
            .order_by(Achievement.app_id, order, Achievement.api_name)
            .subquery(name)
        )

    @staticmethod
    def _game_condition(games: GameFilter, app_id: InstrumentedAttribute[int]) -> ColumnElement[bool]:
        """The one place that turns a GameFilter into SQL: `app_id` must belong to a game the filter covers."""
        if games.account_ids is None:
            return true()
        owned = select(OwnedGame.app_id).where(OwnedGame.account_id.in_(games.account_ids))
        return app_id.in_(owned)
