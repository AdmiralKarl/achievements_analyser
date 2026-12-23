"""The queue area: what the task queue does, and what can be started or stopped there."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final, Optional

from flask import Blueprint, request
from flask_security import current_user
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.queue_dto import (
    AllGamesEffort,
    OrphansDeleted,
    QueueGameQuery,
    QueueOverview,
    QueueWorker,
    QueueWorkers,
    SteamCalls,
    SyncQueued,
)
from achievements_analyser.core.queue_control import QueueControl, QueueUnreachableError
from achievements_analyser.core.rate_limit import RateLimitError, RateLimitMonitor
from achievements_analyser.core.stores import ChangedMeanwhileError, SyncActiveError
from achievements_analyser.database.repositories.database_size_repository import DatabaseSizeRepository
from achievements_analyser.database.repositories.queue_repository import QueueRepository
from achievements_analyser.database.repositories.sync_repository import SyncRepository
from achievements_analyser.database.transactions import RequestTransactions
from achievements_analyser.services.queue_admin_service import (
    AccountKnownError,
    InvalidAccountNameError,
    InvalidProfileError,
    QueueAdminService,
    QueuedSync,
    SyncEndedError,
    UnknownAccountError,
    UnknownAppError,
    UnknownSyncError,
)
from achievements_analyser.task_queue import names
from achievements_analyser.web.auth.access import is_admin
from achievements_analyser.web.auth.security import require_fresh_login
from achievements_analyser.web.errors import ApiError, ErrorCode
from achievements_analyser.web.params import MAX_ID, body_value, flag_param, language_param, page_params, search_param
from achievements_analyser.web.paths import API_PREFIX

GAMES_PAGE_SIZE: Final = 25
GAMES_MAX_PAGE_SIZE: Final = 100
# The browser asks from 3 characters on; a whole app id may be shorter (e.g. 10)
GAMES_SEARCH_MIN_LENGTH: Final = 1
GAMES_SEARCH_MAX_LENGTH: Final = 100


@dataclass(frozen=True)
class QueueBackends:
    """Built by the composition root; tests pass fakes."""

    control: QueueControl
    rate_limits: RateLimitMonitor


def admin_queue_blueprint(
    session: Callable[[], Session], backends: QueueBackends, sync_interval: timedelta, calls_per_second: float
) -> Blueprint:
    """`sync_interval`: how often the schedule syncs an account (sync.interval_hours).
    `calls_per_second`: the limit for calls to Steam (steam.calls_per_second)."""
    blueprint = Blueprint("admin_queue", __name__, url_prefix=f"{API_PREFIX}/admin/queue")

    def admin() -> QueueAdminService:
        return QueueAdminService(RequestTransactions(session, SyncRepository), backends.control, calls_per_second)

    @blueprint.get("/overview")
    def overview() -> dict[str, Any]:
        return QueueOverview(
            steam=_steam_calls(backends.rate_limits), last_day=QueueRepository(session()).last_day()
        ).to_json()

    @blueprint.get("/workers")
    def workers() -> dict[str, Any]:
        # Apart from the overview: without a cached answer, asking the workers takes seconds
        return _queue_state(backends.control).to_json()

    @blueprint.get("/database-size")
    def database_size() -> dict[str, Any]:
        # Apart from the overview, which the browser asks for every few seconds: the size changes slowly
        return DatabaseSizeRepository(session()).database_size().to_json()

    @blueprint.get("/syncs/active")
    def active_syncs() -> dict[str, Any]:
        return QueueRepository(session()).active_syncs(language_param()).to_json()

    @blueprint.get("/syncs/ended")
    def ended_syncs() -> list[dict[str, Any]]:
        return [sync.to_json() for sync in QueueRepository(session()).ended_syncs(language_param())]

    @blueprint.get("/accounts")
    def players() -> list[dict[str, Any]]:
        return [player.to_json() for player in QueueRepository(session()).players(sync_interval)]

    @blueprint.get("/hidden-data")
    def hidden_data() -> dict[str, Any]:
        return QueueRepository(session()).hidden_data(language_param(), with_owners=is_admin()).to_json()

    @blueprint.get("/games")
    def games() -> dict[str, Any]:
        language = language_param()
        page, page_size = page_params(GAMES_PAGE_SIZE, GAMES_MAX_PAGE_SIZE)
        searched = request.args.get("q", "").strip() != ""
        query = QueueGameQuery(
            text=search_param("q", GAMES_SEARCH_MIN_LENGTH, GAMES_SEARCH_MAX_LENGTH) if searched else None,
            problems_only=flag_param("problems"),
            achievements_only=flag_param("achievements"),
            missing_dates_only=flag_param("missing_dates"),
            doubtful_dates_only=flag_param("doubtful_dates"),
            page=page,
            page_size=page_size,
        )
        return QueueRepository(session()).games(language, query).to_json()

    @blueprint.delete("/orphans")
    def delete_orphans() -> dict[str, Any]:
        # Can take many games at once, and fetching them again takes long
        require_fresh_login()
        try:
            deleted = admin().delete_unowned_games()
        except ChangedMeanwhileError:
            raise ApiError(409, ErrorCode.CHANGED_MEANWHILE) from None
        return OrphansDeleted(deleted=deleted).to_json()

    @blueprint.post("/accounts")
    def add_account() -> tuple[dict[str, Any], int]:
        profile, name = body_value("profile", str), body_value("name", str)
        try:
            queued = admin().add_account(current_user.id, profile, name)
        except InvalidProfileError:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "profile"}) from None
        except InvalidAccountNameError:
            raise ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "name"}) from None
        except AccountKnownError as error:
            details = {"account_id": str(error.account.account_id), "name": error.account.name}
            raise ApiError(409, ErrorCode.ACCOUNT_KNOWN, details) from None
        except SyncActiveError:
            raise ApiError(409, ErrorCode.SYNC_ACTIVE) from None
        return _queued(queued), 201

    @blueprint.get("/accounts/<int:account_id>/ties")
    def account_ties(account_id: int) -> dict[str, Any]:
        ties = QueueRepository(session()).account_ties(_account_id(account_id))
        if ties is None:
            raise ApiError(404, ErrorCode.NOT_FOUND)
        return ties.to_json()

    @blueprint.delete("/accounts/<int:account_id>")
    def delete_account(account_id: int) -> tuple[str, int]:
        # Takes everything stored of a player; a new sync would take long to fetch it again
        require_fresh_login()
        try:
            admin().delete_account(_account_id(account_id))
        except UnknownAccountError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        except SyncActiveError:
            raise ApiError(409, ErrorCode.SYNC_ACTIVE) from None
        return "", 204

    @blueprint.post("/accounts/<int:account_id>/sync")
    def sync_account(account_id: int) -> tuple[dict[str, Any], int]:
        try:
            queued = admin().sync_account(current_user.id, account_id)
        except UnknownAccountError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        except SyncActiveError:
            raise ApiError(409, ErrorCode.SYNC_ACTIVE) from None
        return _queued(queued), 201

    @blueprint.post("/syncs/<int:sync_id>/cancel")
    def cancel_sync(sync_id: int) -> tuple[str, int]:
        try:
            admin().cancel(sync_id)
        except UnknownSyncError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        except SyncEndedError:
            raise ApiError(409, ErrorCode.SYNC_ENDED) from None
        return "", 204

    @blueprint.post("/syncs/<int:sync_id>/retry")
    def retry_sync(sync_id: int) -> tuple[dict[str, Any], int]:
        try:
            queued = admin().retry(current_user.id, sync_id)
        except (UnknownSyncError, UnknownAccountError):
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        except SyncActiveError:
            raise ApiError(409, ErrorCode.SYNC_ACTIVE) from None
        except QueueUnreachableError:
            raise ApiError(503, ErrorCode.QUEUE_UNREACHABLE) from None
        return _queued(queued), 201

    @blueprint.get("/games/import")
    def all_games_effort() -> dict[str, Any]:
        effort = admin().all_games_effort()
        return AllGamesEffort(games=effort.games, seconds=effort.seconds).to_json()

    @blueprint.post("/games/import")
    def import_all_games() -> tuple[dict[str, Any], int]:
        try:
            queued = admin().import_all_games(current_user.id)
        except SyncActiveError:
            raise ApiError(409, ErrorCode.SYNC_ACTIVE) from None
        return _queued(queued), 201

    @blueprint.post("/games/<int:app_id>/import")
    def import_game(app_id: int) -> tuple[dict[str, Any], int]:
        try:
            queued = admin().import_game(current_user.id, app_id)
        except UnknownAppError:
            raise ApiError(404, ErrorCode.NOT_FOUND) from None
        except SyncActiveError:
            raise ApiError(409, ErrorCode.SYNC_ACTIVE) from None
        except QueueUnreachableError:
            raise ApiError(503, ErrorCode.QUEUE_UNREACHABLE) from None
        return _queued(queued), 201

    return blueprint


def _account_id(account_id: int) -> int:
    # A larger id would make the query fail instead of finding nothing
    if account_id > MAX_ID:
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return account_id


def _queued(queued: QueuedSync) -> dict[str, Any]:
    return SyncQueued(sync_id=queued.sync_id, sent=queued.sent).to_json()


def _queue_state(control: QueueControl) -> QueueWorkers:
    try:
        workers, waiting = control.workers(), control.waiting_tasks()
    except QueueUnreachableError:
        return QueueWorkers(workers=None, waiting_tasks=None)
    # An optional worker for the interactive queue alone is not shown
    main = [
        QueueWorker(name=worker.name, queues=list(worker.queues), busy=worker.busy, slots=worker.slots)
        for worker in workers
        if names.QUEUE_BACKGROUND in worker.queues
    ]
    return QueueWorkers(workers=main, waiting_tasks=waiting)


def _steam_calls(rate_limits: RateLimitMonitor) -> Optional[SteamCalls]:
    try:
        usage = rate_limits.usage()
    except RateLimitError:
        return None
    cooldown_until = datetime.now(UTC) + timedelta(seconds=usage.cooldown_seconds) if usage.cooldown_seconds else None
    return SteamCalls(calls_today=usage.calls_today, daily_warning=usage.daily_warning, cooldown_until=cooldown_until)
