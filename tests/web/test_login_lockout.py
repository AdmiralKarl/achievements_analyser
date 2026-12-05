"""Lockout after too many wrong passwords. Runs against the PostgreSQL test container."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore

from achievements_analyser.database.user_models import WebUser
from achievements_analyser.web.login_lockout import LoginLockout
from tests.web.web_testing import PASSWORD, AddUser, Login, logout

pytestmark = pytest.mark.db

WRONG = "wrong password, long enough"
MAX_FAILURES = LoginLockout.DEFAULT_MAX_FAILURES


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
    assert timedelta(minutes=14) < remaining <= LoginLockout.DEFAULT_LOCK_DURATION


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
