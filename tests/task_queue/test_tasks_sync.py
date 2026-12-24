"""The game tasks of the account sync, run eagerly with apply() against fakes: what they count and return.

The workflow as a whole runs in test_tasks_sync_workflow.py, against a real worker.
"""

from datetime import timedelta
from typing import Any, Optional

import msgspec
import pytest
from celery import Celery

from achievements_analyser.core.account_dto import Privacy
from achievements_analyser.core.game_dto import SchemaState
from achievements_analyser.core.game_enums import Language
from achievements_analyser.core.sync_dto import GameOutcome, PlannedWork, StartedSync
from achievements_analyser.core.sync_enums import GameStep, SyncCounter, SyncStatus, SyncTrigger
from achievements_analyser.services.account_sync_service import (
    AccountSyncPlan,
    AccountSyncService,
    FetchedAccount,
    GameLink,
)
from achievements_analyser.services.game_import_service import GameImportService
from achievements_analyser.services.sync_queue_service import SyncQueueService
from achievements_analyser.settings import RedisEnv
from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.tasks import FAILED, SYNC_ENDED, GameWork, WorkerDeps, game_work, planned_work
from achievements_analyser.task_queue.time_limits import TaskTimeLimits
from achievements_analyser.task_queue.worker import build_worker_celery
from tests.fakes import FakeTransactions
from tests.services import test_account_sync_service, test_game_import_service
from tests.task_queue.fake_platform import STEAM_ID, FakePlatform, schema

SYNC_ID = 3
ACCOUNT_ID = test_account_sync_service.ACCOUNT_ID
# Nothing listens there; apply() needs no broker
REDIS_ENV = RedisEnv(host="127.0.0.1", port=1)


class RecordingSyncStore:
    def __init__(self, running: bool = True, game: Optional[int] = None) -> None:
        self.running = running
        # The app_id start_game returns; None: the row was started or ended by another task
        self.game = game
        self.game_starts: list[str] = []
        self.outcomes: list[GameOutcome] = []
        self.ended: list[tuple[SyncStatus, Optional[str]]] = []
        self.progress_notes = 0

    def start_next(self, celery_id: str) -> Optional[StartedSync]:
        return None

    def start_game(self, sync_id: int, celery_id: str) -> Optional[int]:
        self.game_starts.append(celery_id)
        return self.game

    def stored_games(self) -> tuple[int, ...]:
        return ()

    def count_owned_games(self) -> int:
        return 0

    def percentages_due(self, not_checked_for: timedelta, limit: int) -> tuple[int, ...]:
        return ()

    def add_percentages_sync(self, trigger: SyncTrigger, requested_by: Optional[int]) -> int:
        return 1

    def set_plan(self, sync_id: int, account_id: Optional[int], work: PlannedWork) -> None:
        pass

    def add_reimport(self, sync_id: int) -> None:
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

    def delete_flawless_percentages_before(self, age: timedelta) -> int:
        return 0

    def delete_ended_before(self, age: timedelta) -> int:
        return 0

    def is_running(self, sync_id: int) -> bool:
        return self.running

    def note_progress(self, sync_id: int) -> None:
        self.progress_notes += 1

    def abort_stalled(self, no_progress_for: timedelta, error: str) -> int:
        return 1


def _app(
    steam: FakePlatform,
    sync_store: RecordingSyncStore,
    achievements: Optional[dict[int, frozenset[str]]] = None,
    schema_state: Optional[SchemaState] = None,
) -> Celery:
    account_store = test_account_sync_service.FakeStore(achievements=achievements)
    deps = WorkerDeps(
        game_import=GameImportService(steam, FakeTransactions(test_game_import_service.FakeStore(schema_state)), (Language.ENGLISH,)),
        account_sync=AccountSyncService(
            steam, FakeTransactions(account_store), timedelta(days=7), timedelta(days=30), timedelta(days=30)
        ),
        sync_queue=SyncQueueService(
            FakeTransactions(sync_store), timedelta(hours=24), timedelta(days=90), TaskTimeLimits.stalled_after(),
            percentages_interval=timedelta(hours=1), percentages_delta=timedelta(hours=24),
            percentages_history=timedelta(days=7),
        ),
    )
    return build_worker_celery(REDIS_ENV, deps)


def _import(app: Celery, app_id: int, ends_game: bool = True) -> Any:
    return app.tasks[names.IMPORT_GAME].apply(args=(SYNC_ID, app_id, ends_game)).get()


def _link(app: Celery, app_id: int, previous: Optional[str] = None, may_reimport: bool = True) -> Any:
    link = msgspec.to_builtins(GameLink(app_id, playtime_minutes=10, fetch_unlocks=True))
    return app.tasks[names.LINK_GAME].apply(args=(previous, SYNC_ID, ACCOUNT_ID, STEAM_ID, link, may_reimport)).get()


