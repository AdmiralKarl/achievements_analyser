"""The commands access and create-user. Tests marked db run against the PostgreSQL test container."""

import pytest
from click.testing import Result
from flask import Flask
from flask_security import SQLAlchemySessionUserDatastore

from achievements_analyser.database.user_models import RoleName
from tests.web.web_testing import PASSWORD, Login


def _create_user(app: Flask, *args: str, password: str = PASSWORD) -> Result:
    """Run the command like an admin does: the password typed twice at the hidden prompt."""
    return app.test_cli_runner().invoke(args=["create-user", *args], input=f"{password}\n{password}\n")


def test_access_lists_every_method_with_who_may_call_it(offline_app: Flask) -> None:
    result = offline_app.test_cli_runner().invoke(args=["access"])

    assert result.exit_code == 0, result.output
    header, *rows = [line.split() for line in result.output.splitlines()]
    assert header == ["Endpoint", "Method", "Access"]
    assert ["/api/auth/login", "POST", "PUBLIC"] in rows
    assert ["/", "GET", "PUBLIC"] in rows
    assert ["/api/me/accounts/<int:account_id>", "DELETE", "USER"] in rows
    assert ["/api/me/accounts/<int:account_id>", "PATCH", "USER"] in rows
    assert not {method for _, method, _ in rows} & {"HEAD", "OPTIONS"}


def test_too_short_username_is_rejected(offline_app: Flask) -> None:
    result = _create_user(offline_app, "abc")

    assert result.exit_code == 1
    assert "Username must be at least" in result.output


@pytest.mark.db
def test_created_user_can_log_in(app: Flask, login: Login) -> None:
    result = _create_user(app, "alice")

    assert result.exit_code == 0, result.output
    assert "User alice created" in result.output
    assert PASSWORD not in result.output
    assert login("alice", PASSWORD).status_code == 200


@pytest.mark.db
def test_admin_flag_gives_the_admin_role(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> None:
    result = _create_user(app, "alice", "--admin")

    assert result.exit_code == 0, result.output
    with app.app_context():
        user = datastore.find_user(username="alice")
        assert user is not None
        assert user.has_role(RoleName.ADMIN)


@pytest.mark.db
def test_too_short_password_creates_no_user(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> None:
    result = _create_user(app, "alice", password="only 14 chars")

    assert result.exit_code == 1
    assert "Password must be at least 15 characters" in result.output
    with app.app_context():
        assert datastore.find_user(username="alice") is None


@pytest.mark.db
def test_too_long_password_names_the_maximum(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> None:
    result = _create_user(app, "alice", password="x" * 129)

    assert result.exit_code == 1
    assert "at most 128 characters" in result.output
    with app.app_context():
        assert datastore.find_user(username="alice") is None


@pytest.mark.db
def test_taken_username_in_other_case_is_rejected(app: Flask) -> None:
    assert _create_user(app, "Alice").exit_code == 0

    result = _create_user(app, "alice")

    assert result.exit_code == 1
    assert "taken" in result.output
