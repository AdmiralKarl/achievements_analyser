"""How long a task may run. Together with the retries this must stay below VISIBILITY_TIMEOUT_SECONDS."""

from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from achievements_analyser.core.game_enums import Language
from achievements_analyser.crawler.steam_account_client import SteamAccountClient
from achievements_analyser.crawler.steam_http import SteamHttp
from achievements_analyser.services.account_sync_service import AccountSyncService
from achievements_analyser.services.game_import_service import GameImportService
from achievements_analyser.task_queue.celery_config import DEFAULT_SOFT_TIME_LIMIT_SECONDS, DEFAULT_TIME_LIMIT_SECONDS
from achievements_analyser.task_queue.redis_token_bucket import RedisTokenBucket
from achievements_analyser.task_queue.steam_task import SteamTask


@dataclass(frozen=True, slots=True)
class TimeLimits:
    # SoftTimeLimitExceeded is raised in the task; at the hard limit the worker process is killed
    soft_seconds: int
    hard_seconds: int


class TaskTimeLimits:
    DEFAULT: Final = TimeLimits(soft_seconds=DEFAULT_SOFT_TIME_LIMIT_SECONDS, hard_seconds=DEFAULT_TIME_LIMIT_SECONDS)
    # Time between soft and hard limit, to log and give up cleanly
    HARD_MARGIN_SECONDS: Final = 60
    # The transactions of import_game around the Steam calls
    DATABASE_SECONDS: Final = 60
    # On top of the longest silence, before a sync counts as stalled
    STALLED_MARGIN_SECONDS: Final = 600

    @classmethod
    def worst_steam_call_seconds(cls) -> float:
        """Waiting for a token, then the request itself."""
        return RedisTokenBucket.MAX_WAIT_SECONDS + SteamHttp.TIMEOUT

    @classmethod
    def import_game(cls, languages: int = len(Language)) -> TimeLimits:
        """Grows with the languages: a full import calls Steam a few times per language."""
        calls = GameImportService.API_CALLS_PER_LANGUAGE * languages
        needed = int(calls * cls.worst_steam_call_seconds()) + cls.DATABASE_SECONDS
        soft = max(cls.DEFAULT.soft_seconds, needed)
        return TimeLimits(soft_seconds=soft, hard_seconds=soft + cls.HARD_MARGIN_SECONDS)

    @classmethod
    def fetch_account(cls) -> TimeLimits:
        """Every call of fetch_account, the probe for the game details included."""
        calls = AccountSyncService.FETCH_ACCOUNT_CALLS + SteamAccountClient.PROBE_CALLS
        soft = max(cls.DEFAULT.soft_seconds, int(calls * cls.worst_steam_call_seconds()))
        return TimeLimits(soft_seconds=soft, hard_seconds=soft + cls.HARD_MARGIN_SECONDS)

    @classmethod
    def longest_silence_seconds(cls) -> int:
        """How long a task of a sync may run without noting progress: every attempt up to the soft limit of the
        longest task, and the countdowns in between. At the soft limit a game task gives up and counts as failed."""
        soft = max(cls.DEFAULT.soft_seconds, cls.import_game().soft_seconds, cls.fetch_account().soft_seconds)
        countdowns = sum(SteamTask.retry_delay(retries) for retries in range(SteamTask.MAX_RETRIES))
        return (SteamTask.MAX_RETRIES + 1) * soft + countdowns

    @classmethod
    def stalled_after(cls) -> timedelta:
        """A running sync without progress for this long is aborted."""
        return timedelta(seconds=cls.longest_silence_seconds() + cls.STALLED_MARGIN_SECONDS)
