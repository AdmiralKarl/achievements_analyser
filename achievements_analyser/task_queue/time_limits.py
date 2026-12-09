"""How long a task may run. Together with the retries this must stay below VISIBILITY_TIMEOUT_SECONDS."""

from dataclasses import dataclass
from typing import Final

from achievements_analyser.crawler.steam_http import SteamHttp
from achievements_analyser.game_enums import Language
from achievements_analyser.game_import import GameImportService
from achievements_analyser.redis_rate_limit import RedisTokenBucket
from achievements_analyser.task_queue.celery_config import DEFAULT_SOFT_TIME_LIMIT_SECONDS, DEFAULT_TIME_LIMIT_SECONDS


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
