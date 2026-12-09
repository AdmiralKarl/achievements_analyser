"""The account sync as a whole: a real worker (thread, solo pool) against Redis and PostgreSQL in test containers.

Steam is a fake. The data is committed, because the worker uses its own connections; each test empties the tables.
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Optional

import pytest
from celery import Celery
from celery.contrib.testing.worker import start_worker
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from achievements_analyser.account_dto import OwnedGameEntry
from achievements_analyser.account_sync import AccountSyncService
from achievements_analyser.database.account_repository import AccountRepository
from achievements_analyser.database.game_repository import GameRepository
from achievements_analyser.database.models import OwnedGame, SkippedApp, UnlockedAchievement
from achievements_analyser.database.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.sync_repository import SyncRepository
from achievements_analyser.database.transactions import SessionTransactions
from achievements_analyser.game_enums import Language
from achievements_analyser.game_import import GameImportService
from achievements_analyser.settings import RedisEnv
from achievements_analyser.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.sync_queue import SyncQueueService
from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.tasks import WorkerDeps
from achievements_analyser.task_queue.worker import build_worker_celery
from tests.task_queue.fake_steam import OTHER_STEAM_ID, STEAM_ID, FakeSteam, schema, store_item

pytestmark = pytest.mark.db

TIMEOUT_SECONDS = 30
LANGUAGE = Language.ENGLISH


@pytest.fixture
def db(engine: Engine) -> Iterator[sessionmaker[Session]]:
    yield sessionmaker(bind=engine)
    with engine.begin() as connection:
        # CASCADE reaches every table that refers to these, e.g. owned games and translations
        connection.execute(text("TRUNCATE sync_run, player_account, game, skipped_app CASCADE"))


@contextmanager
def _worker(db: sessionmaker[Session], redis_env: RedisEnv, steam: FakeSteam) -> Iterator[Celery]:
    deps = WorkerDeps(
        game_import=GameImportService(steam, SessionTransactions(db, GameRepository), (LANGUAGE,)),
        account_sync=AccountSyncService(
            steam, SessionTransactions(db, AccountRepository), timedelta(days=7), timedelta(days=30), timedelta(days=30)
        ),
        sync_queue=SyncQueueService(SessionTransactions(db, SyncRepository), timedelta(hours=24), timedelta(days=90)),
    )
    app = build_worker_celery(redis_env, deps)
    with start_worker(app, queues=(names.QUEUE_BACKGROUND, names.QUEUE_INTERACTIVE), perform_ping_check=False):
        yield app


def _ended(sync: SyncRun) -> bool:
    return sync.status not in (SyncStatus.WAITING, SyncStatus.RUNNING)


def _wait_for(
    db: sessionmaker[Session], app: Celery, *sync_ids: int, until: Callable[[SyncRun], bool] = _ended
) -> list[SyncRun]:
    """Start the queue and wait until every sync has ended (or `until` holds for every one)."""
    app.send_task(names.START_NEXT_SYNC)
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        with db() as session:
            rows = [session.get_one(SyncRun, sync_id) for sync_id in sync_ids]
            if all(until(row) for row in rows):
                # Loaded attributes stay readable after the session is closed
                return rows
        time.sleep(0.1)
    raise AssertionError("the syncs did not end in time")


def _add_sync(
    db: sessionmaker[Session], external_id: str, trigger: SyncTrigger = SyncTrigger.SCHEDULE, name: Optional[str] = "Dave"
) -> int:
    with db.begin() as session:
        sync = SyncRun(
            kind=SyncKind.ACCOUNT, external_id=external_id, new_account_name=name, status=SyncStatus.WAITING, trigger=trigger
        )
        session.add(sync)
        session.flush()
        return sync.id


def test_sync_imports_links_and_counts_every_game(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    # 30 is stored, but Steam has a new achievement for it by now
    with db.begin() as session:
        GameRepository(session).save_game(schema(30, LANGUAGE, ("ACH_A",)), store_item(30, LANGUAGE))
    steam = FakeSteam(
        owned=tuple(OwnedGameEntry(app_id, playtime_minutes=60) for app_id in (10, 20, 30, 40)),
        achievements={10: ("ACH_A",), 30: ("ACH_A", "ACH_B")},
        unlocks={10: ("ACH_A",), 30: ("ACH_B",)},
        skipped={20},
        timing_out={40},
    )
    sync_id = _add_sync(db, STEAM_ID)

    with _worker(db, redis_env, steam) as app:
        [ended] = _wait_for(db, app, sync_id)

    assert ended.status is SyncStatus.FINISHED
    assert ended.account_id is not None
    counters = (ended.planned, ended.done, ended.imported, ended.updated, ended.linked, ended.skipped, ended.hidden, ended.failed)
    # 10 imported and linked; 20 skipped; 30 imported again and linked; 40 failed
    assert counters == (4, 4, 2, 0, 2, 1, 0, 1)
    with db() as session:
        assert [(row.app_id, row.reason) for row in session.scalars(select(SyncFailedGame))] == [
            (40, SteamTask.TIME_LIMIT_REASON)
        ]
        assert sorted(session.scalars(select(OwnedGame.app_id))) == [10, 30]
        assert sorted(session.scalars(select(UnlockedAchievement.api_name).where(UnlockedAchievement.app_id == 30))) == ["ACH_B"]
        assert list(session.scalars(select(SkippedApp.app_id))) == [20]


def test_failed_fetch_fails_the_sync_and_the_next_one_starts(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    steam = FakeSteam(unknown_accounts={STEAM_ID}, hidden_accounts={OTHER_STEAM_ID})
    hidden_id = _add_sync(db, OTHER_STEAM_ID, SyncTrigger.SCHEDULE)
    # Manual syncs go first, though this one waits for a shorter time
    unknown_id = _add_sync(db, STEAM_ID, SyncTrigger.MANUAL)

    with _worker(db, redis_env, steam) as app:
        unknown, hidden = _wait_for(db, app, unknown_id, hidden_id)

    assert unknown.status is SyncStatus.FAILED
    assert unknown.error is not None
    assert unknown.error.startswith("AccountNotFoundError")
    assert unknown.finished_at is not None
    assert hidden.started_at is not None
    assert unknown.finished_at <= hidden.started_at
    # Hidden games: nothing to do, the empty chord finishes at once
    assert (hidden.status, hidden.planned, hidden.done) == (SyncStatus.FINISHED, 0, 0)


def test_a_bug_in_a_game_task_fails_the_sync(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    # The import of 5 fails first (the solo worker runs one task after the other); the link of 10 runs only after
    # fail_sync has ended the sync
    owned = (OwnedGameEntry(5, playtime_minutes=1), OwnedGameEntry(10, playtime_minutes=1))
    steam = FakeSteam(owned=owned, broken={5}, hidden_accounts={OTHER_STEAM_ID})
    sync_id = _add_sync(db, STEAM_ID)
    next_id = _add_sync(db, OTHER_STEAM_ID)

    with _worker(db, redis_env, steam) as app:
        # 5 never counts: its import raised
        failed, following = _wait_for(
            db, app, sync_id, next_id, until=lambda sync: _ended(sync) and (sync.id != sync_id or sync.done == 1)
        )

    assert failed.status is SyncStatus.FAILED
    assert failed.error is not None
    assert failed.error.startswith("RuntimeError")
    # 10 still counts, in the sync it belongs to
    assert (failed.planned, failed.done, failed.imported, failed.linked) == (2, 1, 1, 1)
    assert (following.status, following.planned, following.done, following.linked) == (SyncStatus.FINISHED, 0, 0, 0)
