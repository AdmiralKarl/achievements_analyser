"""The commands access, create-user and delete-user. Tests marked db run against the PostgreSQL test container."""

from datetime import UTC, datetime

import pytest
from click.testing import Result
from flask import Flask
from flask_security import SQLAlchemySessionUserDatastore
from sqlalchemy import Connection, select
from sqlalchemy.orm import Session

from achievements_analyser.api_dto.user_admin_dto import StoredUser, UserAccount, UserGroup
from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.models.account_models import PlayerAccount
from achievements_analyser.database.models.group_models import AccountGroup
from achievements_analyser.database.models.user_models import WebUser, WebUserLinkedAccount
from achievements_analyser.services.user_admin_service import ConsoleDeletion
from achievements_analyser.web.commands import deletion_summary
from tests.web.web_testing import PASSWORD, AddUser, Login


def _create_user(app: Flask, *args: str, password: str = PASSWORD) -> Result:
    """Run the command like an admin does: the password typed twice at the hidden prompt."""
    return app.test_cli_runner().invoke(args=["create-user", *args], input=f"{password}\n{password}\n")


def _delete_user(app: Flask, username: str, answer: str) -> Result:
    return app.test_cli_runner().invoke(args=["delete-user", username], input=f"{answer}\n")


def _stored(roles: list[RoleName], accounts: list[UserAccount], groups: list[UserGroup]) -> StoredUser:
    return StoredUser(1, "Georg", roles, True, None, datetime(2026, 12, 14, tzinfo=UTC), accounts, groups)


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


def test_deletion_summary_names_what_goes_with_the_user() -> None:
    user = _stored([RoleName.ADMIN, RoleName.USER_MANAGER], [UserAccount(7, "Ada")], [UserGroup(3, "Koop"), UserGroup(4, "Raid")])

    assert deletion_summary(ConsoleDeletion(user, last_admin=False)) == [
        "User: Georg",
        "Roles: admin, user_manager",
        "Linked accounts, only the links are removed: Ada (id 7)",
        "Groups deleted with the user: Koop (id 3), Raid (id 4)",
    ]


def test_deletion_summary_says_none_and_warns_for_the_last_admin() -> None:
    lines = deletion_summary(ConsoleDeletion(_stored([], [], []), last_admin=True))

    assert lines[1:4] == [
        "Roles: none",
        "Linked accounts, only the links are removed: none",
        "Groups deleted with the user: none",
    ]
    assert lines[4].startswith("WARNING: Georg is the last admin.")


@pytest.mark.db
def test_delete_user_deletes_an_admin_with_the_groups(
    app: Flask, add_user: AddUser, datastore: SQLAlchemySessionUserDatastore, connection: Connection
) -> None:
    add_user("Georg", roles=[RoleName.ADMIN])
    add_user("mona", roles=[RoleName.ADMIN])
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        georg = session.scalars(select(WebUser.id).where(WebUser.username == "Georg")).one()
        account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="Ada", display_name="ada", is_public=True)
        session.add(account)
        session.flush()
        session.add_all([WebUserLinkedAccount(web_user_id=georg, account_id=account.id), AccountGroup(name="Koop", created_by=georg)])
        session.commit()

    result = _delete_user(app, "georg", "y")

    assert result.exit_code == 0, result.output
    assert "Roles: admin" in result.output
    assert "Linked accounts, only the links are removed: Ada" in result.output
    assert "Groups deleted with the user: Koop" in result.output
    assert "WARNING" not in result.output
    assert "User Georg deleted" in result.output
    with app.app_context():
        assert datastore.find_user(username="Georg") is None
    assert connection.scalar(select(AccountGroup.id).where(AccountGroup.name == "Koop")) is None
    assert connection.scalar(select(PlayerAccount.id).where(PlayerAccount.name == "Ada")) is not None


@pytest.mark.db
def test_delete_user_warns_but_deletes_the_last_admin(
    app: Flask, add_user: AddUser, datastore: SQLAlchemySessionUserDatastore
) -> None:
    add_user("georg", roles=[RoleName.ADMIN])
    add_user("alice")

    result = _delete_user(app, "georg", "y")

    assert result.exit_code == 0, result.output
    assert "WARNING: georg is the last admin." in result.output
    with app.app_context():
        assert datastore.find_user(username="georg") is None


@pytest.mark.db
def test_delete_user_keeps_the_user_without_a_yes(
    app: Flask, add_user: AddUser, datastore: SQLAlchemySessionUserDatastore
) -> None:
    add_user("alice")

    result = _delete_user(app, "alice", "")

    assert result.exit_code == 1
    assert "[y/N]" in result.output
    assert "Aborted" in result.output
    with app.app_context():
        assert datastore.find_user(username="alice") is not None


@pytest.mark.db
def test_delete_user_rejects_an_unknown_name(app: Flask) -> None:
    result = _delete_user(app, "nobody", "y")

    assert result.exit_code == 1
    assert "There is no user nobody" in result.output
