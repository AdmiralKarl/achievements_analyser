"""CeleryQueueControl against Redis, without a worker. With a worker: test_tasks_sync_workflow.py."""

import base64
import json

import pytest
import redis
from redis.backoff import NoBackoff
from redis.retry import Retry

from achievements_analyser.core.queue_control import QueueUnreachableError
from achievements_analyser.settings import RedisEnv
from achievements_analyser.task_queue import names
from achievements_analyser.task_queue.celery_config import build_celery
from achievements_analyser.task_queue.celery_queue_control import CeleryQueueControl


@pytest.fixture
def queue(redis_env: RedisEnv, redis_client: redis.Redis) -> CeleryQueueControl:
    return CeleryQueueControl(build_celery("web", redis_env, read_results=False), redis_client)


def _messages(client: redis.Redis, queue_name: str) -> list[dict[str, object]]:
    return [json.loads(raw) for raw in client.lrange(queue_name, 0, -1)]  # pyright: ignore[reportGeneralTypeIssues]


@pytest.mark.db
def test_tasks_go_to_their_queue(queue: CeleryQueueControl, redis_client: redis.Redis) -> None:
    queue.start_next_sync()
    queue.start_next_sync()
    queue.import_game(7)

    assert queue.waiting_tasks() == {names.QUEUE_BACKGROUND: 2, names.QUEUE_INTERACTIVE: 1}
    [game] = _messages(redis_client, names.QUEUE_INTERACTIVE)
    headers = game["headers"]
    assert isinstance(headers, dict)
    assert (headers["task"], headers["argsrepr"]) == (names.IMPORT_SINGLE_GAME, "(7,)")


@pytest.mark.db
def test_a_single_game_fails_its_sync_on_an_error(queue: CeleryQueueControl, redis_client: redis.Redis) -> None:
    queue.import_game(7)

    [game] = _messages(redis_client, names.QUEUE_INTERACTIVE)
    # Protocol 2: the body holds args, kwargs and the callbacks
    body = json.loads(base64.b64decode(str(game["body"])))
    [errback] = body[2]["errbacks"]
    assert (errback["task"], errback["args"], errback["immutable"]) == (names.FAIL_SYNC, [7], True)


@pytest.mark.db
def test_without_a_worker_the_list_is_empty_and_cached(queue: CeleryQueueControl, redis_client: redis.Redis) -> None:
    assert queue.workers() == ()

    ttl = int(redis_client.ttl(CeleryQueueControl.CACHE_KEY))  # pyright: ignore[reportArgumentType]
    assert 0 < ttl <= CeleryQueueControl.CACHE_SECONDS


def _unreachable() -> CeleryQueueControl:
    env = RedisEnv(host="127.0.0.1", port=1)
    # Without retries: redis-py tries again for several seconds by default
    client = redis.Redis(host=env.host, port=env.port, socket_connect_timeout=1, retry=Retry(NoBackoff(), 0))
    return CeleryQueueControl(build_celery("web", env, read_results=False), client)


@pytest.mark.parametrize("call", ["start_next_sync", "workers", "waiting_tasks"])
def test_unreachable_redis_is_a_queue_error(call: str) -> None:
    with pytest.raises(QueueUnreachableError, match="not reachable"):
        getattr(_unreachable(), call)()
