"""/api/admin/queue against the PostgreSQL test container, with fakes of the queue and the rate limit."""

import time
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final, Optional

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.game_enums import Language, SkipReason
from achievements_analyser.core.queue_control import WorkerState
from achievements_analyser.core.rate_limit import RateLimitUsage
from achievements_analyser.core.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.models.account_models import OwnedGame, PlayerAccount, UnlockedAchievement
from achievements_analyser.database.models.available_since_models import AchievementAvailableSince, AchievementUpdate
from achievements_analyser.database.models.game_models import Game, SkippedAppRow
from achievements_analyser.database.models.group_models import AccountGroup, AccountGroupMember
from achievements_analyser.database.models.sync_models import SyncFailedGame, SyncRun
from achievements_analyser.database.models.user_models import WebUser, WebUserLinkedAccount
from achievements_analyser.task_queue import names
from tests.factories import make_achievement, make_game, make_set
from tests.fakes import FakeQueueControl, FakeRateLimitMonitor
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token

pytestmark = pytest.mark.db

QUEUE: Final = "/api/admin/queue"
MAIN: Final = WorkerState("worker@main", (names.QUEUE_BACKGROUND, names.QUEUE_INTERACTIVE), busy=3, slots=4)
SMALL: Final = WorkerState("worker@interactive", (names.QUEUE_INTERACTIVE,), busy=0, slots=2)


@pytest.fixture
def queue_manager(add_user: AddUser, login: Login) -> None:
    add_user("tomas", roles=[RoleName.QUEUE_MANAGER])
    assert login("tomas", PASSWORD).status_code == 200


def _ended(connection: Connection, status: SyncStatus, ago: timedelta, failed: int = 0) -> None:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        session.add(SyncRun(
            kind=SyncKind.ACCOUNT, external_id="76561198000000001", status=status,
            trigger=SyncTrigger.SCHEDULE, finished_at=datetime.now(UTC) - ago, failed=failed,
        ))
        session.commit()


@pytest.mark.usefixtures("queue_manager")
def test_workers_shows_the_main_workers_and_the_queues(client: FlaskClient, queue_control: FakeQueueControl) -> None:
    queue_control.worker_states = (MAIN, SMALL)
    queue_control.waiting = {names.QUEUE_BACKGROUND: 108, names.QUEUE_INTERACTIVE: 0}

    assert _get(client, "/workers") == {
        "workers": [{"name": "worker@main", "queues": ["background", "interactive"], "busy": 3, "slots": 4}],
        "waiting_tasks": {"background": 108, "interactive": 0},
    }


@pytest.mark.usefixtures("queue_manager")
def test_workers_without_redis_says_so_instead_of_failing(client: FlaskClient, queue_control: FakeQueueControl) -> None:
    queue_control.unreachable = True

    assert _get(client, "/workers") == {"workers": None, "waiting_tasks": None}


@pytest.mark.usefixtures("queue_manager")
def test_overview_shows_steam_and_the_last_day(
    client: FlaskClient, connection: Connection, rate_limits: FakeRateLimitMonitor
) -> None:
    rate_limits.current = RateLimitUsage(calls_today=12_430, daily_warning=80_000, cooldown_seconds=240)
    _ended(connection, SyncStatus.FINISHED, timedelta(hours=1))
    _ended(connection, SyncStatus.FINISHED, timedelta(hours=2), failed=2)
    _ended(connection, SyncStatus.ABORTED, timedelta(hours=3))
    _ended(connection, SyncStatus.CANCELLED, timedelta(hours=4))
    _ended(connection, SyncStatus.FAILED, timedelta(hours=25))

    overview = _get(client, "/overview")

    assert overview["last_day"] == {"ended": 4, "with_failed_games": 1, "failed": 1}
    steam = overview["steam"]
    assert (steam["calls_today"], steam["daily_warning"]) == (12_430, 80_000)
    cooldown = datetime.fromisoformat(steam["cooldown_until"]) - datetime.now(UTC)
    assert timedelta(seconds=230) < cooldown <= timedelta(seconds=240)


@pytest.mark.usefixtures("queue_manager")
def test_overview_without_redis_says_so_instead_of_failing(client: FlaskClient, rate_limits: FakeRateLimitMonitor) -> None:
    rate_limits.current = None

    assert _get(client, "/overview")["steam"] is None


@pytest.mark.usefixtures("queue_manager")
def test_without_a_cooldown_there_is_no_end(client: FlaskClient) -> None:
    assert _get(client, "/overview")["steam"]["cooldown_until"] is None


