"""Celery settings shared by worker, beat and the web app, and the slim app without tasks for beat and Flower."""

from collections.abc import Mapping
from datetime import timedelta
from typing import Any, Final, Optional

from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging

from achievements_analyser.log_setup import configure_logging
from achievements_analyser.settings import AppConfig, LogEnv, PercentageSyncConfig, RedisEnv, load_env_file
from achievements_analyser.task_queue import names

# Redis delivers a message again if it stays unacknowledged this long, while the first run may still go on.
# Running time plus the longest countdown of a retry must stay below it (test_time_limits.py).
VISIBILITY_TIMEOUT_SECONDS: Final = 3600
# Results are only read while a workflow runs
RESULT_EXPIRES_SECONDS: Final = 3600
DEFAULT_SOFT_TIME_LIMIT_SECONDS: Final = 240
DEFAULT_TIME_LIMIT_SECONDS: Final = 300
# All processes share the calls to Steam; more of them only wait longer for a call, until it times out. -c overrides it.
WORKER_CONCURRENCY: Final = 4


def celery_settings() -> dict[str, Any]:
    """The same on every side: routing decides where a task goes when it is sent, not where it runs."""
    return {
        "task_serializer": "json",
        "result_serializer": "json",
        "accept_content": ["json"],
        "result_expires": RESULT_EXPIRES_SECONDS,
        # Acknowledge after the run: a task whose worker dies runs again, so every task must be repeatable
        "task_acks_late": True,
        "task_reject_on_worker_lost": True,
        # A worker process reserves no task beyond the one it runs
        "worker_prefetch_multiplier": 1,
        "worker_concurrency": WORKER_CONCURRENCY,
        "broker_transport_options": {"visibility_timeout": VISIBILITY_TIMEOUT_SECONDS},
        "task_soft_time_limit": DEFAULT_SOFT_TIME_LIMIT_SECONDS,
        "task_time_limit": DEFAULT_TIME_LIMIT_SECONDS,
        "task_default_queue": names.QUEUE_BACKGROUND,
        "task_routes": names.task_routes(),
        "task_track_started": True,
        # Celery 5.7 warns that the old default False goes away
        "task_allow_error_cb_on_chord_header": True,
        "broker_connection_retry_on_startup": True,
        "enable_utc": True,
        "timezone": "UTC",
    }


def build_celery(main: str, redis_env: RedisEnv, read_results: bool = True) -> Celery:
    """An app with the shared settings and no tasks. set_as_current=False: nothing may find it through current_app.

    Without `read_results` the app sends tasks without waiting for their results; the workers store them anyway.
    """
    # The Redis backend subscribes to the result of every task sent, and keeps it until the result is read
    backend = redis_env.url if read_results else None
    app = Celery(main, broker=redis_env.url, backend=backend, set_as_current=False)
    app.conf.update(celery_settings())
    return app


def use_own_logging(log_env: LogEnv) -> None:
    """Our logging instead of Celery's: once a receiver answers setup_logging, Celery sets up none and ignores -l.

    The signal only comes when `celery worker` or `celery beat` starts, never when an app is just built.
    """

    def setup(**_kwargs: object) -> None:
        configure_logging(log_env.level)

    # weak=False: nothing else refers to the closure, a weak reference would let it vanish before the signal
    setup_logging.connect(setup, weak=False)


def beat_schedule(percentage_sync: PercentageSyncConfig) -> dict[str, dict[str, Any]]:
    """Fixed in code except for the percentages; the intervals of the account syncs decide what is due.

    A message that waits longer than until the next run expires: a worker that was down does not get a pile of them.
    """
    return {
        "enqueue-due-syncs": {
            "task": names.ENQUEUE_DUE_SYNCS,
            "schedule": crontab(minute=0),
            "options": {"expires": 3600},
        },
        "enqueue-percentages": {
            "task": names.ENQUEUE_PERCENTAGES,
            "schedule": timedelta(minutes=percentage_sync.interval_minutes),
            "options": {"expires": percentage_sync.interval_minutes * 60},
        },
        "abort-stalled-syncs": {
            "task": names.ABORT_STALLED_SYNCS,
            "schedule": crontab(minute="*/5"),
            "options": {"expires": 300},
        },
        "delete-old-syncs": {
            "task": names.DELETE_OLD_SYNCS,
            "schedule": crontab(hour=3, minute=30),
            "options": {"expires": 24 * 3600},
        },
    }


def create_beat_celery(env: Optional[Mapping[str, str]] = None) -> Celery:
    """Beat and Flower: only Redis and the config file, no database and no Steam key."""
    if env is None:
        load_env_file()
    redis_env = RedisEnv.from_env(env)
    config = AppConfig.from_env(env)
    use_own_logging(LogEnv.from_env(env))
    app = build_celery("achievements_analyser", redis_env)
    app.conf.beat_schedule = beat_schedule(config.percentage_sync)
    return app
