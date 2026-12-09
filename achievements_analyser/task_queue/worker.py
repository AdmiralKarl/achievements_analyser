"""Composition root of the worker: settings, Redis, rate limit, database, Steam clients, services. No Flask app."""

from collections.abc import Mapping
from typing import Optional

import redis
import requests
from celery import Celery

from achievements_analyser.crawler.steam_game_client import SteamGameClient
from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.game_repository import GameRepository
from achievements_analyser.database.transactions import SessionTransactions
from achievements_analyser.game_import import GameImportService
from achievements_analyser.redis_rate_limit import RedisTokenBucket
from achievements_analyser.settings import AppConfig, DatabaseEnv, RedisEnv, load_env_file
from achievements_analyser.task_queue.celery_config import build_celery
from achievements_analyser.task_queue.tasks import WorkerDeps, register_tasks


def build_worker_celery(redis_env: RedisEnv, deps: WorkerDeps) -> Celery:
    app = build_celery("achievements_analyser", redis_env)
    register_tasks(app, deps)
    return app


def create_worker_celery(env: Optional[Mapping[str, str]] = None) -> Celery:
    """Reads everything once. Opens no connection: the worker forks its processes afterwards."""
    if env is None:
        load_env_file()
    redis_env = RedisEnv.from_env(env)
    config = AppConfig.from_env(env)
    session_factory = create_session_factory(create_db_engine(DatabaseEnv.from_env(env).url))

    limiter = RedisTokenBucket(
        redis.Redis.from_url(redis_env.url), config.steam.calls_per_second, config.steam.daily_warning
    )
    steam_games = SteamGameClient(requests.Session(), limiter)
    deps = WorkerDeps(game_import=GameImportService(steam_games, SessionTransactions(session_factory, GameRepository)))
    return build_worker_celery(redis_env, deps)
