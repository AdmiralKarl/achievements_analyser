"""The sync table as the queue of account syncs: only one runs at a time, the tasks note their progress there."""

import logging
from typing import Final, Optional

from achievements_analyser.stores import SyncStore, Transactions
from achievements_analyser.sync_dto import GameOutcome, StartedSync
from achievements_analyser.sync_enums import SyncStatus

logger = logging.getLogger(__name__)


class SyncQueueService:
    # The admin page shows the error; a whole traceback does not belong there
    MAX_ERROR_LENGTH: Final = 500

    def __init__(self, db: Transactions[SyncStore]) -> None:
        self._db = db

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        """Take the next waiting account sync, if none runs. `celery_id` is the id its first task will get."""
        with self._db() as store:
            started = store.start_next(celery_id)
        if started is not None:
            logger.info("Sync %s started for %s", started.sync_id, started.external_id)
        return started

    def record_plan(self, sync_id: int, account_id: int, planned: int) -> None:
        with self._db() as store:
            store.set_plan(sync_id, account_id, planned)

    def record_game(self, sync_id: int, outcome: GameOutcome) -> None:
        with self._db() as store:
            store.add_outcome(sync_id, outcome)

    def finish(self, sync_id: int) -> None:
        """Every game task has ended, the failed ones included."""
        with self._db() as store:
            ended = store.end(sync_id, SyncStatus.FINISHED, None)
        if ended:
            logger.info("Sync %s finished", sync_id)
        else:
            logger.warning("Sync %s finished, but it had already ended", sync_id)

    def fail(self, sync_id: int, error: str) -> None:
        """A step the sync depends on failed. Does nothing if the sync ended already."""
        with self._db() as store:
            ended = store.end(sync_id, SyncStatus.FAILED, error[: self.MAX_ERROR_LENGTH])
        if ended:
            logger.warning("Sync %s failed: %s", sync_id, error)
