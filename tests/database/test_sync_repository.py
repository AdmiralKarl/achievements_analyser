"""SyncRepository against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from typing import Optional

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from achievements_analyser.database.models import PlayerAccount
from achievements_analyser.database.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.sync_repository import SyncRepository
from achievements_analyser.game_enums import Platform
from achievements_analyser.sync_dto import GameOutcome, StartedSync, SyncCounter
from achievements_analyser.sync_enums import SyncKind, SyncStatus, SyncTrigger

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

    assert started == StartedSync(sync_id=first.id, external_id="1", new_account_name="Dave")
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


def test_set_plan_notes_account_and_planned_games(session: Session) -> None:
    account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="a", display_name="a", is_public=True)
    session.add(account)
    sync = _sync(session, "1", status=SyncStatus.RUNNING)

    SyncRepository(session).set_plan(sync.id, account.id, 12)

    sync = _reload(session, sync)
    assert (sync.account_id, sync.planned) == (account.id, 12)


def test_add_outcome_counts_games_and_notes_failures(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.RUNNING)
    repository = SyncRepository(session)

    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.IMPORTED, ends_game=False))
    repository.add_outcome(sync.id, GameOutcome(10, SyncCounter.LINKED, ends_game=True))
    repository.add_outcome(sync.id, GameOutcome(20, None, ends_game=True))
    repository.add_outcome(sync.id, GameOutcome(30, SyncCounter.FAILED, ends_game=True, reason="Steam is down"))

    sync = _reload(session, sync)
    assert (sync.done, sync.imported, sync.linked, sync.failed, sync.updated) == (3, 1, 1, 1, 0)
    failed = session.scalars(select(SyncFailedGame)).all()
    assert [(row.sync_id, row.app_id, row.reason) for row in failed] == [(sync.id, 30, "Steam is down")]


def test_a_game_failing_again_keeps_one_row_with_the_last_reason(session: Session) -> None:
    sync = _sync(session, status=SyncStatus.RUNNING)
    repository = SyncRepository(session)

    repository.add_outcome(sync.id, GameOutcome(30, SyncCounter.FAILED, ends_game=False, reason="first"))
    repository.add_outcome(sync.id, GameOutcome(30, SyncCounter.FAILED, ends_game=True, reason="second"))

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
