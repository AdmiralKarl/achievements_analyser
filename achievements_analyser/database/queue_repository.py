"""Reading for the queue area: syncs, accounts and games as the queue sees them."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import timedelta
from typing import Any, Final, Optional

from sqlalchemy import ColumnElement, Row, Select, String, and_, case, cast, func, or_, select, union
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from achievements_analyser.database.account_visibility import shows_games, visibility
from achievements_analyser.database.models import (
    Achievement,
    Game,
    OwnedGame,
    PlayerAccount,
    SkippedApp,
    UnlockedAchievement,
)
from achievements_analyser.database.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.translated_names import game_name
from achievements_analyser.database.user_models import WebUser
from achievements_analyser.dto.queue import (
    ActiveSyncs,
    EndedSyncCounts,
    FailedGame,
    GameProblem,
    HiddenData,
    QueueGame,
    QueueGamePage,
    QueueGameQuery,
    QueuePlayer,
    QueueSync,
    SyncAccount,
)
from achievements_analyser.game_enums import Language, SkipReason
from achievements_analyser.sync_enums import SyncKind, SyncStatus

# The sync, the username, the account's name and visibility, the game's name
type SyncQuery = Select[SyncRun, str, str, str, str]


class QueueRepository:
    LAST_DAY: Final = timedelta(hours=24)

    def __init__(self, db_session: Session) -> None:
        self._db_session = db_session

    def last_day(self) -> EndedSyncCounts:
        failed = SyncRun.status.in_((SyncStatus.FAILED, SyncStatus.ABORTED))
        with_failed_games = and_(SyncRun.status == SyncStatus.FINISHED, SyncRun.failed > 0)
        row = self._db_session.execute(
            select(
                func.count(),
                func.count().filter(with_failed_games),
                func.count().filter(failed),
            ).where(SyncRun.finished_at > func.now() - self.LAST_DAY)
        ).one()
        return EndedSyncCounts(ended=row[0], with_failed_games=row[1], failed=row[2])

    def active_syncs(self, language: Language) -> ActiveSyncs:
        running = self._syncs(
            self._select(language).where(SyncRun.status == SyncStatus.RUNNING).order_by(SyncRun.started_at, SyncRun.id),
            language,
        )
        waiting = self._syncs(
            self._select(language)
            .where(SyncRun.status == SyncStatus.WAITING)
            # Single games go to their own queue at once; account syncs as start_next takes them
            .order_by(SyncRun.kind == SyncKind.ACCOUNT, SyncRun.trigger, SyncRun.created_at, SyncRun.id),
            language,
        )
        return ActiveSyncs(running=running, waiting=waiting)

    def ended_syncs(self, language: Language) -> list[QueueSync]:
        ended = [status for status in SyncStatus if status.has_ended]
        query = self._select(language).where(SyncRun.status.in_(ended)).order_by(SyncRun.finished_at.desc(), SyncRun.id.desc())
        return self._syncs(query, language)

    def players(self, interval: timedelta) -> list[QueuePlayer]:
        """Every account, by name. `interval`: the schedule's, as SyncRepository.enqueue_due takes it."""
        games = (
            select(func.count()).where(OwnedGame.account_id == PlayerAccount.id).correlate(PlayerAccount).scalar_subquery()
        )
        last_finished = (
            select(func.max(SyncRun.finished_at))
            .where(SyncRun.account_id == PlayerAccount.id, SyncRun.status == SyncStatus.FINISHED)
            .correlate(PlayerAccount)
            .scalar_subquery()
        )
        rows = self._db_session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.name,
                PlayerAccount.external_id,
                visibility(),
                games,
                PlayerAccount.last_fetched_at,
                last_finished,
            ).order_by(func.lower(PlayerAccount.name), PlayerAccount.id)
        ).all()
        return [
            QueuePlayer(
                account_id=account_id,
                name=name,
                external_id=external_id,
                visibility=account_visibility,
                games=game_count,
                last_fetched_at=fetched_at,
                next_sync_at=None if finished_at is None else finished_at + interval,
            )
            for account_id, name, external_id, account_visibility, game_count, fetched_at, finished_at in rows
        ]

    def hidden_data(self) -> list[HiddenData]:
        """Accounts that hide their games now, with how much is stored of them from before; the longest hidden first."""
        unlocks = (
            select(func.count())
            .where(UnlockedAchievement.account_id == PlayerAccount.id)
            .correlate(PlayerAccount)
            .scalar_subquery()
        )
        rows = self._db_session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.name,
                visibility(),
                PlayerAccount.hidden_since,
                func.count(OwnedGame.app_id),
                unlocks,
                PlayerAccount.visibility_checked_at,
            )
            .join(OwnedGame, OwnedGame.account_id == PlayerAccount.id)
            .where(~shows_games())
            .group_by(PlayerAccount.id)
            .order_by(PlayerAccount.hidden_since.asc().nulls_last(), func.lower(PlayerAccount.name), PlayerAccount.id)
        ).all()
        return [
            HiddenData(
                account_id=account_id,
                name=name,
                visibility=account_visibility,
                hidden_since=hidden_since,
                games=games,
                unlocks=unlock_count,
                visibility_checked_at=checked_at,
            )
            for account_id, name, account_visibility, hidden_since, games, unlock_count, checked_at in rows
        ]

    def games(self, language: Language, query: QueueGameQuery) -> QueueGamePage:
        """Stored games, skipped apps and games that failed in a sync; the longest unfetched first."""
        games = self._game_rows(language).subquery()
        has_problem = or_(games.c.failed, games.c.skip_reason.is_not(None))
        all_games, with_problems = self._db_session.execute(
            select(func.count(), func.count().filter(has_problem)).select_from(games)
        ).one()
        hits = select(games)
        if query.problems_only:
            hits = hits.where(has_problem)
        if query.text is not None:
            hits = hits.where(
                or_(
                    func.strpos(func.lower(games.c.name), query.text.lower()) > 0,
                    cast(games.c.app_id, String) == query.text,
                )
            )
        total = self._db_session.scalar(select(func.count()).select_from(hits.subquery())) or 0
        rows = self._db_session.execute(
            hits.order_by(games.c.fetched_at.asc().nulls_first(), games.c.app_id)
            .limit(query.page_size)
            .offset((query.page - 1) * query.page_size)
        ).all()
        return QueueGamePage(
            items=[self._game(row) for row in rows],
            total=total,
            page=query.page,
            page_size=query.page_size,
            all_games=all_games,
            with_problems=with_problems,
        )

    @staticmethod
    def _game_rows(language: Language) -> Select[*tuple[Any, ...]]:
        failed_at = func.coalesce(SyncRun.finished_at, func.now())
        # The last failure of each app
        failures = (
            select(SyncFailedGame.app_id, SyncFailedGame.reason, failed_at.label("failed_at"))
            .join(SyncRun, SyncRun.id == SyncFailedGame.sync_id)
            .ext(distinct_on(SyncFailedGame.app_id))
            .order_by(SyncFailedGame.app_id, failed_at.desc())
            .subquery()
        )
        apps = union(select(Game.app_id), select(SkippedApp.app_id), select(SyncFailedGame.app_id)).subquery()
        achievements = (
            select(func.count())
            .where(Achievement.app_id == apps.c.app_id, Achievement.archived.is_(False))
            .correlate(apps)
            .scalar_subquery()
        )
        # GREATEST skips NULL: a skipped app was checked, a stored game fetched
        fetched_at = func.greatest(Game.last_fetched_at, SkippedApp.checked_at)
        failed = and_(failures.c.failed_at.is_not(None), or_(fetched_at.is_(None), failures.c.failed_at > fetched_at))
        return (
            select(
                apps.c.app_id,
                game_name(apps.c.app_id, language).label("name"),
                case((Game.app_id.is_not(None), achievements), else_=SkippedApp.achievement_count).label("achievements"),
                fetched_at.label("fetched_at"),
                failed.label("failed"),
                failures.c.reason.label("failure"),
                SkippedApp.reason.label("skip_reason"),
                SkippedApp.detail.label("skip_detail"),
            )
            .select_from(apps)
            .outerjoin(Game, Game.app_id == apps.c.app_id)
            .outerjoin(SkippedApp, SkippedApp.app_id == apps.c.app_id)
            .outerjoin(failures, failures.c.app_id == apps.c.app_id)
        )

    @staticmethod
    def _game(row: Row[Any]) -> QueueGame:
        problem = None
        if row.failed:
            problem = GameProblem(kind="failed", reason=row.failure)
        elif row.skip_reason is not None:
            problem = GameProblem(kind="skipped", reason=SkipReason(row.skip_reason).value, detail=row.skip_detail)
        return QueueGame(
            app_id=row.app_id, name=row.name, achievements=row.achievements, fetched_at=row.fetched_at, problem=problem
        )

    @staticmethod
    def _select(language: Language) -> SyncQuery:
        return (
            select(
                SyncRun,
                WebUser.username,
                PlayerAccount.name,
                visibility().label("visibility"),
                game_name(SyncRun.app_id.expression, language).label("game_name"),
            )
            .outerjoin(WebUser, WebUser.id == SyncRun.requested_by)
            .outerjoin(PlayerAccount, PlayerAccount.id == SyncRun.account_id)
        )

    def _syncs(self, query: SyncQuery, language: Language) -> list[QueueSync]:
        rows = self._db_session.execute(query).all()
        failed_games = self._failed_games([row.SyncRun.id for row in rows if row.SyncRun.failed], language)
        return [
            self._sync(row.SyncRun, row.username, row.name, row.visibility, row.game_name, failed_games[row.SyncRun.id])
            for row in rows
        ]

    @staticmethod
    def _sync(
        sync: SyncRun,
        username: Optional[str],
        account_name: Optional[str],
        account_visibility: Optional[str],
        name_of_game: Optional[str],
        failed_games: list[FailedGame],
    ) -> QueueSync:
        account = None
        if sync.account_id is not None and account_name is not None and account_visibility is not None:
            account = SyncAccount(account_id=sync.account_id, name=account_name, visibility=account_visibility)
        return QueueSync(
            sync_id=sync.id,
            kind=sync.kind.value,
            status=sync.status.value,
            trigger=sync.trigger.value,
            requested_by=username,
            account=account,
            external_id=sync.external_id,
            new_account_name=sync.new_account_name,
            app_id=sync.app_id,
            game_name=name_of_game,
            created_at=sync.created_at,
            started_at=sync.started_at,
            finished_at=sync.finished_at,
            planned=sync.planned,
            done=sync.done,
            imported=sync.imported,
            updated=sync.updated,
            linked=sync.linked,
            skipped=sync.skipped,
            hidden=sync.hidden,
            failed=sync.failed,
            error=sync.error,
            failed_games=failed_games,
        )

    def _failed_games(self, sync_ids: Sequence[int], language: Language) -> defaultdict[int, list[FailedGame]]:
        found: defaultdict[int, list[FailedGame]] = defaultdict(list)
        if not sync_ids:
            return found
        name: ColumnElement[str] = game_name(SyncFailedGame.app_id.expression, language)
        rows = self._db_session.execute(
            select(SyncFailedGame.sync_id, SyncFailedGame.app_id, name, SyncFailedGame.reason)
            .where(SyncFailedGame.sync_id.in_(sync_ids))
            .order_by(SyncFailedGame.sync_id, SyncFailedGame.app_id)
        ).all()
        for sync_id, app_id, game, reason in rows:
            found[sync_id].append(FailedGame(app_id=app_id, name=game, reason=reason))
        return found
