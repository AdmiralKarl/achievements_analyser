"""The queue area (T15): what the task queue does, and what can be started or stopped there."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Optional

from flask import Blueprint
from sqlalchemy.orm import Session

from achievements_analyser.database.queue_repository import QueueRepository
from achievements_analyser.dto.queue import QueueOverview, QueueWorker, SteamCalls
from achievements_analyser.queue_control import QueueControl, QueueUnreachableError
from achievements_analyser.rate_limit import RateLimitError, RateLimitMonitor
from achievements_analyser.task_queue import names
from achievements_analyser.web.params import language_param
from achievements_analyser.web.security import API_PREFIX


@dataclass(frozen=True)
class QueueBackends:
    """Built by the composition root; tests pass fakes."""

    control: QueueControl
    rate_limits: RateLimitMonitor


def queue_blueprint(session: Callable[[], Session], backends: QueueBackends) -> Blueprint:
    blueprint = Blueprint("queue", __name__, url_prefix=f"{API_PREFIX}/admin/queue")

    @blueprint.get("/overview")
    def overview() -> dict[str, Any]:
        workers, waiting = _queue_state(backends.control)
        return QueueOverview(
            workers=workers,
            waiting_tasks=waiting,
            steam=_steam_calls(backends.rate_limits),
            last_day=QueueRepository(session()).last_day(),
        ).to_json()

    @blueprint.get("/syncs/active")
    def active_syncs() -> dict[str, Any]:
        return QueueRepository(session()).active_syncs(language_param()).to_json()

    @blueprint.get("/syncs/ended")
    def ended_syncs() -> list[dict[str, Any]]:
        return [sync.to_json() for sync in QueueRepository(session()).ended_syncs(language_param())]

    return blueprint


def _queue_state(control: QueueControl) -> tuple[Optional[list[QueueWorker]], Optional[dict[str, int]]]:
    try:
        workers, waiting = control.workers(), control.waiting_tasks()
    except QueueUnreachableError:
        return None, None
    # An optional worker for the interactive queue alone is not shown (PLAN.md T15)
    main = [
        QueueWorker(name=worker.name, queues=list(worker.queues), busy=worker.busy, slots=worker.slots)
        for worker in workers
        if names.QUEUE_BACKGROUND in worker.queues
    ]
    return main, waiting


def _steam_calls(rate_limits: RateLimitMonitor) -> Optional[SteamCalls]:
    try:
        usage = rate_limits.usage()
    except RateLimitError:
        return None
    cooldown_until = datetime.now(UTC) + timedelta(seconds=usage.cooldown_seconds) if usage.cooldown_seconds else None
    return SteamCalls(calls_today=usage.calls_today, daily_warning=usage.daily_warning, cooldown_until=cooldown_until)
