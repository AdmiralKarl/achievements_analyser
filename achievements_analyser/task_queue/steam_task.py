"""Base class of all tasks: Steam errors are retried a few times, then the task gives up."""

from typing import Any, Final, NoReturn

from celery import Task
from celery.exceptions import SoftTimeLimitExceeded

from achievements_analyser.crawler.steam_http import SteamApiError


class SteamTask(Task[..., Any]):
    """A game task passes GAME_ERRORS to failure_reason, any other task TRANSIENT_ERRORS to retry_or_raise."""

    # Network, Steam's 5xx and 429, no rate limit token in time. The other platform errors are final answers.
    TRANSIENT_ERRORS: Final = (SteamApiError,)
    # What a game task passes to failure_reason
    GAME_ERRORS: Final = (*TRANSIENT_ERRORS, SoftTimeLimitExceeded)
    TIME_LIMIT_REASON: Final = "time limit"
    MAX_RETRIES: Final = 3
    RETRY_BASE_SECONDS: Final = 10
    # Upper bound of any countdown, so a retry never waits longer than the broker keeps it unacknowledged
    RETRY_BACKOFF_MAX_SECONDS: Final = 600
    # Celery logs the result of every task and sends it to Flower: 0 leaves it out, it can be a whole profile
    resultrepr_maxsize = 0

    @classmethod
    def retry_delay(cls, retries: int) -> int:
        """Countdown before attempt `retries` + 1: doubles every time, capped."""
        return min(cls.RETRY_BACKOFF_MAX_SECONDS, cls.RETRY_BASE_SECONDS * 2**retries)

    def failure_reason(self, error: Exception) -> str:
        """For the game tasks of a chord: retries a transient error while attempts are left, else says why the game failed.

        The game task then returns instead of raising, so the chord body still runs. At the soft time limit there is no
        retry: the task would most likely run out of time again.
        """
        if isinstance(error, SoftTimeLimitExceeded):
            return self.TIME_LIMIT_REASON
        self._retry_if_attempts_left(error)
        return f"{type(error).__name__}: {error}"

    def retry_or_raise(self, error: Exception) -> NoReturn:
        """For a step the rest depends on: after the last attempt the error reaches link_error."""
        self._retry_if_attempts_left(error)
        raise error

    def _retry_if_attempts_left(self, error: Exception) -> None:
        retries = self.request.retries
        if retries < self.MAX_RETRIES:
            raise self.retry(exc=error, countdown=self.retry_delay(retries), max_retries=self.MAX_RETRIES)
