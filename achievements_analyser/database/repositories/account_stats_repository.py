"""Read-only statistics per player account, for the web layer (docs/conventions.md §4: reading without logic).

- Only games whose unlocks were fetched at least once count towards the figures (docs/conventions.md §12).
- Archived achievements count nowhere: neither as achievement of a game nor as unlock.
- A private account gets no figures (None), even if the database still holds data from when it was public.
"""

from collections import defaultdict
from collections.abc import Collection, Sequence
from typing import Any, Final, Optional

from sqlalchemy import CTE, ColumnElement, Float, Integer, Row, Subquery, and_, cast, exists, func, select, true
from sqlalchemy.orm import InstrumentedAttribute, Session, aliased

from achievements_analyser.api_dto.account_stats_dto import (
    AccountGame,
    AccountGames,
    AccountInfo,
    AccountPercentageHistogram,
    AccountProgress,
    AccountRarity,
    AccountSummary,
    LastUnlock,
    RarestUnlock,
    UnlockedAchievementName,
)
from achievements_analyser.core.account_enums import AccountVisibility, AchievementsStatus
from achievements_analyser.core.game_enums import Language
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement, Game
from achievements_analyser.database.queries.account_visibility import visibility
from achievements_analyser.database.queries.percentage_bins import BIN_WIDTH, bin_counts, percentage_bin
from achievements_analyser.database.queries.translated_names import achievement_name, game_name


