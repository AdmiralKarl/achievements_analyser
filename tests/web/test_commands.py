"""The create-user command. Tests marked db run against the PostgreSQL test container."""

from collections.abc import Callable

import pytest
from click.testing import Result
from flask import Flask
from flask_security import SQLAlchemySessionUserDatastore
from werkzeug.test import TestResponse

from achievements_analyser.database.user_models import RoleName

PASSWORD = "correct horse battery staple"

type Login = Callable[..., TestResponse]


def _create_user(app: Flask, *args: str, password: str = PASSWORD) -> Result:
    """Run the command like an admin does: the password typed twice at the hidden prompt."""
    return app.test_cli_runner().invoke(args=["create-user", *args], input=f"{password}\n{password}\n")


def test_too_short_username_is_rejected(offline_app: Flask) -> None:
    result = _create_user(offline_app, "abc")

    assert result.exit_code == 1
    assert "Username must be at least" in result.output


@pytest.mark.db
def test_created_user_can_log_in(app: Flask, login: Login) -> None:
    result = _create_user(app, "georg")

    assert result.exit_code == 0, result.output
    assert "User georg created" in result.output
    assert PASSWORD not in result.output
    assert login("georg", PASSWORD).status_code == 200


@pytest.mark.db
def test_admin_flag_gives_the_admin_role(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> None:
    result = _create_user(app, "georg", "--admin")

    assert result.exit_code == 0, result.output
    with app.app_context():
        user = datastore.find_user(username="georg")
        assert user is not None
        assert user.has_role(RoleName.ADMIN)


@pytest.mark.db
def test_too_short_password_creates_no_user(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> None:
    result = _create_user(app, "georg", password="only 14 chars")

    assert result.exit_code == 1
    assert "Password must be at least 15 characters" in result.output
    with app.app_context():
        assert datastore.find_user(username="georg") is None


@pytest.mark.db
def test_taken_username_in_other_case_is_rejected(app: Flask) -> None:
    assert _create_user(app, "Georg").exit_code == 0

    result = _create_user(app, "georg")

    assert result.exit_code == 1
    assert "taken" in result.output