def test_import_counts_its_result() -> None:
    store = RecordingSyncStore()

    assert _import(_app(FakePlatform(), store), 10, ends_game=False) == "imported"
    assert store.outcomes == [GameOutcome(10, SyncCounter.IMPORTED, ends_game=False, step=GameStep.IMPORT)]


def test_check_of_the_percentages_counts_as_updated() -> None:
    store = RecordingSyncStore()
    state = schema(10, Language.ENGLISH, ("ACH_A",))
    app = _app(
        FakePlatform(achievements={10: ("ACH_A",)}), store,
        schema_state=SchemaState(schema_version=state.schema_version, schema_hash=state.schema_hash),
    )

    assert app.tasks[names.CHECK_PERCENTAGES].apply(args=(SYNC_ID, 10)).get() == "updated"
    assert store.outcomes == [GameOutcome(10, SyncCounter.UPDATED, ends_game=True, step=GameStep.IMPORT)]


def test_check_of_the_percentages_that_keeps_failing_counts_as_failed() -> None:
    store = RecordingSyncStore()

    assert _app(FakePlatform(failing={10}), store).tasks[names.CHECK_PERCENTAGES].apply(args=(SYNC_ID, 10)).get() == FAILED
    [outcome] = store.outcomes
    assert (outcome.counter, outcome.ends_game) == (SyncCounter.FAILED, True)


def test_import_that_keeps_failing_counts_as_failed_after_the_last_attempt() -> None:
    steam, store = FakePlatform(failing={10}), RecordingSyncStore()

    assert _import(_app(steam, store), 10) == FAILED
    assert store.outcomes == [
        GameOutcome(10, SyncCounter.FAILED, ends_game=True, step=GameStep.IMPORT, reason="SteamApiError: Steam answered 503")
    ]
    assert len(steam.calls) == SteamTask.MAX_RETRIES + 1


def test_import_at_the_soft_time_limit_fails_without_retry() -> None:
    steam, store = FakePlatform(timing_out={10}), RecordingSyncStore()

    assert _import(_app(steam, store), 10) == FAILED
    assert store.outcomes == [GameOutcome(10, SyncCounter.FAILED, ends_game=True, step=GameStep.IMPORT, reason=SteamTask.TIME_LIMIT_REASON)]
    assert steam.calls == [10]


@pytest.mark.parametrize("previous", ["skipped", FAILED])
def test_link_after_a_skipped_or_failed_import_only_ends_the_game(previous: str) -> None:
    steam, store = FakePlatform(), RecordingSyncStore()

    assert _link(_app(steam, store), 10, previous) == previous
    assert store.outcomes == [GameOutcome(10, None, ends_game=True, step=GameStep.LINK_DROPPED)]
    assert steam.calls == []


def test_link_counts_unlocks_as_linked() -> None:
    store = RecordingSyncStore()
    app = _app(FakePlatform(unlocks={10: ("ACH_A",)}), store, achievements={10: frozenset({"ACH_A"})})

    assert _link(app, 10, previous="imported") == "unlocks_updated"
    assert store.outcomes == [GameOutcome(10, SyncCounter.LINKED, ends_game=True, step=GameStep.LINK)]


def test_link_of_a_game_not_in_the_database_counts_as_skipped() -> None:
    store = RecordingSyncStore()

    assert _link(_app(FakePlatform(), store), 10) == "game_missing"
    assert store.outcomes == [GameOutcome(10, SyncCounter.SKIPPED, ends_game=True, step=GameStep.LINK)]


