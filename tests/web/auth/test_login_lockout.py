"""Lockout after too many wrong passwords. Runs against the PostgreSQL test container."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore
from werkzeug.test import TestResponse

from achievements_analyser.database.models.user_models import WebUser
from achievements_analyser.web.auth.security import AUTH_URL_PREFIX
from tests.settings_testing import TEST_CONFIG
from tests.web.web_testing import PASSWORD, AddUser, Login, csrf_token, logout

pytestmark = pytest.mark.db

WRONG = "wrong password, long enough"
MAX_FAILURES = TEST_CONFIG.login.max_failures
LOCK_DURATION = timedelta(minutes=TEST_CONFIG.login.lock_minutes)
VERIFY_URL = f"{AUTH_URL_PREFIX}/verify"
CHANGE_URL = f"{AUTH_URL_PREFIX}/change"
NEW_PASSWORD = "another password, long enough"


@pytest.fixture
def load_user(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> Callable[[], WebUser]:
    """The stored state of the test user, read fresh in its own app context."""

    def _load() -> WebUser:
        with app.app_context():
            user = datastore.find_user(username="alice")
            assert isinstance(user, WebUser)
            return user

    return _load


def _fail(login: Login, times: int) -> None:
    for _ in range(times):
        assert login("alice", WRONG).status_code == 400


def test_failures_below_the_limit_are_only_counted(add_user: AddUser, login: Login, load_user: Callable[[], WebUser]) -> None:
    add_user()

    _fail(login, MAX_FAILURES - 1)

    user = load_user()
    assert user.failed_login_count == MAX_FAILURES - 1
    assert user.locked_until is None


def test_reaching_the_limit_locks_for_the_lock_duration(add_user: AddUser, login: Login, load_user: Callable[[], WebUser]) -> None:
    add_user()

    _fail(login, MAX_FAILURES)

    user = load_user()
    assert user.failed_login_count == 0
    assert user.locked_until is not None
    remaining = user.locked_until - datetime.now(UTC)
    assert LOCK_DURATION - timedelta(minutes=1) < remaining <= LOCK_DURATION


def test_locked_account_rejects_even_the_right_password_with_the_generic_answer(add_user: AddUser, login: Login) -> None:
    add_user()
    _fail(login, MAX_FAILURES)

    right = login("alice", PASSWORD)
    wrong = login("alice", WRONG)

    assert right.status_code == wrong.status_code == 400
    assert right.get_json()["response"] == wrong.get_json()["response"]


def test_wrong_passwords_during_a_lock_do_not_extend_it(
    add_user: AddUser, login: Login, load_user: Callable[[], WebUser]
) -> None:
    add_user()
    _fail(login, MAX_FAILURES)
    locked_until = load_user().locked_until

    _fail(login, MAX_FAILURES)

    user = load_user()
    assert user.locked_until == locked_until
    assert user.failed_login_count == 0


def test_login_works_again_once_the_lock_has_expired(
    app: Flask, datastore: SQLAlchemySessionUserDatastore, add_user: AddUser, login: Login, load_user: Callable[[], WebUser]
) -> None:
    add_user()
    _fail(login, MAX_FAILURES)
    with app.app_context():
        user = datastore.find_user(username="alice")
        assert isinstance(user, WebUser)
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        datastore.commit()

    assert login("alice", PASSWORD).status_code == 200
    assert load_user().locked_until is None


def test_successful_login_resets_the_count(
    client: FlaskClient, add_user: AddUser, login: Login, load_user: Callable[[], WebUser]
) -> None:
    add_user()
    _fail(login, MAX_FAILURES - 1)

    assert login("alice", PASSWORD).status_code == 200

    assert load_user().failed_login_count == 0
    # Log out, otherwise further attempts count as "already logged in" instead of as failures
    assert logout(client).status_code == 200
    # The count starts over: another MAX_FAILURES - 1 failures still do not lock
    _fail(login, MAX_FAILURES - 1)
    assert load_user().locked_until is None


def test_unknown_usernames_lock_nothing(add_user: AddUser, login: Login, load_user: Callable[[], WebUser]) -> None:
    add_user()

    for _ in range(MAX_FAILURES):
        assert login("nobody", WRONG).status_code == 400

    assert load_user().failed_login_count == 0
    assert login("alice", PASSWORD).status_code == 200


def _verify(client: FlaskClient, password: str) -> TestResponse:
    return client.post(VERIFY_URL, json={"password": password}, headers={"X-XSRF-Token": csrf_token(client)})


def _change(client: FlaskClient, password: str, new_password: str = NEW_PASSWORD) -> TestResponse:
    body = {"password": password, "new_password": new_password, "new_password_confirm": new_password}
    return client.post(CHANGE_URL, json=body, headers={"X-XSRF-Token": csrf_token(client)})


def _assert_too_many_attempts(response: TestResponse) -> None:
    assert response.status_code == 429
    assert response.get_json()["response"]["code"] == "too_many_attempts"


def test_wrong_passwords_at_verify_lock_like_at_the_login(
    client: FlaskClient, add_user: AddUser, login: Login, load_user: Callable[[], WebUser]
) -> None:
    add_user()
    login("alice", PASSWORD)

    for _ in range(MAX_FAILURES):
        assert _verify(client, WRONG).status_code == 400

    assert load_user().locked_until is not None
    # Now even the right password is refused, with its own answer: whoever gets here is logged in already
    _assert_too_many_attempts(_verify(client, PASSWORD))
    # The lock only keeps out new logins; this session goes on
    assert client.get("/api/me").status_code == 200


def test_wrong_current_password_at_change_counts(
    client: FlaskClient, add_user: AddUser, login: Login, load_user: Callable[[], WebUser]
) -> None:
    add_user()
    login("alice", PASSWORD)

    for _ in range(MAX_FAILURES - 1):
        assert _change(client, WRONG).status_code == 400
    assert load_user().failed_login_count == MAX_FAILURES - 1

    assert _change(client, WRONG).status_code == 400
    assert load_user().locked_until is not None
    _assert_too_many_attempts(_change(client, PASSWORD))


def test_change_with_the_right_password_but_a_weak_new_one_counts_nothing(
    client: FlaskClient, add_user: AddUser, login: Login, load_user: Callable[[], WebUser]
) -> None:
    add_user()
    login("alice", PASSWORD)

    assert _change(client, PASSWORD, new_password="short").status_code == 400

    assert load_user().failed_login_count == 0


def test_change_works_with_the_right_password(client: FlaskClient, add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)

    assert _change(client, PASSWORD).status_code == 200

    assert logout(client).status_code == 200
    assert login("alice", NEW_PASSWORD).status_code == 200