@pytest.mark.usefixtures("queue_manager")
def test_database_size_shows_the_whole_and_the_tables(client: FlaskClient) -> None:
    size = _get(client, "/database-size")

    assert size["total_bytes"] > 0
    assert size["tables"][0].keys() == {"name", "total_bytes", "estimated_rows"}


def _add(connection: Connection, *rows: object) -> list[int]:
    """Adds the rows in this order and returns their ids."""
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        for row in rows:
            session.add(row)
            session.flush()
        ids = [getattr(row, "id", 0) for row in rows]
        session.commit()
    return ids


def _get(client: FlaskClient, path: str) -> Any:
    response = client.get(f"{QUEUE}{path}")
    assert response.status_code == 200
    return response.get_json()


def _account_sync(
    external_id: str, status: SyncStatus, trigger: SyncTrigger = SyncTrigger.SCHEDULE, **values: Any
) -> SyncRun:
    return SyncRun(kind=SyncKind.ACCOUNT, external_id=external_id, status=status, trigger=trigger, **values)


@pytest.mark.usefixtures("queue_manager")
def test_active_syncs_in_the_order_they_start(client: FlaskClient, connection: Connection) -> None:
    now = datetime.now(UTC)
    [account_id, *sync_ids] = _add(
        connection,
        PlayerAccount(platform=Platform.STEAM, external_id="1", name="Frieda", display_name="F", is_public=True,
                      game_details_public=True),
        make_game(620, names={Language.ENGLISH: "Portal 2", Language.GERMAN: "Portal 2 (de)"}),
        _account_sync("2", SyncStatus.WAITING, created_at=now - timedelta(minutes=40)),
        _account_sync("3", SyncStatus.WAITING, trigger=SyncTrigger.MANUAL, new_account_name="Max",
                      created_at=now - timedelta(minutes=3)),
        SyncRun(kind=SyncKind.GAME, app_id=620, status=SyncStatus.WAITING, trigger=SyncTrigger.MANUAL),
        _account_sync("1", SyncStatus.RUNNING, started_at=now - timedelta(minutes=15), planned=182, done=74, failed=1,
                      planned_imports=120, imports_done=90, planned_links=170, links_done=60),
    )
    [_, scheduled, manual, game, running] = sync_ids
    _add(connection, SyncFailedGame(sync_id=running, app_id=620, reason="Steam answered 503 three times"))
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        session.get_one(SyncRun, running).account_id = account_id
        session.commit()

    active = _get(client, "/syncs/active?lang=german")

    [frieda] = active["running"]
    assert (frieda["sync_id"], frieda["account"], frieda["planned"], frieda["done"]) == (
        running, {"account_id": account_id, "name": "Frieda", "visibility": "public"}, 182, 74
    )
    assert [frieda[name] for name in ("planned_imports", "imports_done", "planned_links", "links_done")] == [120, 90, 170, 60]
    assert frieda["failed_games"] == [{"app_id": 620, "name": "Portal 2 (de)", "reason": "Steam answered 503 three times"}]
    assert [sync["sync_id"] for sync in active["waiting"]] == [game, manual, scheduled]
    assert (active["waiting"][0]["game_name"], active["waiting"][1]["new_account_name"]) == ("Portal 2 (de)", "Max")


@pytest.mark.usefixtures("queue_manager")
def test_ended_syncs_the_newest_first_with_who_asked(client: FlaskClient, connection: Connection) -> None:
    now = datetime.now(UTC)
    [old, new] = _add(
        connection,
        _account_sync("1", SyncStatus.ABORTED, finished_at=now - timedelta(hours=5), error="no progress for 27 minutes"),
        _account_sync("1", SyncStatus.CANCELLED, finished_at=now - timedelta(hours=1), trigger=SyncTrigger.MANUAL,
                      requested_by=_user_id(connection, "tomas")),
        _account_sync("1", SyncStatus.WAITING),
    )[:2]

    ended = _get(client, "/syncs/ended")

    assert [(sync["sync_id"], sync["status"], sync["requested_by"]) for sync in ended] == [
        (new, "cancelled", "tomas"), (old, "aborted", None)
    ]
    assert ended[1]["error"] == "no progress for 27 minutes"


def _user_id(connection: Connection, username: str) -> int:
    with Session(connection) as session:
        return session.execute(select(WebUser.id).where(WebUser.username == username)).scalar_one()


def _post(client: FlaskClient, path: str, body: Optional[object] = None) -> Any:
    return client.post(f"{QUEUE}{path}", json=body, headers={"X-XSRF-Token": csrf_token(client)})


def _syncs(connection: Connection) -> list[tuple[Optional[str], Optional[int], Optional[str], SyncTrigger, Optional[int]]]:
    with Session(connection) as session:
        rows = session.scalars(select(SyncRun).order_by(SyncRun.id))
        return [(row.external_id, row.account_id, row.new_account_name, row.trigger, row.requested_by) for row in rows]


