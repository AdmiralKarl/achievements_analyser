"""Web app entry point and composition root (CONVENTIONS.md §2).

    flask --app achievements_analyser.web.app run --debug
    flask --app achievements_analyser.web.app access    # list all routes and who may call them
    flask --app achievements_analyser.web.app create-user <name> [--admin]    # more in web/commands.py

Without a login only the frontend (web/frontend.py) and the login itself answer; everything under /api needs one.
The frontend is built with npm in frontend/ (npm run build, or npm run watch during development).

Needs DB_* (see settings.py), SECRET_KEY, SECURITY_PASSWORD_SALT, SECURE_COOKIES and CONFIG_FILE, from the shell or
.env.
"""

from datetime import timedelta
from typing import Optional

from flask import Flask
from flask_security import SQLAlchemySessionUserDatastore
from sqlalchemy.orm import Session, scoped_session, sessionmaker

from achievements_analyser.database.connection import create_db_engine, create_session_factory
from achievements_analyser.database.user_models import Role, WebUser
from achievements_analyser.settings import AppConfig, DatabaseSettings, WebSettings, load_env_file
from achievements_analyser.web.access import init_access
from achievements_analyser.web.account import account_blueprint
from achievements_analyser.web.achievements import achievements_blueprint
from achievements_analyser.web.admin_users import admin_users_blueprint
from achievements_analyser.web.commands import register_commands
from achievements_analyser.web.frontend import init_frontend
from achievements_analyser.web.games import games_blueprint
from achievements_analyser.web.groups import groups_blueprint
from achievements_analyser.web.login_lockout import LoginLockout
from achievements_analyser.web.player_accounts import player_accounts_blueprint
from achievements_analyser.web.security import init_security, security_config
from achievements_analyser.web.stats import stats_blueprint


def create_app(
    settings: Optional[WebSettings] = None,
    session_factory: Optional[sessionmaker[Session]] = None,
    config: Optional[AppConfig] = None,
) -> Flask:
    """Build the app. Without arguments (as `flask --app` calls it) everything is read from the environment.

    Tests pass their own settings, config and a session factory bound to their test database.
    """
    if settings is None or session_factory is None or config is None:
        load_env_file()
    if config is None:
        config = AppConfig.from_env()
    if settings is None:
        settings = WebSettings.from_env()
    if session_factory is None:
        session_factory = create_session_factory(create_db_engine(DatabaseSettings.from_env().url))

    # No static route of Flask's own: web/frontend.py serves the built frontend
    app = Flask(__name__, static_folder=None)
    app.config.update(security_config(settings, timedelta(minutes=config.login.reauth_minutes)))

    # The "declarative" pattern from the Flask docs (patterns/sqlalchemy), but built here instead of at import
    # time (CONVENTIONS.md §3): one session per thread and request, removed when the app context ends
    db_session = scoped_session(session_factory)

    @app.teardown_appcontext
    def remove_db_session(_exception: Optional[BaseException]) -> None:
        db_session.remove()

    datastore = SQLAlchemySessionUserDatastore(db_session, WebUser, Role)
    security = init_security(app, datastore)
    LoginLockout(db_session, config.login.max_failures, timedelta(minutes=config.login.lock_minutes)).connect(app)
    init_access(app, settings.secure_cookies)
    app.register_blueprint(account_blueprint(db_session))
    app.register_blueprint(stats_blueprint(db_session))
    app.register_blueprint(player_accounts_blueprint(db_session))
    app.register_blueprint(games_blueprint(db_session))
    app.register_blueprint(achievements_blueprint(db_session))
    app.register_blueprint(groups_blueprint(db_session))
    app.register_blueprint(admin_users_blueprint(db_session, security))
    init_frontend(app, settings.frontend_dir)
    register_commands(app, security)
    return app
