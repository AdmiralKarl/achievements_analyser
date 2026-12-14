"""Shared values, types and helpers for the web tests. The fixtures themselves live in conftest.py."""

from collections.abc import Sequence
from typing import Final, Protocol

from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from achievements_analyser.settings import AppConfig, LoginConfig, SteamApiConfig, SyncConfig, WebConfig, WebEnv
from achievements_analyser.web.auth.security import AUTH_URL_PREFIX

# Plain HTTP in tests, so the cookies must work without Secure
TEST_WEB_ENV: Final = WebEnv(secret_key="k" * 32, password_salt="s" * 32, secure_cookies=False)
# Never the developer's config file, so the tests do not depend on it
TEST_CONFIG: Final = AppConfig(
    login=LoginConfig(max_failures=5, lock_minutes=15, reauth_minutes=10),
    steam=SteamApiConfig(calls_per_second=1.0, daily_warning=80_000),
    sync=SyncConfig(interval_hours=24, game_max_age_days=7, skip_max_age_days=30, unlocks_max_age_days=30, history_days=90),
    web=WebConfig(statement_timeout_seconds=15),
)
LOGIN_URL: Final = f"{AUTH_URL_PREFIX}/login"
LOGOUT_URL: Final = f"{AUTH_URL_PREFIX}/logout"
PASSWORD: Final = "correct horse battery staple"


class AddUser(Protocol):
    """Type of the add_user fixture."""

    def __call__(self, username: str = "alice", password: str = PASSWORD, active: bool = True, roles: Sequence[str] = ()) -> None: ...


class Login(Protocol):
    """Type of the login fixture."""

    def __call__(self, username: str, password: str, **extra: object) -> TestResponse: ...


def csrf_token(client: FlaskClient) -> str:
    """The token the frontend fetches before every state-changing request."""
    return client.get(LOGIN_URL).get_json()["response"]["csrf_token"]


def logout(client: FlaskClient) -> TestResponse:
    """Log out the way the frontend does: with the CSRF token in the header."""
    return client.post(LOGOUT_URL, headers={"X-XSRF-Token": csrf_token(client)})