def _known_account(connection: Connection) -> int:
    [account_id] = _add(
        connection,
        PlayerAccount(platform=Platform.STEAM, external_id="76561198000000042", name="Gorgo", display_name="G",
                      is_public=True, game_details_public=True),
    )
    return account_id


@pytest.mark.usefixtures("queue_manager")
def test_add_account_queues_its_first_sync_and_starts_the_queue(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    response = _post(client, "/accounts", {"profile": "https://steamcommunity.com/id/klaus", "name": " Klaus "})

    assert response.status_code == 201
    assert response.get_json() == {"sync_id": response.get_json()["sync_id"], "sent": True}
    assert _syncs(connection) == [
        ("https://steamcommunity.com/id/klaus", None, "Klaus", SyncTrigger.MANUAL, _user_id(connection, "tomas"))
    ]
    assert queue_control.starts == 1


@pytest.mark.usefixtures("queue_manager")
def test_add_account_names_a_known_account(client: FlaskClient, connection: Connection) -> None:
    account_id = _known_account(connection)

    response = _post(client, "/accounts", {"profile": "76561198000000042", "name": "Klaus"})

    assert response.status_code == 409
    assert response.get_json()["response"]["code"] == "account_known"
    assert response.get_json()["response"]["details"] == {"account_id": str(account_id), "name": "Gorgo"}
    assert _syncs(connection) == []


@pytest.mark.usefixtures("queue_manager")
@pytest.mark.parametrize(
    ("body", "parameter"),
    [
        ({"profile": "gorgo", "name": "Klaus"}, "profile"),
        ({"profile": "76561198000000001", "name": "x" * 65}, "name"),
        ({"profile": "76561198000000001", "name": "Kla\0us"}, "name"),
        ({"profile": "76561198000000001"}, "name"),
    ],
)
def test_add_account_checks_profile_and_name(client: FlaskClient, body: dict[str, str], parameter: str) -> None:
    response = _post(client, "/accounts", body)

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": parameter}


@pytest.mark.usefixtures("queue_manager")
def test_sync_now_queues_a_manual_sync_once(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    account_id = _known_account(connection)

    assert _post(client, f"/accounts/{account_id}/sync").status_code == 201
    second = _post(client, f"/accounts/{account_id}/sync")

    assert second.status_code == 409
    assert second.get_json()["response"]["code"] == "sync_active"
    assert [sync[:4] for sync in _syncs(connection)] == [("76561198000000042", account_id, None, SyncTrigger.MANUAL)]
    assert queue_control.starts == 1


@pytest.mark.usefixtures("queue_manager")
def test_sync_now_without_the_queue_still_waits(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    queue_control.unreachable = True
    account_id = _known_account(connection)

    response = _post(client, f"/accounts/{account_id}/sync")

    assert (response.status_code, response.get_json()["sent"]) == (201, False)
    assert len(_syncs(connection)) == 1


@pytest.mark.usefixtures("queue_manager")
def test_sync_now_of_an_unknown_account(client: FlaskClient) -> None:
    assert _post(client, "/accounts/999999/sync").status_code == 404


def _status(connection: Connection, sync_id: int) -> tuple[SyncStatus, Optional[str], bool]:
    with Session(connection) as session:
        sync = session.get_one(SyncRun, sync_id)
        return sync.status, sync.error, sync.finished_at is not None


@pytest.mark.usefixtures("queue_manager")
def test_cancel_ends_a_running_account_sync_and_starts_the_next(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    [sync_id] = _add(connection, _account_sync("76561198000000001", SyncStatus.RUNNING))

    first, second = _post(client, f"/syncs/{sync_id}/cancel"), _post(client, f"/syncs/{sync_id}/cancel")

    assert first.status_code == 204
    assert (second.status_code, second.get_json()["response"]["code"]) == (409, "sync_ended")
    assert _status(connection, sync_id) == (SyncStatus.CANCELLED, None, True)
    assert queue_control.starts == 1
    assert _post(client, "/syncs/999999/cancel").status_code == 404


@pytest.mark.usefixtures("queue_manager")
def test_retry_starts_an_ended_account_sync_as_a_new_manual_one(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    [failed, running] = _add(
        connection,
        _account_sync("https://steamcommunity.com/id/klaus", SyncStatus.FAILED, new_account_name="Klaus"),
        _account_sync("76561198000000001", SyncStatus.RUNNING),
    )

    response = _post(client, f"/syncs/{failed}/retry")

    assert response.status_code == 201
    assert _syncs(connection)[-1] == (
        "https://steamcommunity.com/id/klaus", None, "Klaus", SyncTrigger.MANUAL, _user_id(connection, "tomas")
    )
    assert queue_control.starts == 1
    assert _post(client, f"/syncs/{failed}/retry").get_json()["response"]["code"] == "sync_active"
    assert _post(client, f"/syncs/{running}/retry").status_code == 409


@pytest.mark.usefixtures("queue_manager")
def test_import_game_queues_a_single_game_sync(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    _add(connection, make_game(620))

    response = _post(client, "/games/620/import")

    assert response.status_code == 201
    sync_id = response.get_json()["sync_id"]
    assert queue_control.games == [sync_id]
    with Session(connection) as session:
        sync = session.get_one(SyncRun, sync_id)
        assert (sync.kind, sync.app_id, sync.status, sync.trigger) == (
            SyncKind.GAME, 620, SyncStatus.WAITING, SyncTrigger.MANUAL
        )
    assert _post(client, "/games/620/import").get_json()["response"]["code"] == "sync_active"


@pytest.mark.usefixtures("queue_manager")
def test_import_game_knows_skipped_apps_and_games_that_failed(client: FlaskClient, connection: Connection) -> None:
    [sync_id, *_] = _add(
        connection,
        _account_sync("76561198000000001", SyncStatus.FINISHED),
        SkippedAppRow(app_id=500, reason=SkipReason.UNSUPPORTED_TYPE, achievement_count=0),
    )
    _add(connection, SyncFailedGame(sync_id=sync_id, app_id=501, reason="timeout"))

    assert _post(client, "/games/500/import").status_code == 201
    assert _post(client, "/games/501/import").status_code == 201
    assert _post(client, "/games/502/import").status_code == 404


@pytest.mark.usefixtures("queue_manager")
def test_import_game_without_the_queue_fails_the_sync(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    _add(connection, make_game(620))
    queue_control.unreachable = True

    response = _post(client, "/games/620/import")

    assert (response.status_code, response.get_json()["response"]["code"]) == (503, "queue_unreachable")
    with Session(connection) as session:
        [sync] = session.scalars(select(SyncRun).where(SyncRun.app_id == 620))
        assert (sync.status, sync.error) == (SyncStatus.FAILED, "the task queue was not reachable")


@pytest.mark.usefixtures("queue_manager")
def test_import_all_games_queues_one_sync(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl
) -> None:
    _add(connection, make_game(620), make_game(630), SkippedAppRow(app_id=1, reason=SkipReason.UNSUPPORTED_TYPE, achievement_count=0))

    effort = _get(client, "/games/import")
    assert effort["games"] == 2
    assert effort["seconds"] > 0

    response = _post(client, "/games/import")
    assert response.status_code == 201
    assert response.get_json()["sent"] is True
    assert queue_control.starts == 1
    [waiting] = _get(client, "/syncs/active")["waiting"]
    assert (waiting["sync_id"], waiting["kind"], waiting["account"], waiting["app_id"]) == (
        response.get_json()["sync_id"], "all_games", None, None
    )
    second = _post(client, "/games/import")
    assert second.status_code == 409
    assert second.get_json()["response"]["code"] == "sync_active"


@pytest.mark.usefixtures("queue_manager")
def test_players_by_name_with_games_and_the_next_scheduled_sync(client: FlaskClient, connection: Connection) -> None:
    finished = datetime(2026, 12, 1, 10, tzinfo=UTC)
    [bert, anna, *_] = _add(
        connection,
        PlayerAccount(platform=Platform.STEAM, external_id="76561198000000002", name="bert", display_name="B",
                      is_public=True, game_details_public=True),
        PlayerAccount(platform=Platform.STEAM, external_id="76561198000000001", name="Anna", display_name="A",
                      is_public=False, game_details_public=None),
        make_game(620),
        make_game(400),
    )
    _add(
        connection,
        OwnedGame(account_id=bert, app_id=620, playtime_minutes=5),
        OwnedGame(account_id=bert, app_id=400, playtime_minutes=0),
        _account_sync("76561198000000002", SyncStatus.FINISHED, account_id=bert, finished_at=finished - timedelta(days=1)),
        _account_sync("76561198000000002", SyncStatus.FINISHED, account_id=bert, finished_at=finished),
        _account_sync("76561198000000002", SyncStatus.FAILED, account_id=bert, finished_at=finished + timedelta(hours=1)),
    )

    response = client.get(f"{QUEUE}/accounts")

    assert response.status_code == 200
    [first, second] = response.get_json()
    assert (first["account_id"], first["visibility"], first["games"], first["next_sync_at"]) == (
        anna, "profile_private", 0, None
    )
    assert (second["account_id"], second["name"], second["external_id"], second["games"]) == (
        bert, "bert", "76561198000000002", 2
    )
    assert datetime.fromisoformat(second["next_sync_at"]) == finished + timedelta(hours=24)


def _fetched(game: Any, at: datetime) -> Any:
    game.last_fetched_at = at
    return game


@pytest.fixture
def queue_games(connection: Connection) -> None:
    """501 failed on its first import, 10 failed after its last import, 400 before it, 500 is skipped."""
    now = datetime.now(UTC)
    [sync_id, *_] = _add(
        connection,
        _account_sync("76561198000000001", SyncStatus.FINISHED, finished_at=now - timedelta(days=5)),
        _fetched(make_game(10, names={Language.ENGLISH: "Team Fortress Classic"}), now - timedelta(days=9)),
        _fetched(make_game(400, names={Language.ENGLISH: "Portal"}), now - timedelta(days=4)),
        _fetched(make_game(620, names={Language.ENGLISH: "Portal 2"}), now - timedelta(days=1)),
        SkippedAppRow(app_id=500, reason=SkipReason.UNSUPPORTED_TYPE, detail="dlc", achievement_count=3,
                   checked_at=now - timedelta(days=2)),
    )
    _add(
        connection,
        SyncFailedGame(sync_id=sync_id, app_id=501, reason="timeout"),
        SyncFailedGame(sync_id=sync_id, app_id=10, reason="schema missing"),
        SyncFailedGame(sync_id=sync_id, app_id=400, reason="old error"),
    )


@pytest.mark.usefixtures("queue_manager", "queue_games")
def test_games_with_achievements_are_stored_and_have_one_not_archived(client: FlaskClient, connection: Connection) -> None:
    # 500 of queue_games had achievements when it was skipped, but is not stored
    _add(
        connection,
        make_game(700, names={Language.ENGLISH: "Portal Stories"}, sets=[make_set(achievements=[make_achievement("WIN")])]),
        make_game(710, sets=[make_set(achievements=[make_achievement("OLD", archived=True)])]),
    )

    page = _games(client, "&achievements=1")

    assert [game["app_id"] for game in page["items"]] == [700]
    assert (page["total"], page["with_achievements"], page["all_games"]) == (1, 1, 7)
    assert _games(client, "&achievements=1&q=team")["items"] == []


@pytest.mark.usefixtures("queue_manager")
def test_games_with_missing_dates_leave_out_those_entered_in_full(client: FlaskClient, connection: Connection) -> None:
    _add(
        connection,
        make_game(700, sets=[make_set(achievements=[make_achievement("A"), make_achievement("OLD", archived=True)])]),
        make_game(710, sets=[make_set(achievements=[make_achievement("A"), make_achievement("B")])]),
        make_game(720),
    )
    [full, part] = _add(
        connection, *(AchievementUpdate(app_id=app_id, available_since=date(2026, 12, 1)) for app_id in (700, 710))
    )
    _add(
        connection,
        AchievementAvailableSince(app_id=700, api_name="A", update_id=full),
        # Archived: counts neither as entered nor as missing
        AchievementAvailableSince(app_id=700, api_name="OLD", update_id=full),
        AchievementAvailableSince(app_id=710, api_name="B", update_id=part),
    )

    page = _games(client)
    missing = _games(client, "&missing_dates=1")

    assert {game["app_id"]: (game["entered_dates"], game["achievements"]) for game in page["items"]} == {
        700: (1, 1), 710: (1, 2), 720: (0, 0)
    }
    assert (page["with_achievements"], page["with_missing_dates"]) == (2, 1)
    assert ([game["app_id"] for game in missing["items"]], missing["total"]) == ([710], 1)


@pytest.mark.usefixtures("queue_manager")
def test_an_unlock_before_the_entered_day_makes_the_date_doubtful(client: FlaskClient, connection: Connection) -> None:
    # Nobody has UNUSED; a private account counts too
    names_of = {700: ("EARLY", "SAME_DAY", "UNUSED"), 710: ("LATER",)}
    [private, *_] = _add(
        connection,
        _account("76561198000000002", "Private", is_public=False, game_details_public=None),
        *(make_game(app_id, sets=[make_set(achievements=[make_achievement(name) for name in api_names])])
          for app_id, api_names in names_of.items()),
    )
    updates = dict(zip(
        names_of,
        _add(connection, *(AchievementUpdate(app_id=app_id, available_since=date(2026, 12, 2)) for app_id in names_of)),
        strict=True,
    ))
    unlocked_at = {
        "EARLY": datetime(2026, 12, 1, 23, 59, tzinfo=UTC),
        "SAME_DAY": datetime(2026, 12, 2, tzinfo=UTC),
        "LATER": datetime(2026, 12, 3, tzinfo=UTC),
    }
    app_ids = {name: app_id for app_id, api_names in names_of.items() for name in api_names}
    _add(
        connection,
        *(OwnedGame(account_id=private, app_id=app_id, playtime_minutes=0) for app_id in names_of),
        *(AchievementAvailableSince(app_id=app_id, api_name=name, update_id=updates[app_id]) for name, app_id in app_ids.items()),
    )
    _add(connection, *(UnlockedAchievement(account_id=private, app_id=app_ids[name], api_name=name, unlocked_at=moment)
                       for name, moment in unlocked_at.items()))

    page = _games(client, "&doubtful_dates=1")

    assert [(game["app_id"], game["doubtful_dates"], game["entered_dates"]) for game in page["items"]] == [(700, 1, 3)]
    assert (page["total"], page["with_doubtful_dates"], page["with_missing_dates"]) == (1, 1, 0)


def _games(client: FlaskClient, query: str = "") -> dict[str, Any]:
    response = client.get(f"{QUEUE}/games?lang=english{query}")
    assert response.status_code == 200
    return response.get_json()


@pytest.mark.usefixtures("queue_manager", "queue_games")
def test_games_the_longest_unfetched_first_with_their_problems(client: FlaskClient) -> None:
    page = _games(client)

    assert (page["total"], page["all_games"], page["with_problems"], page["page"]) == (5, 5, 3, 1)
    assert [(game["app_id"], game["name"], game["problem"]) for game in page["items"]] == [
        (501, None, {"kind": "failed", "reason": "timeout", "detail": None}),
        (10, "Team Fortress Classic", {"kind": "failed", "reason": "schema missing", "detail": None}),
        (400, "Portal", None),
        (500, None, {"kind": "skipped", "reason": "unsupported_type", "detail": "dlc"}),
        (620, "Portal 2", None),
    ]
    assert page["items"][0]["fetched_at"] is None
    assert [game["achievements"] for game in page["items"]][2:4] == [0, 3]


@pytest.mark.usefixtures("queue_manager")
def test_a_later_fetch_of_the_percentages_settles_only_a_failed_one(client: FlaskClient, connection: Connection) -> None:
    now = datetime.now(UTC)
    games = [make_game(app_id) for app_id in (10, 20, 30)]
    for game, checked_days_ago in zip(games, (1, 3, 1), strict=True):
        game.last_fetched_at = now - timedelta(days=9)
        game.percentages_checked_at = now - timedelta(days=checked_days_ago)
    [import_id, percentages_id, *_] = _add(
        connection,
        _account_sync("76561198000000001", SyncStatus.FINISHED, finished_at=now - timedelta(days=4)),
        SyncRun(kind=SyncKind.PERCENTAGES, status=SyncStatus.FINISHED, trigger=SyncTrigger.SCHEDULE,
                finished_at=now - timedelta(days=2)),
        *games,
    )
    _add(
        connection,
        SyncFailedGame(sync_id=percentages_id, app_id=10, reason="percentages"),
        SyncFailedGame(sync_id=percentages_id, app_id=20, reason="percentages"),
        # The import failed before, the percentages too, but only these were fetched since
        SyncFailedGame(sync_id=import_id, app_id=30, reason="import"),
        SyncFailedGame(sync_id=percentages_id, app_id=30, reason="percentages"),
    )

    problems = {game["app_id"]: game["problem"]["reason"] for game in _games(client, "&problems=1")["items"]}
    assert problems == {20: "percentages", 30: "import"}


@pytest.mark.usefixtures("queue_manager", "queue_games")
@pytest.mark.parametrize(
    ("query", "app_ids", "total"),
    [
        ("&problems=1", [501, 10, 500], 3),
        ("&q=portal", [400, 620], 2),
        ("&q=%20Portal%202%20", [620], 1),
        ("&q=10", [10], 1),
        ("&q=portal&problems=1", [], 0),
        ("&page=2&page_size=2", [400, 500], 5),
    ],
)
def test_games_search_filter_and_pages(client: FlaskClient, query: str, app_ids: list[int], total: int) -> None:
    page = _games(client, query)

    assert [game["app_id"] for game in page["items"]] == app_ids
    assert (page["total"], page["all_games"], page["with_problems"]) == (total, 5, 3)


def _account(external_id: str, name: str, **values: Any) -> PlayerAccount:
    return PlayerAccount(platform=Platform.STEAM, external_id=external_id, name=name, display_name=name, **values)


EARLY: Final = datetime(2026, 10, 1, tzinfo=UTC)
LATE: Final = datetime(2026, 11, 1, tzinfo=UTC)


def _hidden_data(connection: Connection) -> dict[str, int]:
    """Shown owns 620; the hidden accounts own 620 and 400; 700 belongs to nobody. Returns the account ids by name."""
    [shown, private, hidden, unknown, empty, *_] = _add(
        connection,
        _account("76561198000000001", "Shown", is_public=True, game_details_public=True),
        _account("76561198000000002", "Private", is_public=False, game_details_public=None, hidden_since=LATE),
        _account("76561198000000003", "Hidden", is_public=True, game_details_public=False, hidden_since=EARLY,
                 visibility_checked_at=LATE),
        _account("76561198000000004", "Unknown", is_public=True, game_details_public=None),
        _account("76561198000000005", "Empty", is_public=False, game_details_public=None, hidden_since=EARLY),
        make_game(620, sets=[make_set(achievements=[make_achievement("WIN"), make_achievement("LOSE")])]),
        make_game(400, names={Language.ENGLISH: "Zeta"}),
        make_game(700, names={Language.ENGLISH: "Alpha"}, sets=[make_set(achievements=[make_achievement("A")])]),
    )
    owned = [OwnedGame(account_id=account, app_id=app, playtime_minutes=0)
             for account, app in ((shown, 620), (private, 620), (hidden, 620), (hidden, 400), (unknown, 400))]
    unlocks = [UnlockedAchievement(account_id=account, app_id=620, api_name=api_name, unlocked_at=None)
               for account, api_name in ((shown, "WIN"), (hidden, "WIN"), (hidden, "LOSE"), (private, "WIN"))]
    _add(connection, *owned, *unlocks)
    return {"shown": shown, "private": private, "hidden": hidden, "unknown": unknown, "empty": empty}


@pytest.mark.usefixtures("queue_manager")
def test_hidden_data_counts_what_is_stored_of_accounts_that_hide_their_games(
    client: FlaskClient, connection: Connection
) -> None:
    ids = _hidden_data(connection)

    response = client.get(f"{QUEUE}/hidden-data")

    assert response.status_code == 200
    body = response.get_json()
    rows = [(row["account_id"], row["visibility"], row["unlocks"]) for row in body["accounts"]]
    assert rows == [(ids["hidden"], "game_details_hidden", 2), (ids["private"], "profile_private", 1),
                    (ids["unknown"], "unknown", 0)]
    assert datetime.fromisoformat(body["accounts"][0]["hidden_since"]) == EARLY
    assert datetime.fromisoformat(body["accounts"][0]["visibility_checked_at"]) == LATE
    # 400 only the hidden accounts own, 700 nobody; which accounts these are only admin sees
    orphans = [(game["app_id"], game["name"], game["achievements"], game["hidden_owners"], game["hidden_owner_ids"])
               for game in body["orphans"]]
    assert orphans == [(400, "Zeta", 0, 2, None), (700, "Alpha", 1, 0, None)]


def test_hidden_data_tells_admin_who_owns_the_orphans(
    client: FlaskClient, connection: Connection, add_user: AddUser, login: Login
) -> None:
    add_user("georg", roles=[RoleName.ADMIN])
    assert login("georg", PASSWORD).status_code == 200
    ids = _hidden_data(connection)

    response = client.get(f"{QUEUE}/hidden-data")

    assert response.status_code == 200
    owners = {game["app_id"]: game["hidden_owner_ids"] for game in response.get_json()["orphans"]}
    assert owners == {400: sorted([ids["hidden"], ids["unknown"]]), 700: []}


def _tied_account(connection: Connection) -> tuple[int, int]:
    """Ada owns 620 with an unlock, is in "Koop" with Bob and linked by tomas; a finished sync of hers. Ids of Ada and Bob."""
    tomas = _user_id(connection, "tomas")
    [ada, bob, _, koop, solo] = _add(
        connection,
        _account("76561198000000001", "Ada", is_public=True, game_details_public=True),
        _account("76561198000000002", "Bob", is_public=True, game_details_public=True),
        make_game(620, sets=[make_set(achievements=[make_achievement("WIN")])]),
        AccountGroup(name="Koop", created_by=tomas),
        AccountGroup(name="Solo", created_by=tomas),
    )
    _add(
        connection,
        OwnedGame(account_id=ada, app_id=620, playtime_minutes=0),
        UnlockedAchievement(account_id=ada, app_id=620, api_name="WIN", unlocked_at=None),
        AccountGroupMember(group_id=koop, account_id=ada),
        AccountGroupMember(group_id=koop, account_id=bob),
        AccountGroupMember(group_id=solo, account_id=ada),
        WebUserLinkedAccount(web_user_id=tomas, account_id=ada),
        _account_sync("76561198000000001", SyncStatus.FINISHED, account_id=ada, finished_at=datetime.now(UTC)),
    )
    return ada, bob


@pytest.mark.usefixtures("queue_manager")
def test_account_ties_name_what_goes_with_the_account(client: FlaskClient, connection: Connection) -> None:
    ada, _ = _tied_account(connection)

    response = client.get(f"{QUEUE}/accounts/{ada}/ties")

    assert response.status_code == 200
    ties = response.get_json()
    assert (ties["name"], ties["games"], ties["unlocks"], ties["linked_by"]) == ("Ada", 1, 1, ["tomas"])
    assert [(group["name"], group["members"]) for group in ties["groups"]] == [("Koop", 2), ("Solo", 1)]
    assert client.get(f"{QUEUE}/accounts/{2**31}/ties").status_code == 404


@pytest.mark.usefixtures("queue_manager")
def test_deleting_an_account_takes_what_is_stored_of_it(client: FlaskClient, connection: Connection) -> None:
    ada, bob = _tied_account(connection)

    response = client.delete(f"{QUEUE}/accounts/{ada}", headers={"X-XSRF-Token": csrf_token(client)})

    assert response.status_code == 204
    with Session(connection) as session:
        assert session.scalars(select(PlayerAccount.id)).all() == [bob]
        assert session.scalars(select(OwnedGame.account_id)).all() == []
        assert session.scalars(select(UnlockedAchievement.account_id)).all() == []
        assert session.scalars(select(AccountGroupMember.account_id)).all() == [bob]
        assert session.scalars(select(WebUserLinkedAccount.account_id)).all() == []
        assert session.execute(select(SyncRun.account_id, SyncRun.external_id)).all() == [(None, "76561198000000001")]
        assert session.scalars(select(AccountGroup.name).order_by(AccountGroup.name)).all() == ["Koop", "Solo"]
    assert client.delete(f"{QUEUE}/accounts/{ada}", headers={"X-XSRF-Token": csrf_token(client)}).status_code == 404


@pytest.mark.usefixtures("queue_manager")
def test_deleting_an_account_waits_for_its_sync_and_a_fresh_login(client: FlaskClient, connection: Connection) -> None:
    [ada] = _add(connection, _account("76561198000000001", "Ada", is_public=True, game_details_public=True))
    [sync] = _add(connection, _account_sync("76561198000000001", SyncStatus.WAITING, account_id=ada))
    headers = {"X-XSRF-Token": csrf_token(client)}

    response = client.delete(f"{QUEUE}/accounts/{ada}", headers=headers)
    assert (response.status_code, response.get_json()["response"]["code"]) == (409, "sync_active")

    _post(client, f"/syncs/{sync}/cancel")
    with client.session_transaction() as session:
        session["fs_paa"] = time.time() - 3600
    response = client.delete(f"{QUEUE}/accounts/{ada}", headers=headers)
    assert (response.status_code, response.get_json()["response"]["code"]) == (403, "reauth_required")
    with Session(connection) as session:
        assert session.scalars(select(PlayerAccount.id)).all() == [ada]


@pytest.mark.usefixtures("queue_manager")
def test_deleting_orphans_takes_only_games_nobody_owns(client: FlaskClient, connection: Connection) -> None:
    ids = _hidden_data(connection)
    headers = {"X-XSRF-Token": csrf_token(client)}

    response = client.delete(f"{QUEUE}/orphans", headers=headers)

    assert (response.status_code, response.get_json()) == (200, {"deleted": 1})
    with Session(connection) as session:
        # 700 was owned by nobody; 400 by hidden accounts only, which keep it
        assert session.scalars(select(Game.app_id).order_by(Game.app_id)).all() == [400, 620]
        assert session.scalars(select(OwnedGame.app_id).where(OwnedGame.account_id == ids["hidden"])).all() != []
    assert client.delete(f"{QUEUE}/orphans", headers=headers).get_json() == {"deleted": 0}


@pytest.mark.usefixtures("queue_manager")
def test_deleting_orphans_needs_a_fresh_login(client: FlaskClient, connection: Connection) -> None:
    _hidden_data(connection)
    with client.session_transaction() as session:
        session["fs_paa"] = time.time() - 3600

    response = client.delete(f"{QUEUE}/orphans", headers={"X-XSRF-Token": csrf_token(client)})

    assert (response.status_code, response.get_json()["response"]["code"]) == (403, "reauth_required")
    with Session(connection) as session:
        assert session.scalars(select(Game.app_id).order_by(Game.app_id)).all() == [400, 620, 700]
