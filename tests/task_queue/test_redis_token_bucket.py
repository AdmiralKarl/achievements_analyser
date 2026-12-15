"""RedisTokenBucket: the Lua script against Redis in a container, plus what happens without Redis."""

import logging
import time

import pytest
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from achievements_analyser.core.rate_limit import RateLimitError, RateLimitUsage
from achievements_analyser.task_queue.redis_token_bucket import RedisTokenBucket


class FakeClock:
    """sleep() only moves this clock, so waiting the full MAX_WAIT_SECONDS takes no real time."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _immediate_calls(bucket: RedisTokenBucket, attempts: int) -> int:
    start = time.monotonic()
    immediate = 0
    for _ in range(attempts):
        bucket.acquire()
        if time.monotonic() - start < 0.05:
            immediate += 1
    return immediate


@pytest.mark.db
def test_no_burst_after_a_quiet_phase(redis_client: redis.Redis) -> None:
    bucket = RedisTokenBucket(redis_client, calls_per_second=10, daily_warning=1000)
    bucket.acquire()
    time.sleep(0.5)  # would fill 5 tokens without the capacity of 1

    assert _immediate_calls(bucket, 3) == 1


@pytest.mark.db
def test_calls_are_spaced_by_the_rate(redis_client: redis.Redis) -> None:
    bucket = RedisTokenBucket(redis_client, calls_per_second=10, daily_warning=1000)
    start = time.monotonic()

    for _ in range(5):
        bucket.acquire()

    assert time.monotonic() - start >= 0.39


@pytest.mark.db
def test_cooldown_blocks_until_it_ends(redis_client: redis.Redis) -> None:
    bucket = RedisTokenBucket(redis_client, calls_per_second=100, daily_warning=1000)
    bucket.start_cooldown(0.5)
    start = time.monotonic()

    bucket.acquire()

    assert time.monotonic() - start >= 0.45


@pytest.mark.db
def test_cooldown_applies_to_every_bucket_on_the_same_redis(redis_client: redis.Redis) -> None:
    clock = FakeClock()
    other_worker = RedisTokenBucket(redis_client, calls_per_second=100, daily_warning=1000, sleep=clock.sleep, clock=clock)
    RedisTokenBucket(redis_client, calls_per_second=100, daily_warning=1000).start_cooldown(60)

    with pytest.raises(RateLimitError):
        other_worker.acquire()


@pytest.mark.db
def test_gives_up_after_max_wait(redis_client: redis.Redis) -> None:
    clock = FakeClock()
    bucket = RedisTokenBucket(redis_client, calls_per_second=1, daily_warning=1000, sleep=clock.sleep, clock=clock)
    bucket.acquire()

    with pytest.raises(RateLimitError, match="within"):
        bucket.acquire()

    assert clock.sleeps
    assert clock.now <= RedisTokenBucket.MAX_WAIT_SECONDS


@pytest.mark.db
def test_day_counter_counts_every_call_and_expires(redis_client: redis.Redis) -> None:
    bucket = RedisTokenBucket(redis_client, calls_per_second=1000, daily_warning=1000)

    for _ in range(3):
        bucket.acquire()

    assert int(redis_client.get(bucket.day_key()) or 0) == 3  # pyright: ignore[reportArgumentType]
    ttl = int(redis_client.ttl(bucket.day_key()))  # pyright: ignore[reportArgumentType]
    assert 0 < ttl <= RedisTokenBucket.DAY_COUNTER_TTL_SECONDS


@pytest.mark.db
def test_warns_once_when_the_daily_threshold_is_reached(redis_client: redis.Redis, caplog: pytest.LogCaptureFixture) -> None:
    bucket = RedisTokenBucket(redis_client, calls_per_second=1000, daily_warning=2)

    with caplog.at_level(logging.WARNING, logger="achievements_analyser.task_queue.redis_token_bucket"):
        for _ in range(4):
            bucket.acquire()

    assert [record.getMessage() for record in caplog.records] == ["2 calls to the Steam Web API today (UTC)"]


@pytest.mark.db
def test_usage_tells_the_calls_of_today_and_the_cooldown(redis_client: redis.Redis) -> None:
    bucket = RedisTokenBucket(redis_client, calls_per_second=1000, daily_warning=80)
    assert bucket.usage() == RateLimitUsage(calls_today=0, daily_warning=80, cooldown_seconds=0)

    for _ in range(3):
        bucket.acquire()
    bucket.start_cooldown(60)

    usage = bucket.usage()
    assert (usage.calls_today, usage.daily_warning) == (3, 80)
    assert 59 < usage.cooldown_seconds <= 60


def test_script_is_part_of_the_package() -> None:
    assert "redis.call('TIME')" in RedisTokenBucket.load_script()


def _unreachable() -> RedisTokenBucket:
    # Without retries: redis-py tries again for several seconds by default
    client = redis.Redis(host="127.0.0.1", port=1, socket_connect_timeout=1, retry=Retry(NoBackoff(), 0))
    return RedisTokenBucket(client, calls_per_second=1, daily_warning=1000)


def test_unreachable_redis_is_a_rate_limit_error() -> None:
    with pytest.raises(RateLimitError, match="Redis is not reachable"):
        _unreachable().acquire()


def test_cooldown_without_redis_is_a_rate_limit_error() -> None:
    with pytest.raises(RateLimitError, match="Redis is not reachable"):
        _unreachable().start_cooldown(60)


def test_usage_without_redis_is_a_rate_limit_error() -> None:
    with pytest.raises(RateLimitError, match="Redis is not reachable"):
        _unreachable().usage()
