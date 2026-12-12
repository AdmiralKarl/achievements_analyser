"""Reading for the queue area: syncs, accounts and games as the queue sees them."""

from datetime import timedelta
from typing import Final

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from achievements_analyser.database.sync_models import SyncRun
from achievements_analyser.dto.queue import EndedSyncCounts
from achievements_analyser.sync_enums import SyncStatus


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
