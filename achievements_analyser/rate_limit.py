"""What the Steam clients need to stay below the call limit. Imports no Redis, so the clients do not load it."""

from dataclasses import dataclass
from typing import Protocol


class RateLimitError(Exception):
    """No call is allowed now: no free slot in time, or the limiter cannot be reached. Worth retrying later."""


class RateLimiter(Protocol):
    """Shared by every process that calls the same API."""

    def acquire(self) -> None:
        """Wait until a call is allowed. Raises RateLimitError if that takes too long."""
        ...

    def start_cooldown(self, seconds: float) -> None:
        """Let no process call for `seconds`, e.g. after the API answered 429."""
        ...


@dataclass(frozen=True, slots=True)
class RateLimitUsage:
    """How much of the limit was used, for the queue overview."""

    calls_today: int  # since midnight UTC
    daily_warning: int  # a warning is logged once calls_today reaches it; nothing stops there
    cooldown_seconds: float  # until calls are allowed again, e.g. after a 429; 0 without a cooldown


class RateLimitMonitor(Protocol):
    def usage(self) -> RateLimitUsage:
        """Raises RateLimitError if the limiter cannot be reached."""
        ...
