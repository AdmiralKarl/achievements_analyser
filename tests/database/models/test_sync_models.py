"""The tables of the syncs against a real PostgreSQL test container (see conftest.py). Needs Docker."""

from enum import StrEnum

import pytest
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.database.models.account_models import PlayerAccount
from achievements_analyser.database.models.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.models.user_models import WebUser

pytestmark = pytest.mark.db

STEAM_ID = "76561198000000001"
OTHER_STEAM_ID = "76561198000000002"


def _account_sync(external_id: str = STEAM_ID, status: SyncStatus = SyncStatus.WAITING) -> SyncRun:
    return SyncRun(kind=SyncKind.ACCOUNT, external_id=external_id, status=status, trigger=SyncTrigger.SCHEDULE)


def _game_sync(app_id: int = 620, status: SyncStatus = SyncStatus.RUNNING) -> SyncRun:
    return SyncRun(kind=SyncKind.GAME, app_id=app_id, status=status, trigger=SyncTrigger.MANUAL)


def _all_games_sync(status: SyncStatus = SyncStatus.WAITING) -> SyncRun:
    return SyncRun(kind=SyncKind.ALL_GAMES, status=status, trigger=SyncTrigger.MANUAL)


def _add(session: Session, *rows: SyncRun) -> None:
    session.add_all(rows)
    session.flush()


@pytest.mark.parametrize(
    ("type_name", "enum"), [("sync_kind", SyncKind), ("sync_status", SyncStatus), ("sync_trigger", SyncTrigger)]
)
def test_sync_enums_in_database_match_python_enums(session: Session, type_name: str, enum: type[StrEnum]) -> None:
    """Fails if a member was added without the ALTER TYPE migration (Alembic does not detect this)."""
    in_database = session.scalars(text(f"SELECT unnest(enum_range(NULL::{type_name}))::text")).all()
    assert in_database == [member.value for member in enum]


def test_new_sync_starts_with_zero_counters(session: Session) -> None:
    sync = _account_sync()
    _add(session, sync)
    session.refresh(sync)

    assert (sync.planned, sync.done, sync.failed) == (0, 0, 0)
    assert sync.created_at is not None


def test_only_one_account_sync_runs_at_a_time(session: Session) -> None:
    _add(session, _account_sync(STEAM_ID, SyncStatus.RUNNING), _game_sync())

    with pytest.raises(IntegrityError, match="ix_sync_run_one_running"):
        _add(session, _account_sync(OTHER_STEAM_ID, SyncStatus.RUNNING))


@pytest.mark.parametrize("all_games_first", [True, False])
def test_all_games_and_an_account_do_not_run_at_the_same_time(session: Session, all_games_first: bool) -> None:
    rows = [_all_games_sync(SyncStatus.RUNNING), _account_sync(STEAM_ID, SyncStatus.RUNNING)]
    first, second = rows if all_games_first else reversed(rows)
    _add(session, first)

    with pytest.raises(IntegrityError, match="ix_sync_run_one_running"):
        _add(session, second)


def test_all_games_waits_beside_a_running_account_and_runs_beside_a_single_game(session: Session) -> None:
    account, all_games = _account_sync(STEAM_ID, SyncStatus.RUNNING), _all_games_sync()
    _add(session, account, all_games, _game_sync())

    account.status = SyncStatus.FINISHED
    session.flush()
    all_games.status = SyncStatus.RUNNING
    session.flush()


@pytest.mark.parametrize("first", [SyncStatus.WAITING, SyncStatus.RUNNING])
def test_all_games_waits_or_runs_only_once(session: Session, first: SyncStatus) -> None:
    _add(session, _all_games_sync(SyncStatus.FINISHED), _all_games_sync(first))

    with pytest.raises(IntegrityError, match="ix_sync_run_one_active_all_games"):
        _add(session, _all_games_sync())


def test_all_games_and_the_percentages_wait_beside_each_other_but_only_one_of_them_runs(session: Session) -> None:
    percentages = SyncRun(kind=SyncKind.PERCENTAGES, status=SyncStatus.WAITING, trigger=SyncTrigger.SCHEDULE)
    _add(session, _all_games_sync(SyncStatus.RUNNING), percentages)

    percentages.status = SyncStatus.RUNNING
    with pytest.raises(IntegrityError, match="ix_sync_run_one_running"):
        session.flush()


def test_single_games_run_beside_each_other_and_beside_an_account_sync(session: Session) -> None:
    _add(session, _account_sync(STEAM_ID, SyncStatus.RUNNING), _game_sync(620), _game_sync(620))


@pytest.mark.parametrize("second", [SyncStatus.WAITING, SyncStatus.RUNNING])
def test_an_account_waits_or_runs_only_once(session: Session, second: SyncStatus) -> None:
    _add(session, _account_sync(STEAM_ID, SyncStatus.WAITING))

    with pytest.raises(IntegrityError, match="ix_sync_run_one_active_per_account"):
        _add(session, _account_sync(STEAM_ID, second))


def test_ended_syncs_do_not_block_the_account(session: Session) -> None:
    _add(session, *(_account_sync(STEAM_ID, status) for status in (SyncStatus.FINISHED, SyncStatus.FAILED, SyncStatus.ABORTED)))
    _add(session, _account_sync(STEAM_ID, SyncStatus.WAITING))


@pytest.mark.parametrize(
    "row",
    [
        SyncRun(kind=SyncKind.ACCOUNT, status=SyncStatus.WAITING, trigger=SyncTrigger.SCHEDULE),
        SyncRun(kind=SyncKind.ACCOUNT, external_id=STEAM_ID, app_id=620, status=SyncStatus.WAITING, trigger=SyncTrigger.SCHEDULE),
        SyncRun(kind=SyncKind.GAME, status=SyncStatus.RUNNING, trigger=SyncTrigger.MANUAL),
        SyncRun(kind=SyncKind.GAME, app_id=620, new_account_name="x", status=SyncStatus.RUNNING, trigger=SyncTrigger.MANUAL),
        SyncRun(kind=SyncKind.ALL_GAMES, external_id=STEAM_ID, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL),
        SyncRun(kind=SyncKind.ALL_GAMES, app_id=620, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL),
    ],
    ids=["account without id", "account with app", "game without app", "game with account name", "all games with account", "all games with app"],
)
def test_database_rejects_a_sync_without_its_target(session: Session, row: SyncRun) -> None:
    with pytest.raises(IntegrityError, match="ck_sync_run_target"):
        _add(session, row)


def test_deleted_account_and_user_leave_the_sync(session: Session) -> None:
    account = PlayerAccount(platform=Platform.STEAM, external_id=STEAM_ID, name="a", display_name="a", is_public=True)
    user = WebUser(username="alice", password="hash", active=True, fs_uniquifier="alice")
    session.add_all([account, user])
    session.flush()
    sync = SyncRun(
        kind=SyncKind.ACCOUNT, account_id=account.id, external_id=STEAM_ID, status=SyncStatus.FINISHED,
        trigger=SyncTrigger.MANUAL, requested_by=user.id,
    )
    _add(session, sync)

    session.execute(delete(PlayerAccount))
    session.execute(delete(WebUser))
    session.refresh(sync)

    assert (sync.account_id, sync.requested_by, sync.external_id) == (None, None, STEAM_ID)


def test_failed_games_go_with_their_sync(session: Session) -> None:
    sync = _account_sync()
    _add(session, sync)
    session.add(SyncFailedGame(sync_id=sync.id, app_id=620, reason="time limit"))
    session.flush()

    session.execute(delete(SyncRun))

    assert session.scalars(select(SyncFailedGame)).all() == []
