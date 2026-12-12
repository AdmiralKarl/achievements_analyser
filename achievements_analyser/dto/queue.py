"""The queue area (T15)."""

from datetime import datetime
from typing import Annotated, Optional

from msgspec import Meta

from achievements_analyser.dto.base import ApiDto


class QueueWorker(ApiDto, frozen=True):
    name: str
    queues: list[str]
    busy: Annotated[int, Meta(description="tasks it runs now")]
    slots: Annotated[int, Meta(description="tasks it can run at once")]


class SteamCalls(ApiDto, frozen=True):
    calls_today: Annotated[int, Meta(description="since midnight UTC")]
    daily_warning: Annotated[int, Meta(description="from the config file; nothing stops there")]
    cooldown_until: Annotated[Optional[datetime], Meta(description="no call to Steam before, e.g. after a 429")]


class EndedSyncCounts(ApiDto, frozen=True):
    ended: int
    with_failed_games: Annotated[int, Meta(description="finished, but some games failed")]
    failed: Annotated[int, Meta(description="failed or aborted; cancelled ones are neither")]


class QueueOverview(ApiDto, frozen=True):
    workers: Annotated[
        Optional[list[QueueWorker]],
        Meta(description="the workers that answer and take account syncs; null if the queue cannot be reached"),
    ]
    waiting_tasks: Annotated[
        Optional[dict[str, int]], Meta(description="per queue, not yet taken by a worker; null as for workers")
    ]
    steam: Annotated[Optional[SteamCalls], Meta(description="null if the rate limit cannot be read")]
    last_day: Annotated[EndedSyncCounts, Meta(description="syncs that ended in the last 24 hours")]
