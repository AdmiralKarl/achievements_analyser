"""The game tasks of the account sync, run eagerly with apply() against fakes: what they count and return.

The workflow as a whole runs in test_sync_workflow.py, against a real worker.
"""

from datetime import timedelta
from typing import Any, Optional

import msgspec
import pytest
from celery import Celery

from achievements_analyser.account_dto import AccountSyncPlan, GameLink
from achievements_analyser.account_sync import AccountSyncService
from achievements_analyser.game_enums import Language
from achievements_analyser.game_import import GameImportService
from achievements_analyser.settings import RedisEnv
from achievements_analyser.sync_dto import GameOutcome, StartedSync, SyncCounter
from achievements_analyser.sync_enums import SyncStatus
from achievements_analyser.sync_queue import SyncQueueService
from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.tasks import FAILED, GameWork, WorkerDeps, game_work
from achievements_analyser.task_queue.worker import build_worker_celery
from tests import test_account_sync, test_game_import
from tests.fakes import FakeTransactions
from tests.task_queue.fake_steam import STEAM_ID, FakeSteam

SYNC_ID = 3
ACCOUNT_ID = test_account_sync.ACCOUNT_ID
# Nothing listens there; apply() needs no broker
REDIS_ENV = RedisEnv(host="127.0.0.1", port=1)


class RecordingSyncStore:
    def __init__(self, running: bool = True) -> None:
        self.running = running
        self.outcomes: list[GameOutcome] = []
        self.ended: list[tuple[SyncStatus, Optional[str]]] = []

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        return None

    def set_plan(self, sync_id: int, account_id: int, planned: int) -> None:
        pass

    def add_outcome(self, sync_id: int, outcome: GameOutcome) -> None:
        assert sync_id == SYNC_ID
        self.outcomes.append(outcome)

    def end(self, sync_id: int, status: SyncStatus, error: Optional[str]) -> bool:
        if not self.running:
            return False
        self.running = False
        self.ended.append((status, error))
        return True

    def enqueue_due(self, interval: timedelta) -> int:
        return 2

    def delete_ended_before(self, age: timedelta) -> int:
        return 0


def _app(steam: FakeSteam, sync_store: RecordingSyncStore, achievements: Optional[dict[int, frozenset[str]]] = None) -> Celery:
    account_store = test_account_sync.FakeStore(achievements=achievements)
    deps = WorkerDeps(
        game_import=GameImportService(steam, FakeTransactions(test_game_import.FakeStore()), (Language.ENGLISH,)),
        account_sync=AccountSyncService(
            steam, FakeTransactions(account_store), timedelta(days=7), timedelta(days=30), timedelta(days=30)
        ),
        sync_queue=SyncQueueService(FakeTransactions(sync_store), timedelta(hours=24), timedelta(days=90)),
    )
    return build_worker_celery(REDIS_ENV, deps)


def _import(app: Celery, app_id: int, ends_game: bool = True) -> Any:
    return app.tasks[names.IMPORT_GAME].apply(args=(SYNC_ID, app_id, ends_game)).get()


def _link(app: Celery, app_id: int, previous: Optional[str] = None, may_reimport: bool = True) -> Any:
    link = msgspec.to_builtins(GameLink(app_id, playtime_minutes=10, fetch_unlocks=True))
    return app.tasks[names.LINK_GAME].apply(args=(previous, SYNC_ID, ACCOUNT_ID, STEAM_ID, link, may_reimport)).get()


def test_import_counts_its_result() -> None:
    store = RecordingSyncStore()

    assert _import(_app(FakeSteam(), store), 10, ends_game=False) == "imported"
    assert store.outcomes == [GameOutcome(10, SyncCounter.IMPORTED, ends_game=False)]


def test_import_that_keeps_failing_counts_as_failed_after_the_last_attempt() -> None:
    steam, store = FakeSteam(failing={10}), RecordingSyncStore()

    assert _import(_app(steam, store), 10) == FAILED
    assert store.outcomes == [GameOutcome(10, SyncCounter.FAILED, ends_game=True, reason="SteamApiError: Steam answered 503")]
    assert len(steam.calls) == SteamTask.MAX_RETRIES + 1


