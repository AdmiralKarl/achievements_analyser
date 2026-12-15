"""Asking for the password again before sensitive changes (web/auth/security.py). Runs against the PostgreSQL test container."""

import time

import pytest
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from achievements_analyser.web.auth.security import AUTH_URL_PREFIX
from tests.settings_testing import TEST_CONFIG
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token

pytestmark = pytest.mark.db

FRESHNESS_URL = "/api/me/freshness"
CHANGE_USERNAME_URL = f"{AUTH_URL_PREFIX}/change-username"
VERIFY_URL = f"{AUTH_URL_PREFIX}/verify"
LIMIT = TEST_CONFIG.login.reauth_minutes * 60


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    assert login("alice", PASSWORD).status_code == 200


def _entered_password_ago(client: FlaskClient, seconds: float) -> None:
    """As if the password had been entered that long ago (Flask-Security keeps the time in the session)."""
    with client.session_transaction() as session:
        session["fs_paa"] = time.time() - seconds


def _fresh_seconds(client: FlaskClient) -> int:
    return client.get(FRESHNESS_URL).get_json()["fresh_seconds"]


def _change_username(client: FlaskClient, username: str) -> TestResponse:
    return client.post(CHANGE_USERNAME_URL, json={"username": username}, headers={"X-XSRF-Token": csrf_token(client)})


@pytest.mark.usefixtures("logged_in")
def test_the_login_counts_as_fresh_for_ten_minutes(client: FlaskClient) -> None:
    assert LIMIT - 5 <= _fresh_seconds(client) <= LIMIT

    _entered_password_ago(client, LIMIT + 1)

    assert _fresh_seconds(client) == 0


@pytest.mark.usefixtures("logged_in")
def test_without_a_fresh_login_the_answer_is_403_not_401(client: FlaskClient) -> None:
    """A 401 would make the frontend log the user out."""
    _entered_password_ago(client, LIMIT + 1)

    response = _change_username(client, "alice2")

    assert response.status_code == 403
    assert response.get_json()["response"]["code"] == "reauth_required"
    assert client.get("/api/me").get_json()["username"] == "alice"


@pytest.mark.usefixtures("logged_in")
def test_entering_the_password_again_makes_the_login_fresh(client: FlaskClient) -> None:
    _entered_password_ago(client, LIMIT + 1)

    verified = client.post(VERIFY_URL, json={"password": PASSWORD}, headers={"X-XSRF-Token": csrf_token(client)})

    assert verified.status_code == 200
    assert _fresh_seconds(client) >= LIMIT - 5
    assert _change_username(client, "alice2").status_code == 200


@pytest.mark.usefixtures("logged_in")
def test_a_fresh_change_does_not_extend_the_freshness(client: FlaskClient) -> None:
    """Without a grace period: Flask-Security's would keep every endpoint open for another hour after this change."""
    _entered_password_ago(client, LIMIT - 60)
    assert _change_username(client, "alice2").status_code == 200

    _entered_password_ago(client, LIMIT + 1)

    assert _change_username(client, "alice3").status_code == 403
