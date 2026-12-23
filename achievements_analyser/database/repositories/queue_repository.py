"""Reading for the queue area: syncs, accounts and games as the queue sees them."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import timedelta
from typing import Any, Final, Optional

from sqlalchemy import ColumnElement, Date, Row, Select, String, and_, case, cast, exists, func, or_, select, union
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session, aliased

from achievements_analyser.api_dto.queue_dto import (
    AccountTies,
    ActiveSyncs,
    EndedSyncCounts,
    FailedGame,
    GameProblem,
    HiddenData,
    HiddenDataOverview,
    OrphanGame,
    QueueGame,
    QueueGamePage,
    QueueGameQuery,
    QueuePlayer,
    QueueSync,
    SyncAccount,
    TiedGroup,
)
from achievements_analyser.core.account_enums import AccountVisibility
from achievements_analyser.core.game_enums import Language, SkipReason
from achievements_analyser.core.sync_enums import ProblemKind, SyncKind, SyncStatus
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Achievement, Game, SkippedAppRow
from achievements_analyser.database.models.group_models import AccountGroup, AccountGroupMember
from achievements_analyser.database.models.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.models.user_models import WebUser, WebUserLinkedAccount
from achievements_analyser.database.queries.account_visibility import shows_games, visibility
from achievements_analyser.database.queries.translated_names import game_name

# The sync, the username, the account's name and visibility, the game's name
type SyncQuery = Select[SyncRun, str, str, str, str]


class QueueRepository:
    LAST_DAY: Final = timedelta(hours=24)

    def __init__(self, session: Session) -> None:
        self._session = session

    def last_day(self) -> EndedSyncCounts:
        failed = SyncRun.status.in_((SyncStatus.FAILED, SyncStatus.ABORTED))
        with_failed_games = and_(SyncRun.status == SyncStatus.FINISHED, SyncRun.failed > 0)
        row = self._session.execute(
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
        takes_turns = SyncRun.kind.in_([kind for kind in SyncKind if kind.takes_turns])
        waiting = self._syncs(
            self._select(language)
            .where(SyncRun.status == SyncStatus.WAITING)
            # Single games go to their own queue at once; the others as start_next takes them
            .order_by(takes_turns, SyncRun.trigger, SyncRun.created_at, SyncRun.id),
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
        rows = self._session.execute(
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
                visibility=AccountVisibility(account_visibility),
                games=game_count,
                last_fetched_at=fetched_at,
                next_sync_at=None if finished_at is None else finished_at + interval,
            )
            for account_id, name, external_id, account_visibility, game_count, fetched_at, finished_at in rows
        ]

    def account_ties(self, account_id: int) -> Optional[AccountTies]:
        """None if the account does not exist."""
        name = self._session.scalar(select(PlayerAccount.name).where(PlayerAccount.id == account_id))
        if name is None:
            return None
        games = select(func.count()).where(OwnedGame.account_id == account_id).scalar_subquery()
        unlocks = select(func.count()).where(UnlockedAchievement.account_id == account_id).scalar_subquery()
        game_count, unlock_count = self._session.execute(select(games, unlocks)).one()
        members = (
            select(func.count())
            .where(AccountGroupMember.group_id == AccountGroup.id)
            .correlate(AccountGroup)
            .scalar_subquery()
        )
        groups = self._session.execute(
            select(AccountGroup.id, AccountGroup.name, members)
            .join(AccountGroupMember, AccountGroupMember.group_id == AccountGroup.id)
            .where(AccountGroupMember.account_id == account_id)
            .order_by(func.lower(AccountGroup.name), AccountGroup.id)
        ).all()
        linked_by = self._session.scalars(
            select(WebUser.username)
            .join(WebUserLinkedAccount, WebUserLinkedAccount.web_user_id == WebUser.id)
            .where(WebUserLinkedAccount.account_id == account_id)
            .order_by(func.lower(WebUser.username))
        ).all()
        return AccountTies(
            account_id=account_id,
            name=name,
            games=game_count,
            unlocks=unlock_count,
            groups=[TiedGroup(group_id=group_id, name=group, members=count) for group_id, group, count in groups],
            linked_by=list(linked_by),
        )

    def hidden_data(self, language: Language, with_owners: bool) -> HiddenDataOverview:
        """Accounts that hide their games now but have games stored from before, and the orphans: stored games that no
        account showing its games owns. `with_owners`: which of these accounts own each orphan.
        """
        shown_owner = aliased(OwnedGame)
        orphan = ~exists().where(
            shown_owner.app_id == Game.app_id, shown_owner.account_id == PlayerAccount.id, shows_games()
        )
        # An orphan has no other owners
        hidden_owners = select(func.count()).where(OwnedGame.app_id == Game.app_id).scalar_subquery()
        rows = self._session.execute(
            select(
                Game.app_id,
                game_name(Game.app_id.expression, language),
                game_name(Game.app_id.expression, Language.ENGLISH),
                Game.header_url,
                self._achievement_count(Game.app_id.expression),
                Game.last_fetched_at,
                hidden_owners,
            )
            .where(orphan)
            .order_by(Game.app_id)
        ).all()
        owner_ids: Optional[dict[int, list[int]]] = None
        if with_owners:
            owner_ids = {}
            for app_id, account_id in self._session.execute(
                select(OwnedGame.app_id, OwnedGame.account_id)
                .join(Game, Game.app_id == OwnedGame.app_id)
                .where(orphan)
                .order_by(OwnedGame.account_id)
            ):
                owner_ids.setdefault(app_id, []).append(account_id)
        orphans = [
            OrphanGame(
                app_id=app_id,
                name=name,
                name_english=name_english,
                header_url=header_url,
                achievements=achievements,
                fetched_at=fetched_at,
                hidden_owners=owners,
                hidden_owner_ids=None if owner_ids is None else owner_ids.get(app_id, []),
            )
            for app_id, name, name_english, header_url, achievements, fetched_at, owners in rows
        ]
        return HiddenDataOverview(accounts=self._hidden_accounts(), orphans=orphans)

    def _hidden_accounts(self) -> list[HiddenData]:
        """The longest hidden first."""
        unlocks = (
            select(func.count())
            .where(UnlockedAchievement.account_id == PlayerAccount.id)
            .correlate(PlayerAccount)
            .scalar_subquery()
        )
        stores_games = exists().where(OwnedGame.account_id == PlayerAccount.id)
        rows = self._session.execute(
            select(
                PlayerAccount.id,
                PlayerAccount.name,
                visibility(),
                PlayerAccount.hidden_since,
                unlocks,
                PlayerAccount.visibility_checked_at,
            )
            .where(~shows_games(), stores_games)
            .order_by(PlayerAccount.hidden_since.asc().nulls_last(), func.lower(PlayerAccount.name), PlayerAccount.id)
        ).all()
        return [
            HiddenData(
                account_id=account_id,
                name=name,
                visibility=AccountVisibility(account_visibility),
                hidden_since=hidden_since,
                unlocks=unlock_count,
                visibility_checked_at=checked_at,
            )
            for account_id, name, account_visibility, hidden_since, unlock_count, checked_at in rows
        ]

    @staticmethod
    def _achievement_count(app_id: ColumnElement[Any]) -> ColumnElement[int]:
        """Not archived"""
        return (
            select(func.count())
            .where(Achievement.app_id == app_id, Achievement.archived.is_(False))
            .scalar_subquery()
        )

    def games(self, language: Language, query: QueueGameQuery) -> QueueGamePage:
        """Stored games, skipped apps and games that failed in a sync; the longest unfetched first."""
        games = self._game_rows(language).subquery()
        has_problem = or_(games.c.failed, games.c.skip_reason.is_not(None))
        has_achievements = and_(games.c.stored, games.c.achievements > 0)
        misses_dates = and_(games.c.stored, games.c.entered_dates < games.c.achievements)
        has_doubtful_dates = games.c.doubtful_dates > 0
        counts = self._session.execute(
            select(
                func.count().label("all_games"),
                func.count().filter(has_problem).label("with_problems"),
                func.count().filter(has_achievements).label("with_achievements"),
                func.count().filter(misses_dates).label("with_missing_dates"),
                func.count().filter(has_doubtful_dates).label("with_doubtful_dates"),
            ).select_from(games)
        ).one()
        hits = select(games)
        if query.problems_only:
            hits = hits.where(has_problem)
        if query.achievements_only:
            hits = hits.where(has_achievements)
        if query.missing_dates_only:
            hits = hits.where(misses_dates)
        if query.doubtful_dates_only:
            hits = hits.where(has_doubtful_dates)
        if query.text is not None:
            hits = hits.where(
                or_(
                    func.strpos(func.lower(games.c.name), query.text.lower()) > 0,
                    cast(games.c.app_id, String) == query.text,
                )
            )
        total = self._session.scalar(select(func.count()).select_from(hits.subquery())) or 0
        rows = self._session.execute(
            hits.order_by(games.c.fetched_at.asc().nulls_first(), games.c.app_id)
            .limit(query.page_size)
            .offset((query.page - 1) * query.page_size)
        ).all()
        return QueueGamePage(
            items=[self._game(row) for row in rows],
            total=total,
            page=query.page,
            page_size=query.page_size,
            all_games=counts.all_games,
            with_problems=counts.with_problems,
            with_achievements=counts.with_achievements,
            with_missing_dates=counts.with_missing_dates,
            with_doubtful_dates=counts.with_doubtful_dates,
        )

    @staticmethod
    def _game_rows(language: Language) -> Select[*tuple[Any, ...]]:
        failed_at = func.coalesce(SyncRun.finished_at, func.now())
        # A later fetch of the percentages settles only a failed one, not a failed import
        settled = and_(SyncRun.kind == SyncKind.PERCENTAGES, func.coalesce(Game.percentages_checked_at > failed_at, False))
        # The last failure of each app
        failures = (
            select(SyncFailedGame.app_id, SyncFailedGame.reason, failed_at.label("failed_at"))
            .join(SyncRun, SyncRun.id == SyncFailedGame.sync_id)
            .outerjoin(Game, Game.app_id == SyncFailedGame.app_id)
            .where(~settled)
            .ext(distinct_on(SyncFailedGame.app_id))
            .order_by(SyncFailedGame.app_id, failed_at.desc())
            .subquery()
        )
        apps = union(select(Game.app_id), select(SkippedAppRow.app_id), select(SyncFailedGame.app_id)).subquery()
        achievements = (
            select(func.count())
            .where(Achievement.app_id == apps.c.app_id, Achievement.archived.is_(False))
            .correlate(apps)
            .scalar_subquery()
        )
        dates = QueueRepository._entered_dates().subquery()
        # GREATEST skips NULL: a skipped app was checked, a stored game fetched
        fetched_at = func.greatest(Game.last_fetched_at, SkippedAppRow.checked_at)
        failed = and_(failures.c.failed_at.is_not(None), or_(fetched_at.is_(None), failures.c.failed_at > fetched_at))
        return (
            select(
                apps.c.app_id,
                Game.app_id.is_not(None).label("stored"),
                game_name(apps.c.app_id, language).label("name"),
                case((Game.app_id.is_not(None), achievements), else_=SkippedAppRow.achievement_count).label("achievements"),
                case((Game.app_id.is_not(None), func.coalesce(dates.c.entered, 0))).label("entered_dates"),
                case((Game.app_id.is_not(None), func.coalesce(dates.c.doubtful, 0))).label("doubtful_dates"),
                fetched_at.label("fetched_at"),
                failed.label("failed"),
                failures.c.reason.label("failure"),
                SkippedAppRow.reason.label("skip_reason"),
                SkippedAppRow.detail.label("skip_detail"),
            )
            .select_from(apps)
            .outerjoin(Game, Game.app_id == apps.c.app_id)
            .outerjoin(SkippedAppRow, SkippedAppRow.app_id == apps.c.app_id)
            .outerjoin(failures, failures.c.app_id == apps.c.app_id)
            .outerjoin(dates, dates.c.app_id == apps.c.app_id)
        )

    @staticmethod
    def _entered_dates() -> Select[int, int, int]:
        """Per game: the entered available-since dates of its achievements, and those after the first unlock"""
        first_unlocks = (
            select(
                UnlockedAchievement.app_id,
                UnlockedAchievement.api_name,
                func.min(UnlockedAchievement.unlocked_at).label("unlocked_at"),
            )
            .group_by(UnlockedAchievement.app_id, UnlockedAchievement.api_name)
            .subquery()
        )
        # The entered dates are days in UTC
        first_unlock = cast(func.timezone("UTC", first_unlocks.c.unlocked_at), Date)
        entered = AchievementAvailableSince
        return (
            select(
                entered.app_id,
                func.count().label("entered"),
                func.count().filter(first_unlock < AchievementUpdate.available_since).label("doubtful"),
            )
            .select_from(entered)
            .join(AchievementUpdate, AchievementUpdate.id == entered.update_id)
            .join(Achievement, and_(Achievement.app_id == entered.app_id, Achievement.api_name == entered.api_name))
            .outerjoin(
                first_unlocks, and_(first_unlocks.c.app_id == entered.app_id, first_unlocks.c.api_name == entered.api_name)
            )
            .where(Achievement.archived.is_(False))
            .group_by(entered.app_id)
        )

    @staticmethod
    def _game(row: Row[Any]) -> QueueGame:
        problem = None
        if row.failed:
            problem = GameProblem(kind=ProblemKind.FAILED, reason=row.failure)
        elif row.skip_reason is not None:
            problem = GameProblem(kind=ProblemKind.SKIPPED, reason=SkipReason(row.skip_reason).value, detail=row.skip_detail)
        return QueueGame(
            app_id=row.app_id,
            name=row.name,
            achievements=row.achievements,
            entered_dates=row.entered_dates,
            doubtful_dates=row.doubtful_dates,
            fetched_at=row.fetched_at,
            problem=problem,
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
        rows = self._session.execute(query).all()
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
            account = SyncAccount(account_id=sync.account_id, name=account_name, visibility=AccountVisibility(account_visibility))
        return QueueSync(
            sync_id=sync.id,
            kind=sync.kind,
            status=sync.status,
            trigger=sync.trigger,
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
            planned_imports=sync.planned_imports,
            imports_done=sync.imports_done,
            planned_links=sync.planned_links,
            links_done=sync.links_done,
            error=sync.error,
            failed_games=failed_games,
        )

    def _failed_games(self, sync_ids: Sequence[int], language: Language) -> defaultdict[int, list[FailedGame]]:
        found: defaultdict[int, list[FailedGame]] = defaultdict(list)
        if not sync_ids:
            return found
        name: ColumnElement[str] = game_name(SyncFailedGame.app_id.expression, language)
        rows = self._session.execute(
            select(SyncFailedGame.sync_id, SyncFailedGame.app_id, name, SyncFailedGame.reason)
            .where(SyncFailedGame.sync_id.in_(sync_ids))
            .order_by(SyncFailedGame.sync_id, SyncFailedGame.app_id)
        ).all()
        for sync_id, app_id, game, reason in rows:
            found[sync_id].append(FailedGame(app_id=app_id, name=game, reason=reason))
        return found