def test_import_at_the_soft_time_limit_fails_without_retry() -> None:
    steam, store = FakeSteam(timing_out={10}), RecordingSyncStore()

    assert _import(_app(steam, store), 10) == FAILED
    assert store.outcomes == [GameOutcome(10, SyncCounter.FAILED, ends_game=True, reason=SteamTask.TIME_LIMIT_REASON)]
    assert steam.calls == [10]


@pytest.mark.parametrize("previous", ["skipped", FAILED])
def test_link_after_a_skipped_or_failed_import_only_ends_the_game(previous: str) -> None:
    steam, store = FakeSteam(), RecordingSyncStore()

    assert _link(_app(steam, store), 10, previous) == previous
    assert store.outcomes == [GameOutcome(10, None, ends_game=True)]
    assert steam.calls == []


def test_link_counts_unlocks_as_linked() -> None:
    store = RecordingSyncStore()
    app = _app(FakeSteam(unlocks={10: ("ACH_A",)}), store, achievements={10: frozenset({"ACH_A"})})

    assert _link(app, 10, previous="imported") == "unlocks_updated"
    assert store.outcomes == [GameOutcome(10, SyncCounter.LINKED, ends_game=True)]


def test_link_of_a_game_not_in_the_database_counts_as_skipped() -> None:
    store = RecordingSyncStore()

    assert _link(_app(FakeSteam(), store), 10) == "game_missing"
    assert store.outcomes == [GameOutcome(10, SyncCounter.SKIPPED, ends_game=True)]


def test_link_with_outdated_schema_after_the_new_import_fails() -> None:
    store = RecordingSyncStore()
    app = _app(FakeSteam(unlocks={10: ("ACH_NEW",)}), store, achievements={10: frozenset({"ACH_A"})})

    assert _link(app, 10, previous="imported", may_reimport=False) == "schema_outdated"
    assert store.outcomes == [
        GameOutcome(10, SyncCounter.FAILED, ends_game=True, reason=SyncQueueService.SCHEMA_OUTDATED_REASON)
    ]


def test_game_work_chains_import_and_link_of_the_same_game() -> None:
    plan = AccountSyncPlan(
        account_id=ACCOUNT_ID,
        external_id=STEAM_ID,
        games_hidden=False,
        games_to_import=(10,),
        games_to_update=(30, 20),
        games_to_link=(GameLink(10, 5, True), GameLink(40, 7, False)),
    )

    assert game_work(plan) == [
        GameWork(10, imports=True, link=GameLink(10, 5, True)),
        GameWork(20, imports=True, link=None),
        GameWork(30, imports=True, link=None),
        GameWork(40, imports=False, link=GameLink(40, 7, False)),
    ]


def test_only_the_first_fail_sync_ends_the_sync_and_starts_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    store = RecordingSyncStore()
    app = _app(FakeSteam(), store)
    started: list[object] = []
    monkeypatch.setattr(app.tasks[names.START_NEXT_SYNC], "delay", lambda: started.append(None))

    # Two game tasks of the same chord failed hard
    app.tasks[names.FAIL_SYNC].apply(args=(SYNC_ID,)).get()
    app.tasks[names.FAIL_SYNC].apply(args=(SYNC_ID,)).get()

    assert store.ended == [(SyncStatus.FAILED, "unknown error")]
    assert len(started) == 1


def test_enqueue_due_syncs_starts_the_queue_in_any_case(monkeypatch: pytest.MonkeyPatch) -> None:
    app = _app(FakeSteam(), RecordingSyncStore())
    started: list[object] = []
    monkeypatch.setattr(app.tasks[names.START_NEXT_SYNC], "delay", lambda: started.append(None))

    assert app.tasks[names.ENQUEUE_DUE_SYNCS].apply().get() == 2
    assert len(started) == 1
