"""Composition root of the worker: settings, Redis, rate limit, database, Steam clients, services. No Flask app."""

from collections.abc import Mapping
from datetime import timedelta
from typing import Optional

import redis
import requests
from celery import Celery

from achievements_analyser.crawler.steam_account_client import SteamAccountClient
from achievements_analyser.crawler.steam_game_client import SteamGameClient
from achievements_analyser.crawler.steam_profile_page_client import SteamProfilePageClient
from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.repositories.account_repository import AccountRepository
from achievements_analyser.database.repositories.game_repository import GameRepository
from achievements_analyser.database.repositories.sync_repository import SyncRepository
from achievements_analyser.database.transactions import SessionTransactions
from achievements_analyser.services.account_sync_service import AccountSyncService
from achievements_analyser.services.game_import_service import GameImportService
from achievements_analyser.services.sync_queue_service import SyncQueueService
from achievements_analyser.settings import AppConfig, DatabaseEnv, LogEnv, RedisEnv, SteamEnv, load_env_file
from achievements_analyser.task_queue.celery_config import build_celery, use_own_logging
from achievements_analyser.task_queue.redis_token_bucket import RedisTokenBucket
from achievements_analyser.task_queue.tasks import WorkerDeps, register_tasks
from achievements_analyser.task_queue.time_limits import TaskTimeLimits


def build_worker_celery(redis_env: RedisEnv, deps: WorkerDeps) -> Celery:
    app = build_celery("achievements_analyser", redis_env)
    register_tasks(app, deps)
    return app


def create_worker_celery(env: Optional[Mapping[str, str]] = None) -> Celery:
    """Reads everything once. Opens no connection: the worker forks its processes afterwards."""
    if env is None:
        load_env_file()
    redis_env = RedisEnv.from_env(env)
    steam_env = SteamEnv.from_env(env)
    config = AppConfig.from_env(env)
    session_factory = create_session_factory(create_db_engine(DatabaseEnv.from_env(env).url))
    use_own_logging(LogEnv.from_env(env))

    limiter = RedisTokenBucket(
        redis.Redis.from_url(redis_env.url), config.steam.calls_per_second, config.steam.daily_warning
    )
    # One HTTP session per client; requests opens its connections on the first call, i.e. in the worker process
    steam_games = SteamGameClient(requests.Session(), limiter)
    profile_pages = SteamProfilePageClient(requests.Session(), limiter)
    steam_accounts = SteamAccountClient(requests.Session(), limiter, steam_env.api_key, profile_pages)
    account_sync = AccountSyncService(
        steam_accounts,
        SessionTransactions(session_factory, AccountRepository),
        game_max_age=timedelta(days=config.sync.game_max_age_days),
        skip_max_age=timedelta(days=config.sync.skip_max_age_days),
        unlocks_max_age=timedelta(days=config.sync.unlocks_max_age_days),
    )
    deps = WorkerDeps(
        game_import=GameImportService(steam_games, SessionTransactions(session_factory, GameRepository)),
        account_sync=account_sync,
        sync_queue=SyncQueueService(
            SessionTransactions(session_factory, SyncRepository),
            interval=timedelta(hours=config.sync.interval_hours),
            history=timedelta(days=config.sync.history_days),
            stalled_after=TaskTimeLimits.stalled_after(),
            percentages_interval=timedelta(minutes=config.percentage_sync.interval_minutes),
            percentages_delta=timedelta(hours=config.percentage_sync.delta_hours),
            percentages_history=timedelta(days=config.percentage_sync.history_days),
        ),
    )
    return build_worker_celery(redis_env, deps)
