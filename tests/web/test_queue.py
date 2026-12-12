"""/api/admin/queue against the PostgreSQL test container, with fakes of the queue and the rate limit."""

from datetime import UTC, datetime, timedelta
from typing import Any, Final

import pytest
from flask.testing import FlaskClient
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from achievements_analyser.database.sync_models import SyncRun
from achievements_analyser.database.user_models import RoleName
from achievements_analyser.queue_control import WorkerState
from achievements_analyser.rate_limit import RateLimitUsage
from achievements_analyser.sync_enums import SyncKind, SyncStatus, SyncTrigger
from achievements_analyser.task_queue import names
from tests.fakes import FakeQueueControl, FakeRateLimitMonitor
from tests.web.web_testing import PASSWORD, AddUser, Login

pytestmark = pytest.mark.db

QUEUE: Final = "/api/admin/queue"
MAIN: Final = WorkerState("worker@main", (names.QUEUE_BACKGROUND, names.QUEUE_INTERACTIVE), busy=3, slots=4)
SMALL: Final = WorkerState("worker@interactive", (names.QUEUE_INTERACTIVE,), busy=0, slots=2)


@pytest.fixture
def queue_manager(add_user: AddUser, login: Login) -> None:
    add_user("tomas", roles=[RoleName.QUEUE_MANAGER])
    assert login("tomas", PASSWORD).status_code == 200


def _overview(client: FlaskClient) -> dict[str, Any]:
    response = client.get(f"{QUEUE}/overview")
    assert response.status_code == 200
    return response.get_json()


def _ended(connection: Connection, status: SyncStatus, ago: timedelta, failed: int = 0) -> None:
    with Session(connection, join_transaction_mode="create_savepoint") as session:
        session.add(SyncRun(
            kind=SyncKind.ACCOUNT, external_id="76561198000000001", status=status,
            trigger=SyncTrigger.SCHEDULE, finished_at=datetime.now(UTC) - ago, failed=failed,
        ))
        session.commit()


@pytest.mark.usefixtures("queue_manager")
def test_overview_shows_the_main_workers_the_queues_steam_and_the_last_day(
    client: FlaskClient, connection: Connection, queue_control: FakeQueueControl, rate_limits: FakeRateLimitMonitor
) -> None:
    queue_control.worker_states = (MAIN, SMALL)
    queue_control.waiting = {names.QUEUE_BACKGROUND: 108, names.QUEUE_INTERACTIVE: 0}
    rate_limits.current = RateLimitUsage(calls_today=12_430, daily_warning=80_000, cooldown_seconds=240)
    _ended(connection, SyncStatus.FINISHED, timedelta(hours=1))
    _ended(connection, SyncStatus.FINISHED, timedelta(hours=2), failed=2)
    _ended(connection, SyncStatus.ABORTED, timedelta(hours=3))
    _ended(connection, SyncStatus.CANCELLED, timedelta(hours=4))
    _ended(connection, SyncStatus.FAILED, timedelta(hours=25))

    overview = _overview(client)

    assert overview["workers"] == [
        {"name": "worker@main", "queues": ["background", "interactive"], "busy": 3, "slots": 4}
    ]
    assert overview["waiting_tasks"] == {"background": 108, "interactive": 0}
    assert overview["last_day"] == {"ended": 4, "with_failed_games": 1, "failed": 1}
    steam = overview["steam"]
    assert (steam["calls_today"], steam["daily_warning"]) == (12_430, 80_000)
    cooldown = datetime.fromisoformat(steam["cooldown_until"]) - datetime.now(UTC)
    assert timedelta(seconds=230) < cooldown <= timedelta(seconds=240)


@pytest.mark.usefixtures("queue_manager")
def test_overview_without_redis_says_so_instead_of_failing(
    client: FlaskClient, queue_control: FakeQueueControl, rate_limits: FakeRateLimitMonitor
) -> None:
    queue_control.unreachable = True
    rate_limits.current = None

    overview = _overview(client)

    assert (overview["workers"], overview["waiting_tasks"], overview["steam"]) == (None, None, None)


@pytest.mark.usefixtures("queue_manager")
def test_without_a_cooldown_there_is_no_end(client: FlaskClient) -> None:
    assert _overview(client)["steam"]["cooldown_until"] is None
