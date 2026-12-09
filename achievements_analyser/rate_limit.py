"""What the Steam clients need to stay below the call limit. Imports no Redis, so the clients do not load it."""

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
