"""The sync table as the queue of syncs: only one runs at a time, the tasks note their progress there."""

import logging
import math
from collections.abc import Mapping
from datetime import timedelta
from types import MappingProxyType
from typing import Final, Optional

from achievements_analyser.core.stores import SyncActiveError, SyncStore, Transactions
from achievements_analyser.core.sync_dto import GameOutcome, PlannedWork, StartedSync
from achievements_analyser.core.sync_enums import GameStep, SyncCounter, SyncStatus, SyncTrigger
from achievements_analyser.services.account_sync_service import LinkResult
from achievements_analyser.services.game_import_service import ImportResult

logger = logging.getLogger(__name__)


class SyncQueueService:
    # The admin page shows the error; a whole traceback does not belong there
    MAX_ERROR_LENGTH: Final = 500
    IMPORT_COUNTERS: Final[Mapping[ImportResult, SyncCounter]] = MappingProxyType({
        ImportResult.IMPORTED: SyncCounter.IMPORTED,
        ImportResult.UPDATED: SyncCounter.UPDATED,
        ImportResult.SKIPPED: SyncCounter.SKIPPED,
    })
    LINK_COUNTERS: Final[Mapping[LinkResult, SyncCounter]] = MappingProxyType({
        LinkResult.LINKED: SyncCounter.LINKED,
        LinkResult.UNLOCKS_UPDATED: SyncCounter.LINKED,
        LinkResult.ACHIEVEMENTS_HIDDEN: SyncCounter.HIDDEN,
        # Without an import before: the plan left out an app the import skipped recently
        LinkResult.GAME_MISSING: SyncCounter.SKIPPED,
    })
    # A link answers SCHEMA_OUTDATED once more after the game was imported again
    SCHEMA_OUTDATED_REASON: Final = "schema still outdated after a new import"

    def __init__(
        self,
        db: Transactions[SyncStore],
        interval: timedelta,
        history: timedelta,
        stalled_after: timedelta,
        percentages_interval: timedelta,
        percentages_delta: timedelta,
        percentages_history: timedelta,
    ) -> None:
        """`percentages_interval`: between two runs, `percentages_delta`: between two fetches of the same game,
        `percentages_history`: how long a run without failures is kept."""
        self._db = db
        self._interval = interval
        self._history = history
        self._stalled_after = stalled_after
        self._percentages_interval = percentages_interval
        self._percentages_delta = percentages_delta
        self._percentages_history = percentages_history

    def is_running(self, sync_id: int) -> bool:
        """Tasks of a sync that has ended (failed, aborted) stop at once, so the queue empties quickly."""
        with self._db() as store:
            return store.is_running(sync_id)

    def note_progress(self, sync_id: int) -> None:
        """For a task that ends without counting a game, so the sync does not look stalled."""
        with self._db() as store:
            store.note_progress(sync_id)

    def abort_stalled(self) -> int:
        """Abort the syncs that made no progress for too long, e.g. because a worker died."""
        minutes = int(self._stalled_after.total_seconds() // 60)
        with self._db() as store:
            aborted = store.abort_stalled(self._stalled_after, f"no progress for {minutes} minutes")
        if aborted:
            logger.warning("%d syncs aborted: no progress for %d minutes", aborted, minutes)
        return aborted

    def enqueue_due(self) -> int:
        """Queue every account whose last successful sync is older than the interval."""
        with self._db() as store:
            queued = store.enqueue_due(self._interval)
        if queued:
            logger.info("%d accounts queued for a sync", queued)
        return queued

    def enqueue_percentages(self) -> bool:
        """Queue a run that fetches percentages. False if no game is due, or one waits or runs already."""
        with self._db() as store:
            if not store.percentages_due(self._percentages_age, limit=1):
                return False
            try:
                store.add_percentages_sync(SyncTrigger.SCHEDULE, None)
            except SyncActiveError:
                return False
        return True

    @property
    def _percentages_age(self) -> timedelta:
        # One interval less than the delta: a game checked a few seconds into a run is due again in the run one
        # delta later, not in the one after it
        return self._percentages_delta - self._percentages_interval

    def delete_old(self) -> int:
        """Forget the syncs that ended longer ago than the history keeps them."""
        with self._db() as store:
            deleted = store.delete_ended_before(self._history)
            deleted += store.delete_flawless_percentages_before(self._percentages_history)
        logger.info("%d old syncs deleted", deleted)
        return deleted

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        """Take the next waiting sync that takes turns, if none runs. `celery_id` is the id its first task will get."""
        with self._db() as store:
            started = store.start_next(celery_id)
        if started is not None:
            logger.info("Sync %s started for %s", started.sync_id, started.external_id or started.kind)
        return started

    def start_game(self, sync_id: int, celery_id: str) -> Optional[int]:
        """Start a single-game sync and return its app_id; None if it ran or ended already under another task."""
        with self._db() as store:
            app_id = store.start_game(sync_id, celery_id)
        if app_id is not None:
            logger.info("Sync %s started for game %s", sync_id, app_id)
        return app_id

    def record_plan(self, sync_id: int, account_id: int, work: PlannedWork) -> None:
        with self._db() as store:
            store.set_plan(sync_id, account_id, work)

    def plan_all_games(self, sync_id: int) -> tuple[int, ...]:
        """The games to import: every one in the database now."""
        with self._db() as store:
            app_ids = store.stored_games()
            store.set_plan(sync_id, None, PlannedWork(games=len(app_ids), imports=len(app_ids), links=0))
        return app_ids

    def plan_percentages(self, sync_id: int) -> tuple[int, ...]:
        """The games of this run: an even share, so that every owned game gets its turn within the delta."""
        with self._db() as store:
            share = math.ceil(store.count_owned_games() * (self._percentages_interval / self._percentages_delta))
            app_ids = store.percentages_due(self._percentages_age, limit=share)
            store.set_plan(sync_id, None, PlannedWork(games=len(app_ids), imports=len(app_ids), links=0))
        return app_ids

    def record_reimport(self, sync_id: int) -> None:
        """A link found the stored game outdated and imports it once more."""
        with self._db() as store:
            store.add_reimport(sync_id)

    def record_import(self, sync_id: int, app_id: int, result: ImportResult, ends_game: bool) -> None:
        self._record(sync_id, GameOutcome(app_id, self.IMPORT_COUNTERS[result], ends_game, GameStep.IMPORT))

    def record_import_failure(self, sync_id: int, app_id: int, reason: str, ends_game: bool) -> None:
        self._record_failure(sync_id, app_id, reason, ends_game, GameStep.IMPORT)

    def record_link(self, sync_id: int, app_id: int, result: LinkResult) -> None:
        """The link is always the last task of a game."""
        if result is LinkResult.SCHEMA_OUTDATED:
            self.record_link_failure(sync_id, app_id, self.SCHEMA_OUTDATED_REASON)
        else:
            self._record(sync_id, GameOutcome(app_id, self.LINK_COUNTERS[result], ends_game=True, step=GameStep.LINK))

    def record_link_failure(self, sync_id: int, app_id: int, reason: str) -> None:
        self._record_failure(sync_id, app_id, reason, ends_game=True, step=GameStep.LINK)

    def record_link_dropped(self, sync_id: int, app_id: int) -> None:
        """The game ends without a counter of its own: its import counted it (skipped or failed)."""
        self._record(sync_id, GameOutcome(app_id, None, ends_game=True, step=GameStep.LINK_DROPPED))

    def finish(self, sync_id: int) -> bool:
        """Every game task has ended, the failed ones included. False if the sync had ended already (failed, aborted)."""
        with self._db() as store:
            ended = store.end(sync_id, SyncStatus.FINISHED, None)
        if ended:
            logger.info("Sync %s finished", sync_id)
        return ended

    def _record_failure(self, sync_id: int, app_id: int, reason: str, ends_game: bool, step: GameStep) -> None:
        self._record(sync_id, GameOutcome(app_id, SyncCounter.FAILED, ends_game, step, reason[: self.MAX_ERROR_LENGTH]))

    def _record(self, sync_id: int, outcome: GameOutcome) -> None:
        with self._db() as store:
            store.add_outcome(sync_id, outcome)

    def fail(self, sync_id: int, error: str) -> bool:
        """A step the sync depends on failed. False if the sync had ended already, e.g. by an earlier failure."""
        with self._db() as store:
            ended = store.end(sync_id, SyncStatus.FAILED, error[: self.MAX_ERROR_LENGTH])
        if ended:
            logger.warning("Sync %s failed: %s", sync_id, error)
        return ended
