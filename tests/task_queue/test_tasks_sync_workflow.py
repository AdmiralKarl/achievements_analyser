"""The account sync as a whole: a real worker (thread, solo pool) against Redis and PostgreSQL in test containers.

The tests send through CeleryQueueControl, as the web app does.

Steam is a fake. The data is committed, because the worker uses its own connections; each test empties the tables.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Optional

import pytest
import redis
from celery.contrib.testing.worker import start_worker
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from achievements_analyser.core.account_dto import OwnedGameEntry
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_enums import Language, SkipReason
from achievements_analyser.core.queue_control import WorkerState
from achievements_analyser.core.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.game_models import Achievement, SkippedAppRow
from achievements_analyser.database.models.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.repositories.account_repository import AccountRepository
from achievements_analyser.database.repositories.game_repository import GameRepository
from achievements_analyser.database.repositories.sync_repository import SyncRepository
from achievements_analyser.database.transactions import SessionTransactions
from achievements_analyser.services.account_sync_service import AccountSyncService
from achievements_analyser.services.game_import_service import GameImportService
from achievements_analyser.services.sync_queue_service import SyncQueueService
from achievements_analyser.settings import RedisEnv
from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.celery_config import build_celery
from achievements_analyser.task_queue.celery_queue_control import CeleryQueueControl
from achievements_analyser.task_queue.steam_task import SteamTask
from achievements_analyser.task_queue.tasks import WorkerDeps
from achievements_analyser.task_queue.time_limits import TaskTimeLimits
from achievements_analyser.task_queue.worker import build_worker_celery
from tests.task_queue.fake_platform import OTHER_STEAM_ID, STEAM_ID, FakePlatform, schema, store_item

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
def _worker(db: sessionmaker[Session], redis_env: RedisEnv, steam: FakePlatform) -> Iterator[CeleryQueueControl]:
    deps = WorkerDeps(
        game_import=GameImportService(steam, SessionTransactions(db, GameRepository), (LANGUAGE,)),
        account_sync=AccountSyncService(
            steam, SessionTransactions(db, AccountRepository), timedelta(days=7), timedelta(days=30), timedelta(days=30)
        ),
        sync_queue=SyncQueueService(
            SessionTransactions(db, SyncRepository), timedelta(hours=24), timedelta(days=90), TaskTimeLimits.stalled_after(),
            percentages_interval=timedelta(hours=1), percentages_delta=timedelta(hours=1),
            percentages_history=timedelta(days=7),
        ),
    )
    app = build_worker_celery(redis_env, deps)
    client = redis.Redis.from_url(redis_env.url)
    with start_worker(app, queues=(names.QUEUE_BACKGROUND, names.QUEUE_INTERACTIVE), perform_ping_check=False):
        yield CeleryQueueControl(build_celery("web", redis_env, read_results=False), client)
    client.close()


def _wait_for(db: sessionmaker[Session], queue: CeleryQueueControl, *sync_ids: int) -> list[SyncRun]:
    """Start the queue and wait until every sync has ended."""
    queue.start_next_sync()
    deadline = time.monotonic() + TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        with db() as session:
            rows = [session.get_one(SyncRun, sync_id) for sync_id in sync_ids]
            if all(row.status not in (SyncStatus.WAITING, SyncStatus.RUNNING) for row in rows):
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
    steam = FakePlatform(
        owned=tuple(OwnedGameEntry(app_id, playtime_minutes=60, has_stats=True) for app_id in (10, 20, 30, 40)),
        achievements={10: ("ACH_A",), 30: ("ACH_A", "ACH_B")},
        unlocks={10: ("ACH_A",), 30: ("ACH_B",)},
        skipped={20},
        timing_out={40},
    )
    sync_id = _add_sync(db, STEAM_ID)

    with _worker(db, redis_env, steam) as queue:
        [ended] = _wait_for(db, queue, sync_id)

    assert ended.status is SyncStatus.FINISHED
    assert ended.account_id is not None
    counters = (ended.planned, ended.done, ended.imported, ended.updated, ended.linked, ended.skipped, ended.hidden, ended.failed)
    # 10 imported and linked; 20 skipped; 30 imported again and linked; 40 failed
    assert counters == (4, 4, 2, 0, 2, 1, 0, 1)
    # 10, 20 and 40 planned, 30 once more; the links of 20 and 40 dropped
    assert (ended.planned_imports, ended.imports_done, ended.planned_links, ended.links_done) == (4, 4, 2, 2)
    with db() as session:
        assert [(row.app_id, row.reason) for row in session.scalars(select(SyncFailedGame))] == [
            (40, SteamTask.TIME_LIMIT_REASON)
        ]
        assert sorted(session.scalars(select(OwnedGame.app_id))) == [10, 30]
        assert sorted(session.scalars(select(UnlockedAchievement.api_name).where(UnlockedAchievement.app_id == 30))) == ["ACH_B"]
        assert list(session.scalars(select(SkippedAppRow.app_id))) == [20]


def test_failed_fetch_fails_the_sync_and_the_next_one_starts(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    steam = FakePlatform(unknown_accounts={STEAM_ID}, private_accounts={OTHER_STEAM_ID})
    hidden_id = _add_sync(db, OTHER_STEAM_ID, SyncTrigger.SCHEDULE)
    # Manual syncs go first, though this one waits for a shorter time
    unknown_id = _add_sync(db, STEAM_ID, SyncTrigger.MANUAL)

    with _worker(db, redis_env, steam) as queue:
        unknown, hidden = _wait_for(db, queue, unknown_id, hidden_id)

    assert unknown.status is SyncStatus.FAILED
    assert unknown.error is not None
    assert unknown.error.startswith("AccountNotFoundError")
    assert unknown.finished_at is not None
    assert hidden.started_at is not None
    assert unknown.finished_at <= hidden.started_at
    # A private profile: nothing to do, the empty chord finishes at once
    assert (hidden.status, hidden.planned, hidden.done) == (SyncStatus.FINISHED, 0, 0)


def test_a_bug_in_a_game_task_fails_the_sync(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    # The solo worker runs one task after the other: the import of 5 fails, the import of 10 still counts,
    # fail_sync ends the sync, then the link of 10 comes and stops without counting
    owned = (OwnedGameEntry(5, playtime_minutes=1, has_stats=True), OwnedGameEntry(10, playtime_minutes=1, has_stats=True))
    steam = FakePlatform(owned=owned, broken={5}, hidden_accounts={OTHER_STEAM_ID})
    sync_id = _add_sync(db, STEAM_ID)
    next_id = _add_sync(db, OTHER_STEAM_ID)

    with _worker(db, redis_env, steam) as queue:
        failed, following = _wait_for(db, queue, sync_id, next_id)

    assert failed.status is SyncStatus.FAILED
    assert failed.error is not None
    assert failed.error.startswith("RuntimeError")
    assert (failed.planned, failed.done, failed.imported, failed.linked) == (2, 0, 1, 0)
    assert (following.status, following.planned, following.done, following.linked) == (SyncStatus.FINISHED, 0, 0, 0)


def _store_games_and_queue_all(db: sessionmaker[Session], *app_ids: int) -> int:
    with db.begin() as session:
        for app_id in app_ids:
            GameRepository(session).save_game(schema(app_id, LANGUAGE, ("ACH_A",)), store_item(app_id, LANGUAGE))
        session.add(SkippedAppRow(app_id=99, reason=SkipReason.UNSUPPORTED_TYPE, achievement_count=0))
        sync = SyncRun(kind=SyncKind.ALL_GAMES, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL)
        session.add(sync)
        session.flush()
        return sync.id


def test_all_games_are_imported_in_full_before_the_next_account(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    sync_id = _store_games_and_queue_all(db, 10, 20, 30)
    account_id = _add_sync(db, OTHER_STEAM_ID)
    # The schema of every game is unchanged
    steam = FakePlatform(
        achievements={10: ("ACH_A",), 20: ("ACH_A",), 30: ("ACH_A",)}, timing_out={20}, hidden_accounts={OTHER_STEAM_ID}
    )

    with _worker(db, redis_env, steam) as queue:
        all_games, account = _wait_for(db, queue, sync_id, account_id)

    assert all_games.status is SyncStatus.FINISHED
    counters = (all_games.planned, all_games.done, all_games.imported, all_games.updated, all_games.failed)
    assert counters == (3, 3, 2, 0, 1)
    assert (all_games.planned_imports, all_games.imports_done, all_games.planned_links) == (3, 3, 0)
    assert 99 not in steam.calls
    assert account.status is SyncStatus.FINISHED
    assert all_games.finished_at is not None
    assert account.started_at is not None
    assert all_games.finished_at <= account.started_at


def test_percentages_are_checked_and_a_game_with_a_new_schema_is_imported(
    db: sessionmaker[Session], redis_env: RedisEnv
) -> None:
    with db.begin() as session:
        account = PlayerAccount(platform=Platform.STEAM, external_id=STEAM_ID, name="Dave", display_name="Dave", is_public=True)
        session.add(account)
        for app_id in (10, 20, 30, 40):
            GameRepository(session).save_game(schema(app_id, LANGUAGE, ("ACH_A",)), store_item(app_id, LANGUAGE))
        session.flush()
        # Nobody owns 40
        session.add_all(OwnedGame(account_id=account.id, app_id=app_id, playtime_minutes=1) for app_id in (10, 20, 30))
        sync_id = SyncRepository(session).add_percentages_sync(SyncTrigger.SCHEDULE, None)
    steam = FakePlatform(achievements={10: ("ACH_A",), 20: ("ACH_A", "ACH_B"), 30: ("ACH_A",)}, timing_out={30})

    with _worker(db, redis_env, steam) as queue:
        [ended] = _wait_for(db, queue, sync_id)

    assert ended.status is SyncStatus.FINISHED
    assert (ended.planned, ended.done, ended.updated, ended.imported, ended.failed) == (3, 3, 1, 1, 1)
    assert (steam.calls.count(10), 40 in steam.calls) == (1, False)
    with db() as session:
        assert sorted(session.scalars(select(Achievement.api_name).where(Achievement.app_id == 20))) == ["ACH_A", "ACH_B"]
        assert list(session.scalars(select(SyncFailedGame.app_id))) == [30]


def test_a_bug_in_the_import_of_all_games_fails_the_sync(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    # 5 is not the last game: its error reaches fail_sync at once, not only when the chord is through
    sync_id = _store_games_and_queue_all(db, 5, 10)
    steam = FakePlatform(achievements={10: ("ACH_A",)}, broken={5})

    with _worker(db, redis_env, steam) as queue:
        [failed] = _wait_for(db, queue, sync_id)

    assert failed.status is SyncStatus.FAILED
    assert failed.error is not None
    assert failed.error.startswith("RuntimeError")
    assert (failed.planned, failed.done, failed.imported) == (2, 1, 1)


@pytest.mark.parametrize(("steam", "status", "imported", "error"), [
    (FakePlatform(achievements={10: ("ACH_A",)}), SyncStatus.FINISHED, 1, None),
    # A bug: fail_sync reads the error from the results, although the sender does not wait for them
    (FakePlatform(broken={10}), SyncStatus.FAILED, 0, "RuntimeError"),
])
def test_single_game_in_the_interactive_queue(
    db: sessionmaker[Session], redis_env: RedisEnv, steam: FakePlatform, status: SyncStatus, imported: int,
    error: Optional[str],
) -> None:
    with db.begin() as session:
        row = SyncRun(kind=SyncKind.GAME, app_id=10, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL)
        session.add(row)
        session.flush()
        sync_id = row.id

    with _worker(db, redis_env, steam) as queue:
        queue.import_game(sync_id)
        [ended] = _wait_for(db, queue, sync_id)

    assert (ended.status, ended.planned, ended.imported) == (status, 1, imported)
    assert (ended.error or "").split(":")[0] == (error or "")


def test_the_running_worker_answers(db: sessionmaker[Session], redis_env: RedisEnv) -> None:
    redis.Redis.from_url(redis_env.url).delete(CeleryQueueControl.CACHE_KEY)

    with _worker(db, redis_env, FakePlatform()) as queue:
        [worker] = queue.workers()

    assert worker == WorkerState(
        name=worker.name, queues=(names.QUEUE_BACKGROUND, names.QUEUE_INTERACTIVE), busy=0, slots=1
    )