def test_link_with_outdated_schema_after_the_new_import_fails() -> None:
    store = RecordingSyncStore()
    app = _app(FakePlatform(unlocks={10: ("ACH_NEW",)}), store, achievements={10: frozenset({"ACH_A"})})

    assert _link(app, 10, previous="imported", may_reimport=False) == "schema_outdated"
    assert store.outcomes == [
        GameOutcome(10, SyncCounter.FAILED, ends_game=True, step=GameStep.LINK, reason=SyncQueueService.SCHEMA_OUTDATED_REASON)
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


def test_planned_work_counts_games_imports_and_links() -> None:
    work = [
        GameWork(10, imports=True, link=GameLink(10, 5, True)),
        GameWork(20, imports=True, link=None),
        GameWork(40, imports=False, link=GameLink(40, 7, False)),
    ]

    assert planned_work(work) == PlannedWork(games=3, imports=2, links=2)


def _record_starts(app: Celery, monkeypatch: pytest.MonkeyPatch) -> list[object]:
    """What start_next_sync.delay() would have sent; there is no broker."""
    started: list[object] = []
    monkeypatch.setattr(app.tasks[names.START_NEXT_SYNC], "delay", lambda: started.append(None))
    return started


def test_only_the_first_fail_sync_ends_the_sync_and_starts_the_next(monkeypatch: pytest.MonkeyPatch) -> None:
    store = RecordingSyncStore()
    app = _app(FakePlatform(), store)
    started = _record_starts(app, monkeypatch)

    # Two game tasks of the same chord failed hard
    app.tasks[names.FAIL_SYNC].apply(args=(SYNC_ID,)).get()
    app.tasks[names.FAIL_SYNC].apply(args=(SYNC_ID,)).get()

    assert store.ended == [(SyncStatus.FAILED, "unknown error")]
    assert len(started) == 1


@pytest.mark.parametrize(("running", "starts"), [(True, 1), (False, 0)])
def test_finish_sync_starts_the_next_only_if_it_ended_the_sync(
    monkeypatch: pytest.MonkeyPatch, running: bool, starts: int
) -> None:
    store = RecordingSyncStore(running=running)
    app = _app(FakePlatform(), store)
    started = _record_starts(app, monkeypatch)

    app.tasks[names.FINISH_SYNC].apply(args=(SYNC_ID,)).get()

    assert store.ended == ([(SyncStatus.FINISHED, None)] if running else [])
    assert len(started) == starts


def test_tasks_of_an_ended_sync_do_nothing() -> None:
    steam, store = FakePlatform(), RecordingSyncStore(running=False)
    app = _app(steam, store)

    assert app.tasks[names.FETCH_ACCOUNT].apply(args=(SYNC_ID, STEAM_ID)).get() is None
    assert app.tasks[names.PLAN_SYNC].apply(args=({}, SYNC_ID, None)).get() is None
    assert app.tasks[names.PLAN_ALL_GAMES].apply(args=(SYNC_ID,)).get() is None
    assert _import(app, 10) == SYNC_ENDED
    assert _link(app, 10, previous="imported") == SYNC_ENDED
    assert (steam.calls, store.outcomes) == ([], [])


def test_fetch_account_notes_progress() -> None:
    store = RecordingSyncStore()

    app = _app(FakePlatform(), store)
    app.tasks[names.FETCH_ACCOUNT].apply(args=(SYNC_ID, STEAM_ID)).get()

    assert store.progress_notes == 1


def test_a_private_account_is_a_result_not_an_error() -> None:
    store = RecordingSyncStore()
    app = _app(FakePlatform(private_accounts={STEAM_ID}), store)

    fetched = app.tasks[names.FETCH_ACCOUNT].apply(args=(SYNC_ID, STEAM_ID)).get()

    assert msgspec.convert(fetched, FetchedAccount).privacy == Privacy(profile_public=False, game_details_public=False)
    assert store.ended == []


@pytest.mark.parametrize(("name", "result"), [(names.ENQUEUE_DUE_SYNCS, 2), (names.ABORT_STALLED_SYNCS, 1)])
def test_beat_tasks_start_the_queue_in_any_case(monkeypatch: pytest.MonkeyPatch, name: str, result: int) -> None:
    app = _app(FakePlatform(), RecordingSyncStore())
    started = _record_starts(app, monkeypatch)

    assert app.tasks[name].apply().get() == result
    assert len(started) == 1


def test_only_a_single_game_is_imported_in_full_with_an_unchanged_schema() -> None:
    fetched = schema(10, Language.ENGLISH, ())
    unchanged = SchemaState(fetched.schema_version, fetched.schema_hash)

    assert _import(_app(FakePlatform(), RecordingSyncStore(), schema_state=unchanged), 10) == "updated"
    assert _import_single_game(_app(FakePlatform(), RecordingSyncStore(game=10), schema_state=unchanged)) == "imported"


def _import_single_game(app: Celery) -> Any:
    return app.tasks[names.IMPORT_SINGLE_GAME].apply(args=(SYNC_ID,), task_id="celery-1").get()


def test_single_game_counts_its_import_and_finishes() -> None:
    store = RecordingSyncStore(game=10)

    assert _import_single_game(_app(FakePlatform(), store)) == "imported"
    assert store.outcomes == [GameOutcome(10, SyncCounter.IMPORTED, ends_game=True, step=GameStep.IMPORT)]
    assert store.ended == [(SyncStatus.FINISHED, None)]


def test_single_game_that_keeps_failing_counts_as_failed() -> None:
    steam, store = FakePlatform(failing={10}), RecordingSyncStore(game=10)

    assert _import_single_game(_app(steam, store)) == FAILED
    assert store.outcomes == [
        GameOutcome(10, SyncCounter.FAILED, ends_game=True, step=GameStep.IMPORT, reason="SteamApiError: Steam answered 503")
    ]
    assert store.ended == [(SyncStatus.FINISHED, None)]
    # Every attempt starts the row again, under the same task id
    assert store.game_starts == ["celery-1"] * (SteamTask.MAX_RETRIES + 1)


def test_single_game_started_by_another_task_does_nothing() -> None:
    steam, store = FakePlatform(), RecordingSyncStore(game=None)

    assert _import_single_game(_app(steam, store)) is None
    assert (steam.calls, store.outcomes, store.ended) == ([], [], [])
