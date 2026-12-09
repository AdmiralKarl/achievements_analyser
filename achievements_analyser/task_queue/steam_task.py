"""Base class of all tasks: Steam errors are retried a few times, then the task gives up."""

from typing import Any, Final, NoReturn

from celery import Task

from achievements_analyser.crawler.steam_http import SteamApiError


class SteamTask(Task[..., Any]):
    """A task body catches TRANSIENT_ERRORS and passes them to retry_or_fail or retry_or_raise."""

    # Network, Steam's 5xx and 429, no rate limit token in time. The other platform errors are final answers.
    TRANSIENT_ERRORS: Final = (SteamApiError,)
    MAX_RETRIES: Final = 3
    RETRY_BASE_SECONDS: Final = 10
    # Upper bound of any countdown, so a retry never waits longer than the broker keeps it unacknowledged
    RETRY_BACKOFF_MAX_SECONDS: Final = 600

    @classmethod
    def retry_delay(cls, retries: int) -> int:
        """Countdown before attempt `retries` + 1: doubles every time, capped."""
        return min(cls.RETRY_BACKOFF_MAX_SECONDS, cls.RETRY_BASE_SECONDS * 2**retries)

    def retry_or_fail[R](self, error: Exception, failed: R) -> R:
        """For the tasks of a chord: after the last attempt return `failed`, so the chord body still runs."""
        self._retry_if_attempts_left(error)
        return failed

    def retry_or_raise(self, error: Exception) -> NoReturn:
        """For a step the rest depends on: after the last attempt the error reaches link_error."""
        self._retry_if_attempts_left(error)
        raise error

    def _retry_if_attempts_left(self, error: Exception) -> None:
        retries = self.request.retries
        if retries < self.MAX_RETRIES:
            raise self.retry(exc=error, countdown=self.retry_delay(retries), max_retries=self.MAX_RETRIES)
