"""Token bucket in Redis for the Steam Web API, shared by all worker processes."""

import logging
import random
import time
from collections.abc import Callable
from datetime import UTC, datetime
from importlib import resources
from typing import Final

import redis

from achievements_analyser.core.rate_limit import RateLimitError, RateLimitUsage

logger = logging.getLogger(__name__)


class RedisTokenBucket:
    """RateLimiter and RateLimitMonitor: a Lua script refills, takes a token and counts the calls of the day, all in one atomic step."""

    KEY_PREFIX: Final = "steam"
    # 1: no burst after a quiet phase, the calls stay evenly spaced
    CAPACITY: Final = 1
    # Waiting longer blocks a worker process; the task retries later instead
    MAX_WAIT_SECONDS: Final = 30.0
    # Spreads waiting processes, so they do not all ask at the same millisecond
    JITTER_SECONDS: Final = 0.05
    # Outlives the day, so the counter of yesterday can still be read
    DAY_COUNTER_TTL_SECONDS: Final = 2 * 24 * 3600
    BUCKET_TTL_MS: Final = 3_600_000

    SCRIPT_FILE: Final = "redis_token_bucket.lua"

    def __init__(
        self,
        client: redis.Redis,
        calls_per_second: float,
        daily_warning: int,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = client
        self._calls_per_second = calls_per_second
        self._daily_warning = daily_warning
        self._sleep = sleep
        self._clock = clock
        self._script = client.register_script(self.load_script())

    @classmethod
    def load_script(cls) -> str:
        return resources.files("achievements_analyser.task_queue").joinpath(cls.SCRIPT_FILE).read_text(encoding="utf-8")

    @property
    def bucket_key(self) -> str:
        return f"{self.KEY_PREFIX}:bucket"

    @property
    def cooldown_key(self) -> str:
        return f"{self.KEY_PREFIX}:cooldown"

    def day_key(self) -> str:
        return f"{self.KEY_PREFIX}:calls:{datetime.now(UTC).date().isoformat()}"

    def acquire(self) -> None:
        deadline = self._clock() + self.MAX_WAIT_SECONDS
        keys = [self.bucket_key, self.cooldown_key, self.day_key()]
        args = [self._calls_per_second, self.CAPACITY, self.DAY_COUNTER_TTL_SECONDS, self.BUCKET_TTL_MS]
        while True:
            try:
                acquired, value = self._script(keys=keys, args=args)
            except redis.RedisError as error:
                raise RateLimitError(f"Redis is not reachable: {error}") from error
            if acquired:
                # INCR counts every call once, so exactly one process sees the threshold
                if int(value) == self._daily_warning:
                    logger.warning("%d calls to the Steam Web API today (UTC)", value)
                return
            wait = int(value) / 1000 + random.uniform(0, self.JITTER_SECONDS)
            if self._clock() + wait > deadline:
                raise RateLimitError(f"No call to the Steam Web API allowed within {self.MAX_WAIT_SECONDS} s")
            self._sleep(wait)

    def start_cooldown(self, seconds: float) -> None:
        try:
            self._client.set(self.cooldown_key, "1", px=int(seconds * 1000))
        except redis.RedisError as error:
            raise RateLimitError(f"Redis is not reachable: {error}") from error

    def usage(self) -> RateLimitUsage:
        try:
            pipeline = self._client.pipeline(transaction=False)
            pipeline.get(self.day_key())
            pipeline.pttl(self.cooldown_key)
            calls, cooldown_ms = pipeline.execute()
        except redis.RedisError as error:
            raise RateLimitError(f"Redis is not reachable: {error}") from error
        # PTTL is negative without the key
        return RateLimitUsage(int(calls or 0), self._daily_warning, max(int(cooldown_ms), 0) / 1000)
