"""SyncRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from datetime import UTC, datetime, timedelta
from typing import Optional

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.stores import SyncActiveError
from achievements_analyser.core.sync_dto import GameOutcome, PlannedWork, StartedSync
from achievements_analyser.core.sync_enums import GameStep, SyncCounter, SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount
from achievements_analyser.database.models.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.models.user_models import WebUser
from achievements_analyser.database.repositories.sync_repository import SyncRepository
from tests.factories import make_game

pytestmark = pytest.mark.db


def _sync(
    session: Session,
    external_id: str = "76561198000000001",
    status: SyncStatus = SyncStatus.WAITING,
    trigger: SyncTrigger = SyncTrigger.SCHEDULE,
    new_account_name: Optional[str] = None,
) -> SyncRun:
    sync = SyncRun(
        kind=SyncKind.ACCOUNT, external_id=external_id, status=status, trigger=trigger, new_account_name=new_account_name
    )
    session.add(sync)
    session.flush()
    return sync


def _reload(session: Session, sync: SyncRun) -> SyncRun:
    session.expire_all()
    return session.get_one(SyncRun, sync.id)


def test_start_next_takes_the_oldest_waiting_sync(session: Session) -> None:
    first = _sync(session, "1", new_account_name="Dave")
    _sync(session, "2")

    started = SyncRepository(session).start_next("celery-1")

    assert started == StartedSync(sync_id=first.id, kind=SyncKind.ACCOUNT, external_id="1", new_account_name="Dave")
    first = _reload(session, first)
    assert (first.status, first.celery_id) == (SyncStatus.RUNNING, "celery-1")
    assert first.started_at is not None


def test_start_next_prefers_manual_syncs(session: Session) -> None:
    _sync(session, "1", trigger=SyncTrigger.SCHEDULE)
    manual = _sync(session, "2", trigger=SyncTrigger.MANUAL)

    started = SyncRepository(session).start_next("celery-1")

    assert started is not None
    assert started.sync_id == manual.id


def test_start_next_waits_while_an_account_sync_runs(session: Session) -> None:
    _sync(session, "1", status=SyncStatus.RUNNING)
    waiting = _sync(session, "2")

    assert SyncRepository(session).start_next("celery-1") is None
    assert _reload(session, waiting).status is SyncStatus.WAITING


def test_start_next_ignores_single_games_and_ended_syncs(session: Session) -> None:
    session.add(SyncRun(kind=SyncKind.GAME, app_id=620, status=SyncStatus.RUNNING, trigger=SyncTrigger.MANUAL))
    _sync(session, "1", status=SyncStatus.FINISHED)

    assert SyncRepository(session).start_next("celery-1") is None


def _all_games_sync(session: Session, status: SyncStatus = SyncStatus.WAITING) -> SyncRun:
    sync = SyncRun(kind=SyncKind.ALL_GAMES, status=status, trigger=SyncTrigger.MANUAL)
    session.add(sync)
    session.flush()
    return sync


def test_start_next_takes_all_games_in_the_order_of_the_manual_syncs(session: Session) -> None:
    _sync(session, "1", trigger=SyncTrigger.SCHEDULE)
    all_games = _all_games_sync(session)
    _sync(session, "2", trigger=SyncTrigger.MANUAL)

    started = SyncRepository(session).start_next("celery-1")

    assert started == StartedSync(
        sync_id=all_games.id, kind=SyncKind.ALL_GAMES, external_id=None, new_account_name=None
    )


def test_start_next_waits_while_all_games_are_imported(session: Session) -> None:
    _all_games_sync(session, SyncStatus.RUNNING)
    _sync(session, "1")

    assert SyncRepository(session).start_next("celery-1") is None


@pytest.mark.parametrize("status", [SyncStatus.WAITING, SyncStatus.RUNNING])
def test_all_games_are_added_only_once(session: Session, status: SyncStatus) -> None:
    active = _all_games_sync(session, status)
    user = WebUser(username="alice", password="hash", active=True, fs_uniquifier="alice")
    session.add(user)
    session.flush()
    repository = SyncRepository(session)

    with pytest.raises(SyncActiveError):
        repository.add_all_games_sync(user.id)
    repository.cancel(active.id)
    added = session.get_one(SyncRun, repository.add_all_games_sync(user.id))

    assert (added.kind, added.status, added.trigger) == (SyncKind.ALL_GAMES, SyncStatus.WAITING, SyncTrigger.MANUAL)
    assert added.requested_by == user.id


def test_percentages_are_added_only_once_and_beside_all_games(session: Session) -> None:
    _all_games_sync(session, SyncStatus.WAITING)
    repository = SyncRepository(session)

    added = session.get_one(SyncRun, repository.add_percentages_sync(SyncTrigger.SCHEDULE, None))
    with pytest.raises(SyncActiveError):
        repository.add_percentages_sync(SyncTrigger.SCHEDULE, None)

    assert (added.kind, added.status, added.trigger, added.requested_by) == (
        SyncKind.PERCENTAGES, SyncStatus.WAITING, SyncTrigger.SCHEDULE, None
    )


def test_percentages_due_takes_owned_games_the_longest_unchecked_first(session: Session) -> None:
    now = session.scalars(select(func.now())).one()
    account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="Dave", display_name="Dave", is_public=True)
    session.add(account)
    ages: dict[int, Optional[int]] = {10: 23, 20: None, 30: 50, 40: 22, 50: None}
    for app_id, hours in ages.items():
        game = make_game(app_id)
        game.percentages_checked_at = None if hours is None else now - timedelta(hours=hours, seconds=1)
        session.add(game)
    session.flush()
    # Nobody owns 50
    session.add_all(OwnedGame(account_id=account.id, app_id=app_id, playtime_minutes=1) for app_id in (10, 20, 30, 40))
    session.flush()
    repository = SyncRepository(session)

    assert repository.count_owned_games() == 4
    assert repository.percentages_due(timedelta(hours=23), limit=10) == (20, 30, 10)
    assert repository.percentages_due(timedelta(hours=23), limit=2) == (20, 30)
    # An interval longer than the delta: every game
    assert repository.percentages_due(timedelta(hours=-1), limit=10) == (20, 30, 10, 40)


def test_stored_games_are_listed_and_counted(session: Session) -> None:
    session.add_all([make_game(620), make_game(10)])
    session.flush()
    repository = SyncRepository(session)

    assert (repository.stored_games(), repository.count_games()) == ((10, 620), 2)


def test_set_plan_notes_account_and_planned_work(session: Session) -> None:
    account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="a", display_name="a", is_public=True)
    session.add(account)
    sync = _sync(session, "1", status=SyncStatus.RUNNING)

    SyncRepository(session).set_plan(sync.id, account.id, PlannedWork(games=12, imports=5, links=9))

    sync = _reload(session, sync)
    assert (sync.account_id, sync.planned, sync.planned_imports, sync.planned_links) == (account.id, 12, 5, 9)


def test_add_outcome_counts_games_and_notes_failures(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.RUNNING)
    repository = SyncRepository(session)

    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.IMPORTED, ends_game=False, step=GameStep.IMPORT))
    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.LINKED, ends_game=True, step=GameStep.LINK))
    repository.add_outcome(sync.id, GameOutcome(20, None, ends_game=True, step=GameStep.LINK_DROPPED))
    repository.add_outcome(
        sync.id, GameOutcome(30, SyncCounter.FAILED, ends_game=True, step=GameStep.LINK, reason="Steam is down")
    )

    sync = _reload(session, sync)
    assert (sync.done, sync.imported, sync.linked, sync.failed, sync.updated) == (3, 1, 1, 1, 0)
    failed = session.scalars(select(SyncFailedGame)).all()
    assert [(row.sync_id, row.app_id, row.reason) for row in failed] == [(sync.id, 30, "Steam is down")]


def test_add_outcome_counts_the_steps(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.RUNNING)
    repository = SyncRepository(session)
    sync.planned_imports, sync.planned_links = 2, 3
    session.flush()

    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.IMPORTED, ends_game=False, step=GameStep.IMPORT))
    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.LINKED, ends_game=True, step=GameStep.LINK))
    repository.add_outcome(sync.id, GameOutcome(20, SyncCounter.SKIPPED, ends_game=False, step=GameStep.IMPORT))
    repository.add_outcome(sync.id, GameOutcome(20, None, ends_game=True, step=GameStep.LINK_DROPPED))
    repository.add_reimport(sync.id)

    sync = _reload(session, sync)
    assert (sync.planned_imports, sync.imports_done, sync.planned_links, sync.links_done) == (3, 2, 2, 1)


def test_a_game_failing_again_keeps_one_row_with_the_last_reason(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.RUNNING)
    repository = SyncRepository(session)

    repository.add_outcome(sync.id, GameOutcome(30, SyncCounter.FAILED, ends_game=False, step=GameStep.IMPORT, reason="first"))
    repository.add_outcome(sync.id, GameOutcome(30, SyncCounter.FAILED, ends_game=True, step=GameStep.LINK, reason="second"))

    assert [row.reason for row in session.scalars(select(SyncFailedGame))] == ["second"]


@pytest.mark.parametrize("status", [SyncStatus.FINISHED, SyncStatus.FAILED])
def test_end_ends_a_running_sync(session: Session, status: SyncStatus) -> None:
    sync = _sync(session, status=SyncStatus.RUNNING)

    assert SyncRepository(session).end(sync.id, status, "error" if status is SyncStatus.FAILED else None)

    sync = _reload(session, sync)
    assert sync.status is status
    assert sync.finished_at is not None


def test_end_leaves_an_ended_sync_alone(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.ABORTED)

    assert not SyncRepository(session).end(sync.id, SyncStatus.FINISHED, None)
    assert _reload(session, sync).status is SyncStatus.ABORTED


@pytest.mark.parametrize("status", [SyncStatus.WAITING, SyncStatus.RUNNING])
def test_cancel_cancels_a_waiting_or_running_sync(session: Session, status: SyncStatus) -> None:
    sync = _sync(session, status=status)

    assert SyncRepository(session).cancel(sync.id)

    sync = _reload(session, sync)
    assert sync.status is SyncStatus.CANCELLED
    assert sync.finished_at is not None
    assert not SyncRepository(session).is_running(sync.id)


def test_cancel_leaves_an_ended_sync_alone(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.FAILED)

    assert not SyncRepository(session).cancel(sync.id)
    assert _reload(session, sync).status is SyncStatus.FAILED


def test_a_cancelled_sync_lets_the_account_wait_again(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.WAITING)
    SyncRepository(session).cancel(sync.id)

    _sync(session, status=SyncStatus.WAITING)


INTERVAL = timedelta(hours=24)
HISTORY = timedelta(days=90)
NOW = datetime.now(UTC)


def _account(session: Session, external_id: str) -> PlayerAccount:
    account = PlayerAccount(platform=Platform.STEAM, external_id=external_id, name=external_id, display_name="a", is_public=True)
    session.add(account)
    session.flush()
    return account


def _ended_sync(session: Session, account: PlayerAccount, status: SyncStatus, ago: timedelta) -> SyncRun:
    sync = SyncRun(
        kind=SyncKind.ACCOUNT, account_id=account.id, external_id=account.external_id, status=status,
        trigger=SyncTrigger.SCHEDULE, finished_at=NOW - ago,
    )
    session.add(sync)
    session.flush()
    return sync


def _waiting(session: Session) -> list[tuple[Optional[int], Optional[str], SyncTrigger]]:
    rows = session.scalars(select(SyncRun).where(SyncRun.status == SyncStatus.WAITING).order_by(SyncRun.external_id))
    return [(row.account_id, row.external_id, row.trigger) for row in rows]


def test_enqueue_due_queues_accounts_without_a_recent_finished_sync(session: Session) -> None:
    never, old, failed = _account(session, "1"), _account(session, "2"), _account(session, "3")
    _ended_sync(session, old, SyncStatus.FINISHED, INTERVAL + timedelta(hours=1))
    # Only a finished sync counts; a failed one is tried again
    _ended_sync(session, failed, SyncStatus.FAILED, timedelta(hours=1))

    assert SyncRepository(session).enqueue_due(INTERVAL) == 3
    assert _waiting(session) == [
        (never.id, "1", SyncTrigger.SCHEDULE), (old.id, "2", SyncTrigger.SCHEDULE), (failed.id, "3", SyncTrigger.SCHEDULE)
    ]


def test_enqueue_due_skips_recent_and_active_accounts(session: Session) -> None:
    recent, waiting, running = _account(session, "1"), _account(session, "2"), _account(session, "3")
    _ended_sync(session, recent, SyncStatus.FINISHED, timedelta(hours=1))
    _sync(session, waiting.external_id, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL)
    _sync(session, running.external_id, status=SyncStatus.RUNNING)

    assert SyncRepository(session).enqueue_due(INTERVAL) == 0
    # The manual one stays as it is
    assert _waiting(session) == [(None, "2", SyncTrigger.MANUAL)]


def test_delete_ended_before_keeps_recent_and_active_syncs(session: Session) -> None:
    account = _account(session, "1")
    old = _ended_sync(session, account, SyncStatus.ABORTED, HISTORY + timedelta(days=1))
    session.add(SyncFailedGame(sync_id=old.id, app_id=620, reason="time limit"))
    _ended_sync(session, account, SyncStatus.CANCELLED, HISTORY + timedelta(days=2))
    recent = _ended_sync(session, account, SyncStatus.FINISHED, HISTORY - timedelta(days=1))
    running = _sync(session, "1", status=SyncStatus.RUNNING)

    assert SyncRepository(session).delete_ended_before(HISTORY) == 2
    assert sorted(session.scalars(select(SyncRun.id))) == sorted([recent.id, running.id])
    assert session.scalars(select(SyncFailedGame)).all() == []


def test_delete_flawless_percentages_keeps_failures_and_other_syncs(session: Session) -> None:
    account = _account(session, "1")
    now = session.scalars(select(func.now())).one()

    def run(status: SyncStatus, days_ago: int, failed: int = 0) -> SyncRun:
        sync = SyncRun(
            kind=SyncKind.PERCENTAGES, status=status, trigger=SyncTrigger.SCHEDULE, finished_at=now - timedelta(days=days_ago),
            failed=failed,
        )
        session.add(sync)
        session.flush()
        return sync

    run(SyncStatus.FINISHED, 8)
    run(SyncStatus.CANCELLED, 8)
    kept = [
        run(SyncStatus.FINISHED, 6), run(SyncStatus.FINISHED, 8, failed=1), run(SyncStatus.FAILED, 8), run(SyncStatus.ABORTED, 8),
        _ended_sync(session, account, SyncStatus.FINISHED, timedelta(days=8)),
    ]

    assert SyncRepository(session).delete_flawless_percentages_before(timedelta(days=7)) == 2
    assert sorted(session.scalars(select(SyncRun.id))) == sorted(sync.id for sync in kept)


def test_start_plan_and_outcomes_note_progress(session: Session) -> None:
    sync = _sync(session)
    repository = SyncRepository(session)

    repository.start_next("celery-1")
    started = _reload(session, sync).last_progress_at
    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.LINKED, ends_game=True, step=GameStep.LINK))

    # now() is the start of the test's transaction, so only "set" can be checked, not "later"
    assert started is not None
    assert _reload(session, sync).last_progress_at == started


def test_note_progress_and_is_running_only_for_a_running_sync(session: Session) -> None:
    running, ended = _sync(session, "1", status=SyncStatus.RUNNING), _sync(session, "2", status=SyncStatus.FAILED)
    repository = SyncRepository(session)

    repository.note_progress(running.id)
    repository.note_progress(ended.id)

    assert (repository.is_running(running.id), repository.is_running(ended.id)) == (True, False)
    assert _reload(session, running).last_progress_at is not None
    assert _reload(session, ended).last_progress_at is None


def test_abort_stalled_aborts_only_running_syncs_without_recent_progress(session: Session) -> None:
    stalled = _sync(session, "1", status=SyncStatus.RUNNING)
    stalled.last_progress_at = NOW - timedelta(hours=1)
    busy = SyncRun(
        kind=SyncKind.GAME, app_id=620, status=SyncStatus.RUNNING, trigger=SyncTrigger.MANUAL, last_progress_at=NOW
    )
    session.add(busy)
    waiting = _sync(session, "2")

    assert SyncRepository(session).abort_stalled(timedelta(minutes=27), "no progress for 27 minutes") == 1

    stalled = _reload(session, stalled)
    assert (stalled.status, stalled.error) == (SyncStatus.ABORTED, "no progress for 27 minutes")
    assert stalled.finished_at is not None
    assert _reload(session, busy).status is SyncStatus.RUNNING
    assert _reload(session, waiting).status is SyncStatus.WAITING


def _game_sync(session: Session, status: SyncStatus = SyncStatus.WAITING, celery_id: Optional[str] = None) -> SyncRun:
    sync = SyncRun(kind=SyncKind.GAME, app_id=620, status=status, trigger=SyncTrigger.MANUAL, celery_id=celery_id)
    session.add(sync)
    session.flush()
    return sync


def test_start_game_starts_a_waiting_single_game(session: Session) -> None:
    sync = _game_sync(session)

    assert SyncRepository(session).start_game(sync.id, "celery-1") == 620

    sync = _reload(session, sync)
    assert (sync.status, sync.planned, sync.planned_imports, sync.celery_id) == (SyncStatus.RUNNING, 1, 1, "celery-1")
    assert sync.started_at is not None
    assert sync.last_progress_at is not None


def test_start_game_again_only_for_the_same_task(session: Session) -> None:
    sync = _game_sync(session, SyncStatus.RUNNING, celery_id="celery-1")
    repository = SyncRepository(session)

    assert repository.start_game(sync.id, "celery-2") is None
    # A retry or a redelivery of the same task
    assert repository.start_game(sync.id, "celery-1") == 620


@pytest.mark.parametrize("status", [SyncStatus.FINISHED, SyncStatus.FAILED, SyncStatus.ABORTED])
def test_start_game_leaves_an_ended_single_game(session: Session, status: SyncStatus) -> None:
    sync = _game_sync(session, status, celery_id="celery-1")

    assert SyncRepository(session).start_game(sync.id, "celery-1") is None
    assert _reload(session, sync).status is status


def test_start_game_leaves_an_account_sync(session: Session) -> None:
    account = _sync(session)

    assert SyncRepository(session).start_game(account.id, "celery-1") is None
    assert _reload(session, account).status is SyncStatus.WAITING
