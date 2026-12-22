"""Database access for the sync table: the queue of syncs, single games and their counters."""

from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Any, Final, Optional

from sqlalchemy import ColumnElement, and_, cast, delete, exists, func, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.stores import ChangedMeanwhileError, SyncActiveError
from achievements_analyser.core.sync_dto import GameOutcome, KnownAccount, PlannedWork, StartedSync, SyncTarget
from achievements_analyser.core.sync_enums import GameStep, SyncCounter, SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount
from achievements_analyser.database.models.game_models import Game, SkippedAppRow
from achievements_analyser.database.models.sync_models import SyncFailedGame, SyncRun


class SyncRepository:
    """SyncStore and QueueAdminStore over SQLAlchemy. Committing is up to the caller."""

    # What the end of a step adds to the step counters
    STEP_COUNTS: Final[Mapping[GameStep, tuple[str, int]]] = MappingProxyType({
        GameStep.IMPORT: ("imports_done", 1),
        GameStep.LINK: ("links_done", 1),
        GameStep.LINK_DROPPED: ("planned_links", -1),
    })

    def __init__(self, session: Session) -> None:
        self._session = session

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        takes_turns = SyncRun.kind.in_([kind for kind in SyncKind if kind.takes_turns])
        running = select(SyncRun.id).where(takes_turns, SyncRun.status == SyncStatus.RUNNING)
        if self._session.scalar(running.limit(1)) is not None:
            return None
        row = self._session.execute(
            select(SyncRun.id, SyncRun.kind, SyncRun.external_id, SyncRun.new_account_name)
            .where(takes_turns, SyncRun.status == SyncStatus.WAITING)
            # PostgreSQL sorts an enum in the order of its values: manual before schedule
            .order_by(SyncRun.trigger, SyncRun.created_at, SyncRun.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).one_or_none()
        if row is None:
            return None
        try:
            with self._session.begin_nested():
                self._session.execute(
                    update(SyncRun)
                    .where(SyncRun.id == row.id)
                    .values(
                        status=SyncStatus.RUNNING, started_at=func.now(), last_progress_at=func.now(), celery_id=celery_id
                    )
                )
        except IntegrityError:
            # Another worker started a sync since the check above (ix_sync_run_one_running)
            return None
        return StartedSync(
            sync_id=row.id, kind=row.kind, external_id=row.external_id, new_account_name=row.new_account_name
        )

    def start_game(self, sync_id: int, celery_id: str) -> Optional[int]:
        return self._session.scalar(
            update(SyncRun)
            .where(
                SyncRun.id == sync_id,
                SyncRun.kind == SyncKind.GAME,
                or_(
                    SyncRun.status == SyncStatus.WAITING,
                    and_(SyncRun.status == SyncStatus.RUNNING, SyncRun.celery_id == celery_id),
                ),
            )
            .values(
                status=SyncStatus.RUNNING,
                # A retry keeps the first start
                started_at=func.coalesce(SyncRun.started_at, func.now()),
                last_progress_at=func.now(),
                planned=1,
                planned_imports=1,
                celery_id=celery_id,
            )
            .returning(SyncRun.app_id)
        )

    def stored_games(self) -> tuple[int, ...]:
        return tuple(self._session.scalars(select(Game.app_id).order_by(Game.app_id)))

    def count_owned_games(self) -> int:
        return self._session.scalars(select(func.count()).select_from(Game).where(self._is_owned())).one()

    def percentages_due(self, not_checked_for: timedelta, limit: int) -> tuple[int, ...]:
        checked_at = Game.percentages_checked_at
        return tuple(
            self._session.scalars(
                select(Game.app_id)
                .where(self._is_owned(), or_(checked_at.is_(None), checked_at < func.now() - not_checked_for))
                .order_by(checked_at.nulls_first(), Game.app_id)
                .limit(limit)
            )
        )

    @staticmethod
    def _is_owned() -> ColumnElement[bool]:
        return exists().where(OwnedGame.app_id == Game.app_id)

    def set_plan(self, sync_id: int, account_id: Optional[int], work: PlannedWork) -> None:
        self._session.execute(
            update(SyncRun)
            .where(SyncRun.id == sync_id)
            .values(
                account_id=account_id,
                planned=work.games,
                planned_imports=work.imports,
                planned_links=work.links,
                last_progress_at=func.now(),
            )
        )

    def add_reimport(self, sync_id: int) -> None:
        self._session.execute(
            update(SyncRun)
            .where(SyncRun.id == sync_id)
            .values(planned_imports=SyncRun.planned_imports + 1, last_progress_at=func.now())
        )

    def add_outcome(self, sync_id: int, outcome: GameOutcome) -> None:
        # Added in the UPDATE itself, not read and written back: game tasks of the same sync end at the same time
        values: dict[str, Any] = {"done": SyncRun.done + int(outcome.ends_game), "last_progress_at": func.now()}
        if outcome.counter is not None:
            name = outcome.counter.value
            values[name] = SyncRun.__table__.c[name] + 1
        step_column, step_change = self.STEP_COUNTS[outcome.step]
        values[step_column] = SyncRun.__table__.c[step_column] + step_change
        self._session.execute(update(SyncRun).where(SyncRun.id == sync_id).values(values))
        if outcome.counter is SyncCounter.FAILED:
            failed = insert(SyncFailedGame).values(sync_id=sync_id, app_id=outcome.app_id, reason=outcome.reason)
            self._session.execute(
                failed.on_conflict_do_update(
                    index_elements=[SyncFailedGame.sync_id, SyncFailedGame.app_id], set_={SyncFailedGame.reason: failed.excluded.reason}
                )
            )

    def is_running(self, sync_id: int) -> bool:
        status = self._session.scalar(select(SyncRun.status).where(SyncRun.id == sync_id))
        return status is SyncStatus.RUNNING

    def note_progress(self, sync_id: int) -> None:
        self._session.execute(
            update(SyncRun)
            .where(SyncRun.id == sync_id, SyncRun.status == SyncStatus.RUNNING)
            .values(last_progress_at=func.now())
        )

    def abort_stalled(self, no_progress_for: timedelta, error: str) -> int:
        aborted = self._session.scalars(
            update(SyncRun)
            .where(
                SyncRun.status == SyncStatus.RUNNING,
                # Only a sync that ran before migration 0015 has none
                func.coalesce(SyncRun.last_progress_at, SyncRun.started_at) < func.now() - no_progress_for,
            )
            .values(status=SyncStatus.ABORTED, finished_at=func.now(), error=error)
            .returning(SyncRun.id)
        )
        return len(aborted.all())

    def end(self, sync_id: int, status: SyncStatus, error: Optional[str]) -> bool:
        ended = self._session.scalar(
            update(SyncRun)
            .where(SyncRun.id == sync_id, SyncRun.status == SyncStatus.RUNNING)
            .values(status=status, finished_at=func.now(), error=error)
            .returning(SyncRun.id)
        )
        return ended is not None

    def cancel(self, sync_id: int) -> bool:
        """Cancel a waiting or running sync; False if it has ended already. Its tasks stop at their next is_running."""
        cancelled = self._session.scalar(
            update(SyncRun)
            .where(SyncRun.id == sync_id, SyncRun.status.in_([status for status in SyncStatus if not status.has_ended]))
            .values(status=SyncStatus.CANCELLED, finished_at=func.now())
            .returning(SyncRun.id)
        )
        return cancelled is not None

    def enqueue_due(self, interval: timedelta) -> int:
        recently_synced = exists().where(
            SyncRun.account_id == PlayerAccount.id,
            SyncRun.status == SyncStatus.FINISHED,
            SyncRun.finished_at > func.now() - interval,
        )
        # Cast: in a SELECT, PostgreSQL would take a parameter for text, which does not go into an enum column
        due = select(
            cast(literal(SyncKind.ACCOUNT), SyncRun.kind.type),
            PlayerAccount.id,
            PlayerAccount.external_id,
            cast(literal(SyncStatus.WAITING), SyncRun.status.type),
            cast(literal(SyncTrigger.SCHEDULE), SyncRun.trigger.type),
        ).where(~recently_synced)
        inserted = self._session.scalars(
            insert(SyncRun)
            .from_select(["kind", "account_id", "external_id", "status", "trigger"], due)
            # An account that waits or runs already (ix_sync_run_one_active_per_account, the only index a new row
            # can collide with)
            .on_conflict_do_nothing()
            .returning(SyncRun.id)
        )
        return len(inserted.all())

    def find_account(self, external_id: str) -> Optional[KnownAccount]:
        row = self._session.execute(
            select(PlayerAccount.id, PlayerAccount.name).where(
                PlayerAccount.platform == Platform.STEAM, PlayerAccount.external_id == external_id
            )
        ).one_or_none()
        return None if row is None else KnownAccount(account_id=row.id, name=row.name)

    def account_external_id(self, account_id: int) -> Optional[str]:
        return self._session.scalar(select(PlayerAccount.external_id).where(PlayerAccount.id == account_id))

    def delete_account(self, account_id: int) -> bool:
        # The lock waits for a sync row being added for the account and keeps new ones out until the commit
        external_id = self._session.scalar(
            select(PlayerAccount.external_id).where(PlayerAccount.id == account_id).with_for_update()
        )
        if external_id is None:
            return False
        active = exists().where(
            SyncRun.external_id == external_id, SyncRun.status.in_([status for status in SyncStatus if not status.has_ended])
        )
        if self._session.scalar(select(active)):
            raise SyncActiveError(f"A sync of {external_id} waits or runs")
        # Owned games, unlocks, group members and links go with it; syncs keep their row without the account
        self._session.execute(delete(PlayerAccount).where(PlayerAccount.id == account_id))
        return True

    def add_account_sync(
        self, external_id: str, account_id: Optional[int], new_account_name: Optional[str], requested_by: int
    ) -> int:
        sync_id = self._session.scalar(
            insert(SyncRun)
            .values(
                kind=SyncKind.ACCOUNT,
                external_id=external_id,
                account_id=account_id,
                new_account_name=new_account_name,
                status=SyncStatus.WAITING,
                trigger=SyncTrigger.MANUAL,
                requested_by=requested_by,
            )
            # ix_sync_run_one_active_per_account, the only index a new row can collide with
            .on_conflict_do_nothing()
            .returning(SyncRun.id)
        )
        if sync_id is None:
            raise SyncActiveError(f"A sync of {external_id} waits or runs already")
        return sync_id

    def sync_target(self, sync_id: int) -> Optional[SyncTarget]:
        row = self._session.execute(
            select(
                SyncRun.kind, SyncRun.status, SyncRun.external_id, SyncRun.account_id, SyncRun.new_account_name,
                SyncRun.app_id,
            ).where(SyncRun.id == sync_id)
        ).one_or_none()
        return None if row is None else SyncTarget(*row)

    def knows_app(self, app_id: int) -> bool:
        known = or_(
            exists().where(Game.app_id == app_id),
            exists().where(SkippedAppRow.app_id == app_id),
            exists().where(SyncFailedGame.app_id == app_id),
        )
        return self._session.scalar(select(known)) is True

    def delete_unowned_games(self) -> int:
        # Checked by the database at this moment, not by a list shown before; owned_game is RESTRICT anyway
        try:
            deleted = self._session.scalars(
                delete(Game).where(~self._is_owned()).returning(Game.app_id)
            ).all()
        except IntegrityError as error:
            # A sync gave one of them an owner meanwhile; the caller's transaction is rolled back
            raise ChangedMeanwhileError("A sync stored an owner of a game being deleted") from error
        return len(deleted)

    def add_game_sync(self, app_id: int, requested_by: int) -> int:
        # No index guards it, unlike accounts: two clicks at the same moment may both pass, which only costs a call
        active = select(SyncRun.id).where(
            SyncRun.kind == SyncKind.GAME,
            SyncRun.app_id == app_id,
            SyncRun.status.in_([status for status in SyncStatus if not status.has_ended]),
        )
        if self._session.scalar(active.limit(1)) is not None:
            raise SyncActiveError(f"A sync of app {app_id} waits or runs already")
        sync = SyncRun(
            kind=SyncKind.GAME, app_id=app_id, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL,
            requested_by=requested_by,
        )
        self._session.add(sync)
        self._session.flush()
        return sync.id

    def add_all_games_sync(self, requested_by: int) -> int:
        return self._add_sync_without_target(SyncKind.ALL_GAMES, SyncTrigger.MANUAL, requested_by)

    def add_percentages_sync(self, trigger: SyncTrigger, requested_by: Optional[int]) -> int:
        return self._add_sync_without_target(SyncKind.PERCENTAGES, trigger, requested_by)

    def _add_sync_without_target(self, kind: SyncKind, trigger: SyncTrigger, requested_by: Optional[int]) -> int:
        sync_id = self._session.scalar(
            insert(SyncRun)
            .values(kind=kind, status=SyncStatus.WAITING, trigger=trigger, requested_by=requested_by)
            # ix_sync_run_one_active_all_games, the only index a new row can collide with
            .on_conflict_do_nothing()
            .returning(SyncRun.id)
        )
        if sync_id is None:
            raise SyncActiveError(f"A sync of the kind {kind} waits or runs already")
        return sync_id

    def count_games(self) -> int:
        return self._session.scalars(select(func.count()).select_from(Game)).one()

    def fail_waiting(self, sync_id: int, error: str) -> None:
        self._session.execute(
            update(SyncRun)
            .where(SyncRun.id == sync_id, SyncRun.status == SyncStatus.WAITING)
            .values(status=SyncStatus.FAILED, finished_at=func.now(), error=error)
        )

    def delete_flawless_percentages_before(self, age: timedelta) -> int:
        deleted = self._session.scalars(
            delete(SyncRun)
            .where(
                SyncRun.kind == SyncKind.PERCENTAGES,
                SyncRun.status.in_((SyncStatus.FINISHED, SyncStatus.CANCELLED)),
                SyncRun.failed == 0,
                SyncRun.finished_at < func.now() - age,
            )
            .returning(SyncRun.id)
        )
        return len(deleted.all())

    def delete_ended_before(self, age: timedelta) -> int:
        deleted = self._session.scalars(
            delete(SyncRun)
            .where(SyncRun.status.in_([status for status in SyncStatus if status.has_ended]), SyncRun.finished_at < func.now() - age)
            .returning(SyncRun.id)
        )
        return len(deleted.all())
