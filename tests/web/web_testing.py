"""Shared values, types and helpers for the web tests. The fixtures themselves live in conftest.py."""

from collections.abc import Sequence
from typing import Final, Protocol

from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from achievements_analyser.web.auth.security import AUTH_URL_PREFIX
from achievements_analyser.web.errors import ErrorCode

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


def assert_error(response: TestResponse, status: int, name: str, code: ErrorCode) -> None:
    """Same shape as Flask-Security's errors, with the generic status name and a machine-readable code."""
    assert response.status_code == status
    assert response.get_json() == {"meta": {"code": status}, "response": {"errors": [name], "code": code, "details": {}}}
