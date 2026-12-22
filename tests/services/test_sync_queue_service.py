"""SyncQueueService with a fake store (no Docker needed)."""

from datetime import timedelta
from typing import Optional

import pytest

from achievements_analyser.core.sync_dto import GameOutcome, PlannedWork, StartedSync
from achievements_analyser.core.sync_enums import GameStep, SyncCounter, SyncStatus
from achievements_analyser.services.sync_queue_service import SyncQueueService
from tests.fakes import FakeTransactions


class FakeSyncStore:
    def __init__(self, running: bool = True) -> None:
        self.running = running
        self.ended: list[tuple[int, SyncStatus, Optional[str]]] = []
        self.abort_error: Optional[str] = None
        self.plans: list[tuple[int, Optional[int], PlannedWork]] = []

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        return StartedSync(1, "76561198000000001", None)

    def start_game(self, sync_id: int, celery_id: str) -> Optional[int]:
        return None

    def stored_games(self) -> tuple[int, ...]:
        return (10, 20)

    def set_plan(self, sync_id: int, account_id: Optional[int], work: PlannedWork) -> None:
        self.plans.append((sync_id, account_id, work))

    def add_reimport(self, sync_id: int) -> None:
        pass

    def add_outcome(self, sync_id: int, outcome: GameOutcome) -> None:
        pass

    def end(self, sync_id: int, status: SyncStatus, error: Optional[str]) -> bool:
        if not self.running:
            return False
        self.ended.append((sync_id, status, error))
        return True

    def enqueue_due(self, interval: timedelta) -> int:
        return 2

    def delete_ended_before(self, age: timedelta) -> int:
        return 0

    def is_running(self, sync_id: int) -> bool:
        return self.running

    def note_progress(self, sync_id: int) -> None:
        pass

    def abort_stalled(self, no_progress_for: timedelta, error: str) -> int:
        self.abort_error = error
        return 1


def _service(store: FakeSyncStore) -> SyncQueueService:
    return SyncQueueService(
        FakeTransactions(store), interval=timedelta(hours=24), history=timedelta(days=90), stalled_after=timedelta(minutes=27)
    )


def test_fail_shortens_the_error() -> None:
    store = FakeSyncStore()

    assert _service(store).fail(1, "x" * 1000)
    assert store.ended == [(1, SyncStatus.FAILED, "x" * SyncQueueService.MAX_ERROR_LENGTH)]


def test_finish_of_an_ended_sync_changes_nothing() -> None:
    store = FakeSyncStore(running=False)

    assert not _service(store).finish(1)
    assert store.ended == []


@pytest.mark.parametrize(
    ("counter", "reason"), [(SyncCounter.FAILED, None), (SyncCounter.LINKED, "why"), (None, "why")]
)
def test_only_a_failed_game_has_a_reason(counter: Optional[SyncCounter], reason: Optional[str]) -> None:
    with pytest.raises(ValueError, match="reason"):
        GameOutcome(10, counter, ends_game=True, step=GameStep.LINK, reason=reason)


def test_fail_of_an_ended_sync_changes_nothing() -> None:
    store = FakeSyncStore(running=False)

    assert not _service(store).fail(1, "error")
    assert store.ended == []


def test_abort_stalled_names_the_limit() -> None:
    store = FakeSyncStore()

    assert _service(store).abort_stalled() == 1
    assert store.abort_error == "no progress for 27 minutes"


def test_plan_all_games_plans_one_import_per_stored_game() -> None:
    store = FakeSyncStore()

    assert _service(store).plan_all_games(1) == (10, 20)
    assert store.plans == [(1, None, PlannedWork(games=2, imports=2, links=0))]
