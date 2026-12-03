"""Read-only statistics per player account, for the web layer (CONVENTIONS.md §4: reading without logic).

- Only games whose unlocks were fetched at least once count towards the figures (CONVENTIONS.md §12). How many
  games are left out, AccountGames says.
- Archived achievements count nowhere, as in StatsRepository: neither as achievement of a game nor as unlock.
- A private profile gets no figures (None), even if the database still holds data from when it was public.
  Its games and unlocks are not visible on the platform, so whatever is stored may be long outdated.
"""

from collections import defaultdict
from collections.abc import Sequence
from types import MappingProxyType
from typing import Final, Optional

from sqlalchemy import ColumnElement, Float, Integer, Subquery, and_, cast, exists, func, select, true
from sqlalchemy.orm import InstrumentedAttribute, Session, aliased

from achievements_analyser.account_stats_dto import (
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
from achievements_analyser.database.models import Achievement, Game, OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.percentage_bins import BIN_WIDTH, bin_counts, percentage_bin
from achievements_analyser.database.translated_names import achievement_name, game_name
from achievements_analyser.game_enums import AchievementsStatus, Language


class AccountStatsRepository:
    # An account without any (counted) game
    NO_GAMES: Final = AccountGames(
        total=0,
        with_achievements=0,
        without_achievements=0,
        by_status=MappingProxyType(dict.fromkeys(AchievementsStatus, 0)),
        counted=0,
        not_counted=0,
    )
    NO_PROGRESS: Final = AccountProgress(
        average_completion=None, started_games=0, average_completion_all=None, unlocked=0, achievements=0, perfect_games=0
    )

    def __init__(self, session: Session) -> None:
        self._session = session

    def summaries(self) -> list[AccountSummary]:
        """Every account, sorted by id."""
        return self._summaries(None)

    def accounts(self) -> list[AccountInfo]:
        """Every account without its figures, sorted by id."""
        return self._accounts(None)

    def account(self, account_id: int) -> Optional[AccountInfo]:
        """The account without its figures, which take far longer to compute. None if there is no such account."""
        found = self._accounts(account_id)
        return found[0] if found else None

    def summary(self, account_id: int) -> Optional[AccountSummary]:
        """None if there is no such account."""
        found = self._summaries(account_id)
        return found[0] if found else None

    def rarity(self, account_id: int, language: Language) -> Optional[AccountRarity]:
        """None for an account without any counted unlock. Does not check is_public; the caller does."""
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
            .subquery("unlocks")
        )
        average, last_unlocked_at = self._session.execute(
            select(func.avg(unlocks.c.global_percent), func.max(unlocks.c.unlocked_at))
        ).one()
        if average is None:
            return None

        lowest = select(func.min(unlocks.c.global_percent)).scalar_subquery()
        percent, ties, rarest = self._first_of(unlocks, unlocks.c.global_percent == lowest, language)
        last_unlock = None
        if last_unlocked_at is not None:
            # Of several unlocks at the same time, the rarest is named (LastUnlock)
            _, last_ties, latest = self._first_of(unlocks, unlocks.c.unlocked_at == last_unlocked_at, language)
            last_unlock = LastUnlock(unlocked_at=last_unlocked_at, count=last_ties, achievement=latest)
        return AccountRarity(
            average_percent=average,
            rarest=RarestUnlock(global_percent=percent, count=ties, achievement=rarest if ties == 1 else None),
            last_unlock=last_unlock,
        )

    def _first_of(self, unlocks: Subquery, condition: ColumnElement[bool], language: Language) -> tuple[float, int, UnlockedAchievementName]:
        """Of the unlocks matching `condition`, the rarest (ties by app id and api name), named in `language`.

        Returns its global percentage, how many unlocks match, and the unlock itself.
        """
        # count() over () is computed before LIMIT: the number of all matching unlocks
        first = (
            select(unlocks.c.app_id, unlocks.c.api_name, unlocks.c.icon_url, unlocks.c.global_percent, func.count().over().label("ties"))
            .where(condition)
            .order_by(unlocks.c.global_percent, unlocks.c.app_id, unlocks.c.api_name)
            .limit(1)
            .subquery("first")
        )
        app_id, api_name, icon_url, percent, ties, name, game = self._session.execute(
            select(
                first.c.app_id,
                first.c.api_name,
                first.c.icon_url,
                first.c.global_percent,
                first.c.ties,
                achievement_name(first.c.app_id, first.c.api_name, language),
                game_name(first.c.app_id, language),
            )
        ).one()
        return percent, ties, UnlockedAchievementName(app_id, api_name, name, game, icon_url)

    def games(self, account_id: int, language: Language) -> list[AccountGame]:
        """Every owned game of the account, sorted by app id. Does not check is_public; the caller does."""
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
                # Unlocks stored before a first successful fetch are not trusted either (CONVENTIONS.md §12)
                unlocked=unlocked if known else None,
                last_unlocked_at=last if known else None,
            )
            for app_id, name, name_english, header_url, playtime, status, count, known, unlocked, last in rows
        ]

    def global_percentage_distribution(self, account_id: int, *, started_only: bool) -> AccountPercentageHistogram:
        """The achievements of the account's counted games by global percentage, unlocked and open ones apart.

        started_only: only games with at least one unlock; this changes the open ones only. Does not check is_public;
        the caller does.
        """
        bin_index = percentage_bin(Achievement.global_percent.expression).label("bin")
        # One row per achievement; the unlock's columns are NULL if it is open
        query = (
            select(bin_index, func.count().label("achievements"), func.count(UnlockedAchievement.api_name).label("unlocked"))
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
            .where(OwnedGame.account_id == account_id, OwnedGame.achievements_fetched_at.is_not(None))
            .group_by(bin_index)
        )
        if started_only:
            unlock, achievement = aliased(UnlockedAchievement), aliased(Achievement)
            started = (
                select(unlock.app_id)
                .join(achievement, and_(achievement.app_id == unlock.app_id, achievement.api_name == unlock.api_name))
                .where(unlock.account_id == account_id, achievement.archived.is_(False))
            )
            query = query.where(OwnedGame.app_id.in_(started))
        rows = self._session.execute(query).all()
        return AccountPercentageHistogram(
            bin_width=BIN_WIDTH,
            unlocked=bin_counts((row.bin, row.unlocked) for row in rows),
            open=bin_counts((row.bin, row.achievements - row.unlocked) for row in rows),
        )

    def _accounts(self, account_id: Optional[int]) -> list[AccountInfo]:
        rows = self._session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.platform,
                PlayerAccount.external_id,
                PlayerAccount.name,
                PlayerAccount.display_name,
                PlayerAccount.avatar_url,
                PlayerAccount.is_public,
                self._hides_achievements(),
                PlayerAccount.last_fetched_at,
            )
            .where(self._account_condition(PlayerAccount.id, account_id))
            .order_by(PlayerAccount.id)
        ).all()
        return [AccountInfo(*row) for row in rows]

    @staticmethod
    def _hides_achievements() -> ColumnElement[bool]:
        """AccountInfo.hides_achievements. is_public only covers the profile page (Steam's communityvisibilitystate)."""
        games = (
            select(OwnedGame.app_id)
            .where(
                OwnedGame.account_id == PlayerAccount.id,
                exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False)),
            )
            .correlate(PlayerAccount)
        )
        shown = games.where(OwnedGame.achievements_status != AchievementsStatus.HIDDEN)
        return and_(PlayerAccount.is_public.is_(True), games.exists(), ~shown.exists())

    def _summaries(self, account_id: Optional[int]) -> list[AccountSummary]:
        accounts = self._accounts(account_id)
        if not any(account.is_public for account in accounts):
            return [AccountSummary(account, None, None) for account in accounts]

        games = self._games(account_id)
        progress = self._progress(account_id)
        return [
            AccountSummary(
                account,
                games.get(account.id, self.NO_GAMES),
                progress.get(account.id, self.NO_PROGRESS),
            )
            if account.is_public
            else AccountSummary(account, None, None)
            for account in accounts
        ]

    def _games(self, account_id: Optional[int]) -> dict[int, AccountGames]:
        has_achievements = exists().where(Achievement.app_id == OwnedGame.app_id, Achievement.archived.is_(False))
        owned = (
            select(
                OwnedGame.account_id,
                has_achievements.label("has_achievements"),
                OwnedGame.achievements_status.label("status"),
                OwnedGame.achievements_fetched_at.is_not(None).label("known"),
            )
            .where(self._account_condition(OwnedGame.account_id, account_id))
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

    def _progress(self, account_id: Optional[int]) -> dict[int, AccountProgress]:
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
            .where(OwnedGame.achievements_fetched_at.is_not(None), self._account_condition(OwnedGame.account_id, account_id))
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
    def _account_condition(column: InstrumentedAttribute[int], account_id: Optional[int]) -> ColumnElement[bool]:
        return true() if account_id is None else column == account_id