class AccountStatsRepository:
    # An account without any (counted) game
    NO_GAMES: Final = AccountGames(
        total=0,
        with_achievements=0,
        without_achievements=0,
        by_status=dict.fromkeys(AchievementsStatus, 0),
        counted=0,
        not_counted=0,
    )
    NO_PROGRESS: Final = AccountProgress(
        average_completion=None, started_games=0, average_completion_all=None, unlocked=0, achievements=0, perfect_games=0
    )

    def __init__(self, session: Session) -> None:
        self._session = session

    def summaries(self, account_ids: Optional[Collection[int]] = None, show_hidden: bool = False) -> list[AccountSummary]:
        """Every account, or those with these ids, sorted by id. `show_hidden`: figures for private accounts too."""
        accounts = self._accounts(account_ids, show_hidden)
        if not any(account.data_shown for account in accounts):
            return [AccountSummary(account, None, None) for account in accounts]

        games = self._games(account_ids)
        progress = self._progress(account_ids)
        return [
            AccountSummary(
                account,
                games.get(account.account_id, self.NO_GAMES),
                progress.get(account.account_id, self.NO_PROGRESS),
            )
            if account.data_shown
            else AccountSummary(account, None, None)
            for account in accounts
        ]

    def accounts(self, show_hidden: bool = False) -> list[AccountInfo]:
        """Every account without its figures, sorted by id."""
        return self._accounts(None, show_hidden)

    def account(self, account_id: int, show_hidden: bool = False) -> Optional[AccountInfo]:
        """The account without its figures, which take far longer to compute. None if there is no such account."""
        found = self._accounts([account_id], show_hidden)
        return found[0] if found else None

    def summary(self, account_id: int, show_hidden: bool = False) -> Optional[AccountSummary]:
        """None if there is no such account."""
        found = self.summaries([account_id], show_hidden)
        return found[0] if found else None

    def rarity(self, account_id: int, language: Language) -> Optional[AccountRarity]:
        """None for an account without any counted unlock.

        One statement, so all parts see the same state even while a sync stores new percentages.
        """
        unlocks = (
            select(Achievement.app_id, Achievement.api_name, Achievement.icon_url, Achievement.global_percent, UnlockedAchievement.unlocked_at)
            .select_from(UnlockedAchievement)
            .join(OwnedGame, and_(OwnedGame.account_id == UnlockedAchievement.account_id, OwnedGame.app_id == UnlockedAchievement.app_id))
            .join(Achievement, and_(Achievement.app_id == UnlockedAchievement.app_id, Achievement.api_name == UnlockedAchievement.api_name))
            .where(
                UnlockedAchievement.account_id == account_id,
                OwnedGame.achievements_fetched_at.is_not(None),
                Achievement.archived.is_(False),
            )
            .cte("unlocks")
        )
        lowest = select(func.min(unlocks.c.global_percent)).scalar_subquery()
        latest_at = select(func.max(unlocks.c.unlocked_at)).scalar_subquery()
        rarest = self._first_of(unlocks, unlocks.c.global_percent == lowest, "rarest")
        latest = self._first_of(unlocks, unlocks.c.unlocked_at == latest_at, "latest")
        # An aggregate without GROUP BY: always one row, the others joined to it
        average = select(func.avg(unlocks.c.global_percent).label("average")).subquery("average")
        row = self._session.execute(
            select(average.c.average, *self._named(rarest, "rarest", language), *self._named(latest, "latest", language))
            .select_from(average)
            .outerjoin(rarest, true())
            .outerjoin(latest, true())
        ).one()
        if row.average is None:
            return None
        rarest_unlock = self._unlock_name(row, "rarest")
        last_unlock = None
        if row.latest_ties is not None:
            # Of several unlocks at the same time, the rarest is named (LastUnlock)
            last_unlock = LastUnlock(unlocked_at=row.latest_unlocked_at, count=row.latest_ties, achievement=self._unlock_name(row, "latest"))
        return AccountRarity(
            average_percent=row.average,
            rarest=RarestUnlock(
                global_percent=row.rarest_global_percent, count=row.rarest_ties, achievement=rarest_unlock if row.rarest_ties == 1 else None
            ),
            last_unlock=last_unlock,
        )

    @staticmethod
    def _first_of(unlocks: CTE, condition: ColumnElement[bool], name: str) -> Subquery:
        """Of the unlocks matching `condition`, the rarest (ties by app id and api name), with how many match."""
        # count() over () is computed before LIMIT: the number of all matching unlocks
        return (
            select(unlocks, func.count().over().label("ties"))
            .where(condition)
            .order_by(unlocks.c.global_percent, unlocks.c.app_id, unlocks.c.api_name)
            .limit(1)
            .subquery(name)
        )

    @staticmethod
    def _named(first: Subquery, prefix: str, language: Language) -> list[ColumnElement[Any]]:
        """The columns of `first` with its names in `language`, each label starting with `prefix`."""
        return [
            *(column.label(f"{prefix}_{column.name}") for column in first.c),
            achievement_name(first.c.app_id, first.c.api_name, language).label(f"{prefix}_name"),
            game_name(first.c.app_id, language).label(f"{prefix}_game"),
        ]

    @staticmethod
    def _unlock_name(row: Row[Any], prefix: str) -> UnlockedAchievementName:
        def value(column: str) -> Any:
            return getattr(row, f"{prefix}_{column}")

        return UnlockedAchievementName(value("app_id"), value("api_name"), value("name"), value("game"), value("icon_url"))

    def games(self, account_id: int, language: Language) -> list[AccountGame]:
        """Every owned game of the account, sorted by app id."""
        achievements = (
            select(Achievement.app_id, func.count().label("count"))
            .where(Achievement.archived.is_(False))
            .group_by(Achievement.app_id)
            .subquery("achievements")
        )
        unlocks = (
            select(UnlockedAchievement.app_id, func.count().label("count"), func.max(UnlockedAchievement.unlocked_at).label("last"))
            .join(Achievement, and_(Achievement.app_id == UnlockedAchievement.app_id, Achievement.api_name == UnlockedAchievement.api_name))
            .where(UnlockedAchievement.account_id == account_id, Achievement.archived.is_(False))
            .group_by(UnlockedAchievement.app_id)
            .subquery("unlocks")
        )
        rows = self._session.execute(
            select(
                OwnedGame.app_id,
                game_name(OwnedGame.app_id.expression, language),
                game_name(OwnedGame.app_id.expression, Language.ENGLISH),
                Game.header_url,
                OwnedGame.playtime_minutes,
                OwnedGame.achievements_status,
                func.coalesce(achievements.c.count, 0),
                OwnedGame.achievements_fetched_at.is_not(None),
                func.coalesce(unlocks.c.count, 0),
                unlocks.c.last,
            )
            .join(Game, Game.app_id == OwnedGame.app_id)
            .outerjoin(achievements, achievements.c.app_id == OwnedGame.app_id)
            .outerjoin(unlocks, unlocks.c.app_id == OwnedGame.app_id)
            .where(OwnedGame.account_id == account_id)
            .order_by(OwnedGame.app_id)
        ).all()
        return [
            AccountGame(
                app_id=app_id,
                name=name,
                name_english=name_english,
                header_url=header_url,
                playtime_minutes=playtime,
                achievements_status=status,
                achievements=count,
                # Unlocks stored before a first successful fetch are not trusted either (docs/conventions.md §12)
                unlocked=unlocked if known else None,
                last_unlocked_at=last if known else None,
            )
            for app_id, name, name_english, header_url, playtime, status, count, known, unlocked, last in rows
        ]

    def global_percentage_distribution(self, account_id: int) -> AccountPercentageHistogram:
        """The achievements of the account's counted games by global percentage, unlocked and open ones apart; the open
        ones both in the started games and in all of them.
        """
        unlock, achievement = aliased(UnlockedAchievement), aliased(Achievement)
        started_games = (
            select(unlock.app_id)
            .join(achievement, and_(achievement.app_id == unlock.app_id, achievement.api_name == unlock.api_name))
            .where(unlock.account_id == account_id, achievement.archived.is_(False))
            .distinct()
            .subquery("started_games")
        )
        bin_index = percentage_bin(Achievement.global_percent.expression).label("bin")
        started = started_games.c.app_id.is_not(None).label("started")
        # One row per achievement; the unlock's columns are NULL if it is open
        rows = self._session.execute(
            select(bin_index, started, func.count().label("achievements"), func.count(UnlockedAchievement.api_name).label("unlocked"))
            .select_from(OwnedGame)
            .join(Achievement, and_(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False)))
            .outerjoin(
                UnlockedAchievement,
                and_(
                    UnlockedAchievement.account_id == OwnedGame.account_id,
                    UnlockedAchievement.app_id == Achievement.app_id,
                    UnlockedAchievement.api_name == Achievement.api_name,
                ),
            )
            .outerjoin(started_games, started_games.c.app_id == OwnedGame.app_id)
            .where(OwnedGame.account_id == account_id, OwnedGame.achievements_fetched_at.is_not(None))
            .group_by(bin_index, started)
        ).all()
        return AccountPercentageHistogram(
            bin_width=BIN_WIDTH,
            unlocked=bin_counts((row.bin, row.unlocked) for row in rows),
            open_started=bin_counts((row.bin, row.achievements - row.unlocked) for row in rows if row.started),
            open_all=bin_counts((row.bin, row.achievements - row.unlocked) for row in rows),
        )

    def _accounts(self, account_ids: Optional[Collection[int]], show_hidden: bool) -> list[AccountInfo]:
        rows = self._session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.platform,
                PlayerAccount.external_id,
                PlayerAccount.name,
                PlayerAccount.display_name,
                PlayerAccount.avatar_url,
                visibility(),
                PlayerAccount.last_fetched_at,
            )
            .where(self._account_condition(PlayerAccount.id, account_ids))
            .order_by(PlayerAccount.id)
        ).all()
        return [
            AccountInfo(
                account_id, platform, external_id, name, display_name, avatar_url, AccountVisibility(shown),
                show_hidden or shown == AccountVisibility.PUBLIC, fetched_at,
            )
            for account_id, platform, external_id, name, display_name, avatar_url, shown, fetched_at in rows
        ]

    def _games(self, account_ids: Optional[Collection[int]]) -> dict[int, AccountGames]:
        has_achievements = exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False))
        owned = (
            select(
                OwnedGame.account_id,
                has_achievements.label("has_achievements"),
                OwnedGame.achievements_status.label("status"),
                OwnedGame.achievements_fetched_at.is_not(None).label("known"),
            )
            .where(self._account_condition(OwnedGame.account_id, account_ids))
            .subquery("owned")
        )
        # A few rows per account, one per combination; summed up below
        rows = self._session.execute(
            select(owned.c.account_id, owned.c.has_achievements, owned.c.status, owned.c.known, func.count()).group_by(
                owned.c.account_id, owned.c.has_achievements, owned.c.status, owned.c.known
            )
        ).all()
        by_account: defaultdict[int, list[tuple[bool, AchievementsStatus, bool, int]]] = defaultdict(list)
        for account, has_achievements, status, known, count in rows:
            by_account[account].append((has_achievements, status, known, count))
        return {account: self._game_counts(groups) for account, groups in by_account.items()}

    @staticmethod
    def _game_counts(rows: Sequence[tuple[bool, AchievementsStatus, bool, int]]) -> AccountGames:
        total = sum(count for *_, count in rows)
        with_achievements = [(status, known, count) for has_achievements, status, known, count in rows if has_achievements]
        by_status = dict.fromkeys(AchievementsStatus, 0)
        for status, _, count in with_achievements:
            by_status[status] += count
        counted = sum(count for _, known, count in with_achievements if known)
        with_count = sum(count for *_, count in with_achievements)
        return AccountGames(
            total=total,
            with_achievements=with_count,
            without_achievements=total - with_count,
            by_status=by_status,
            counted=counted,
            not_counted=with_count - counted,
        )

    def _progress(self, account_ids: Optional[Collection[int]]) -> dict[int, AccountProgress]:
        # One row per counted game with achievements: its not archived achievements and how many of them are unlocked
        per_game = (
            select(
                OwnedGame.account_id,
                func.count().label("achievements"),
                func.count(UnlockedAchievement.api_name).label("unlocked"),
            )
            .select_from(OwnedGame)
            .join(Achievement, and_(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False)))
            .outerjoin(
                UnlockedAchievement,
                and_(
                    UnlockedAchievement.account_id == OwnedGame.account_id,
                    UnlockedAchievement.app_id == Achievement.app_id,
                    UnlockedAchievement.api_name == Achievement.api_name,
                ),
            )
            .where(OwnedGame.achievements_fetched_at.is_not(None), self._account_condition(OwnedGame.account_id, account_ids))
            .group_by(OwnedGame.account_id, OwnedGame.app_id)
            .subquery("per_game")
        )
        started = per_game.c.unlocked > 0
        # A float numerator: integer division would round every share down to 0
        completion = cast(per_game.c.unlocked, Float) * 100 / per_game.c.achievements
        rows = self._session.execute(
            select(
                per_game.c.account_id,
                func.avg(completion).filter(started),
                func.count().filter(started),
                func.avg(completion),
                # sum() of a count is numeric in PostgreSQL, which would arrive as Decimal
                cast(func.sum(per_game.c.unlocked), Integer),
                cast(func.sum(per_game.c.achievements), Integer),
                func.count().filter(per_game.c.unlocked == per_game.c.achievements),
            ).group_by(per_game.c.account_id)
        ).all()
        return {
            account: AccountProgress(
                average_completion=average,
                started_games=started_games,
                average_completion_all=average_all,
                unlocked=unlocked,
                achievements=achievements,
                perfect_games=perfect,
            )
            for account, average, started_games, average_all, unlocked, achievements, perfect in rows
        }

    @staticmethod
    def _account_condition(column: InstrumentedAttribute[int], account_ids: Optional[Collection[int]]) -> ColumnElement[bool]:
        return true() if account_ids is None else column.in_(account_ids)
