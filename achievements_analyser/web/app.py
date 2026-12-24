"""Web app entry point and composition root (docs/conventions.md §2).

    flask --app achievements_analyser.web.app run --debug
    flask --app achievements_analyser.web.app access    # list all routes and who may call them
    flask --app achievements_analyser.web.app create-user <name> [--admin]    # more in web/commands.py

Without a login only the frontend (web/views/frontend_views.py) and the login itself answer; everything under /api needs one.
The frontend is built with npm in frontend/ (npm run build, or npm run watch during development).

Needs DB_* (see settings.py), SECRET_KEY, SECURITY_PASSWORD_SALT, SECURE_COOKIES, REDIS_HOST, REDIS_PORT, CONFIG_FILE and
LOG_LEVEL, from the shell or .env.
"""

from datetime import timedelta
from typing import Optional

import redis
from flask import Flask
from flask_security import SQLAlchemySessionUserDatastore
from sqlalchemy.orm import Session, scoped_session, sessionmaker

from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.models.user_models import Role, WebUser
from achievements_analyser.log_setup import configure_logging
from achievements_analyser.settings import AppConfig, DatabaseEnv, LogEnv, RedisEnv, WebEnv, load_env_file
from achievements_analyser.task_queue.celery_config import build_celery
from achievements_analyser.task_queue.celery_queue_control import CeleryQueueControl
from achievements_analyser.task_queue.redis_token_bucket import RedisTokenBucket
from achievements_analyser.web.auth.access import init_access
from achievements_analyser.web.auth.login_lockout import LoginLockout
from achievements_analyser.web.auth.security import init_security, security_config
from achievements_analyser.web.commands import register_commands
from achievements_analyser.web.errors import init_error_handlers
from achievements_analyser.web.security_headers import init_security_headers
from achievements_analyser.web.time_zones import TimeZones
from achievements_analyser.web.views.accounts_views import accounts_blueprint
from achievements_analyser.web.views.achievements_views import achievements_blueprint
from achievements_analyser.web.views.admin_available_since_views import admin_available_since_blueprint
from achievements_analyser.web.views.admin_queue_views import QueueBackends, admin_queue_blueprint
from achievements_analyser.web.views.admin_users_views import admin_users_blueprint
from achievements_analyser.web.views.frontend_views import init_frontend
from achievements_analyser.web.views.games_views import games_blueprint
from achievements_analyser.web.views.groups_views import groups_blueprint
from achievements_analyser.web.views.me_views import me_blueprint
from achievements_analyser.web.views.stats_views import stats_blueprint


def create_app(
    web_env: Optional[WebEnv] = None,
    session_factory: Optional[sessionmaker[Session]] = None,
    config: Optional[AppConfig] = None,
    queue: Optional[QueueBackends] = None,
) -> Flask:
    """Build the app. Without arguments (as `flask --app` calls it) everything is read from the environment.

    Tests pass their own environment, config, a session factory bound to their test database and fakes of the queue.
    Logging is set up only without arguments, so tests keep pytest's.
    """
    if web_env is None or session_factory is None or config is None or queue is None:
        load_env_file()
    if web_env is None and session_factory is None and config is None and queue is None:
        # Before Flask(): app.logger adds a handler of its own if none is set up when it is first used
        configure_logging(LogEnv.from_env().level)
    if config is None:
        config = AppConfig.from_env()
    if web_env is None:
        web_env = WebEnv.from_env()
    if session_factory is None:
        # Only here: a sync in the worker or a migration may run longer than any request should
        statement_timeout = timedelta(seconds=config.web.statement_timeout_seconds)
        session_factory = create_session_factory(create_db_engine(DatabaseEnv.from_env().url, statement_timeout))
    if queue is None:
        queue = _queue_backends(RedisEnv.from_env(), config)

    # No static route of Flask's own: web/views/frontend_views.py serves the built frontend
    app = Flask(__name__, static_folder=None)
    app.config.update(security_config(web_env, timedelta(minutes=config.login.reauth_minutes)))

    # The "declarative" pattern from the Flask docs (patterns/sqlalchemy), but built here instead of at import
    # time (docs/conventions.md §3): one session per thread and request, removed when the app context ends
    db_session = scoped_session(session_factory)

    @app.teardown_appcontext
    def remove_db_session(_exception: Optional[BaseException]) -> None:
        db_session.remove()

    datastore = SQLAlchemySessionUserDatastore(db_session, WebUser, Role)
    security = init_security(app, datastore)
    LoginLockout(db_session, config.login.max_failures, timedelta(minutes=config.login.lock_minutes)).connect(app)
    init_access(app)
    init_security_headers(app, web_env.secure_cookies)
    init_error_handlers(app)
    app.register_blueprint(me_blueprint(db_session))
    time_zones = TimeZones()
    app.register_blueprint(stats_blueprint(db_session, time_zones))
    app.register_blueprint(accounts_blueprint(db_session, time_zones, config.web.progress_uncertain_points))
    app.register_blueprint(games_blueprint(db_session))
    app.register_blueprint(achievements_blueprint(db_session))
    app.register_blueprint(groups_blueprint(db_session, config.web.progress_uncertain_points))
    app.register_blueprint(admin_users_blueprint(db_session, security))
    app.register_blueprint(admin_available_since_blueprint(db_session))
    app.register_blueprint(
        admin_queue_blueprint(
            db_session, queue, timedelta(hours=config.sync.interval_hours), config.steam.calls_per_second
        )
    )
    init_frontend(app, web_env.frontend_dir)
    register_commands(app, security, db_session)
    return app


def _queue_backends(redis_env: RedisEnv, config: AppConfig) -> QueueBackends:
    """Opens no connection yet: Redis is asked on the first request that needs it."""
    client = redis.Redis.from_url(redis_env.url)
    return QueueBackends(
        control=CeleryQueueControl(build_celery("achievements_analyser", redis_env, read_results=False), client),
        rate_limits=RedisTokenBucket(client, config.steam.calls_per_second, config.steam.daily_warning),
    )
