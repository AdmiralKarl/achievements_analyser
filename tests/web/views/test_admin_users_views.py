"""/api/admin/users against the PostgreSQL test container. The rule itself: tests/services/test_user_admin_service.py."""

import time
from datetime import timedelta
from typing import Any, Final, Optional

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import Connection, func, select, update
from sqlalchemy.orm import Session
from werkzeug.test import TestResponse

from achievements_analyser.core.account_enums import Platform
from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.database.models.account_models import PlayerAccount
from achievements_analyser.database.models.group_models import AccountGroup
from achievements_analyser.database.models.user_models import WebUser, WebUserLinkedAccount
from tests.web.web_testing import LOGIN_URL, PASSWORD, AddUser, Login, csrf_token, logout

pytestmark = pytest.mark.db

USERS: Final = "/api/admin/users"
NEW_PASSWORD: Final = "a start password, long enough"


@pytest.fixture
def team(add_user: AddUser) -> None:
    add_user("georg", roles=[RoleName.ADMIN])
    add_user("mona", roles=[RoleName.USER_MANAGER])
    add_user("rafael", roles=[RoleName.USER_MANAGER])
    add_user("alice")


def _send(client: FlaskClient, method: str, path: str, body: Optional[object] = None) -> TestResponse:
    return client.open(path, method=method, json=body, headers={"X-XSRF-Token": csrf_token(client)})


def _users(client: FlaskClient) -> dict[str, Any]:
    return {user["username"]: user for user in client.get(USERS).get_json()["users"]}


def _id(client: FlaskClient, username: str) -> int:
    return _users(client)[username]["user_id"]


def _lock(connection: Connection, username: str) -> None:
    connection.execute(update(WebUser).where(WebUser.username == username).values(locked_until=func.now() + timedelta(hours=1)))


def _code(response: TestResponse) -> tuple[int, str]:
    return response.status_code, response.get_json()["response"]["code"]


def _logged_in_elsewhere(app: Flask, username: str, password: str = PASSWORD) -> FlaskClient:
    other = app.test_client()
    other.post(LOGIN_URL, json={"username": username, "password": password}, headers={"X-XSRF-Token": csrf_token(other)})
    assert other.get("/api/me").status_code == 200
    return other


@pytest.mark.usefixtures("team")
def test_an_admin_manages_everyone_but_admins(login: Login, client: FlaskClient) -> None:
    login("georg", PASSWORD)

    answer = client.get(USERS).get_json()

    assert [user["username"] for user in answer["users"]] == ["alice", "georg", "mona", "rafael"]
    assert {user["username"]: user["not_manageable"] for user in answer["users"]} == {
        "alice": None, "georg": "admin", "mona": None, "rafael": None
    }
    assert answer["grantable_roles"] == ["user_manager", "queue_manager"]


@pytest.mark.usefixtures("team")
def test_a_user_manager_manages_only_users_without_a_role(login: Login, client: FlaskClient) -> None:
    login("mona", PASSWORD)

    answer = client.get(USERS).get_json()

    assert {user["username"]: user["not_manageable"] for user in answer["users"]} == {
        "alice": None, "georg": "admin", "mona": "has_role", "rafael": "has_role"
    }
    assert answer["grantable_roles"] == []
    assert _code(_send(client, "PATCH", f"{USERS}/{_id(client, 'rafael')}", {"active": False})) == (403, "forbidden")
    assert _code(_send(client, "DELETE", f"{USERS}/{_id(client, 'georg')}")) == (403, "forbidden")


@pytest.mark.usefixtures("team")
def test_a_user_entry(login: Login, client: FlaskClient, connection: Connection) -> None:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        alice = session.scalars(select(WebUser.id).where(WebUser.username == "alice")).one()
        account = PlayerAccount(platform=Platform.STEAM, external_id="1", name="Ada", display_name="ada", is_public=True)
        session.add(account)
        session.flush()
        account_id = account.id
        session.add_all([
            WebUserLinkedAccount(web_user_id=alice, account_id=account_id),
            AccountGroup(name="Koop", created_by=alice),
        ])
        session.commit()
    login("georg", PASSWORD)

    user = _users(client)["alice"]

    assert (user["roles"], user["active"], user["locked_until"]) == ([], True, None)
    assert user["accounts"] == [{"account_id": account_id, "name": "Ada"}]
    assert [group["name"] for group in user["groups"]] == ["Koop"]
    assert user["created_at"].endswith("Z")


@pytest.mark.usefixtures("team")
def test_create_a_user_who_can_log_in(app: Flask, login: Login, client: FlaskClient) -> None:
    login("georg", PASSWORD)

    response = _send(client, "POST", USERS, {"username": "Bernd", "password": NEW_PASSWORD, "roles": ["user_manager"]})

    assert response.status_code == 201
    assert response.get_json()["username"] == "Bernd"
    assert response.get_json()["roles"] == ["user_manager"]
    _logged_in_elsewhere(app, "bernd", NEW_PASSWORD)


@pytest.mark.usefixtures("team")
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ({"username": "ALICE", "password": NEW_PASSWORD, "roles": []}, (409, "name_taken")),
        ({"username": "no spaces", "password": NEW_PASSWORD, "roles": []}, (400, "invalid_parameter")),
        ({"username": "bernd", "password": "too short", "roles": []}, (400, "invalid_parameter")),
        ({"username": "bernd", "password": NEW_PASSWORD}, (400, "invalid_parameter")),
        ({"username": "bernd", "password": NEW_PASSWORD, "roles": ["boss"]}, (400, "invalid_parameter")),
        ({"username": "bernd", "password": NEW_PASSWORD, "roles": ["admin"]}, (403, "forbidden")),
    ],
)
def test_create_refused(login: Login, client: FlaskClient, body: dict[str, object], expected: tuple[int, str]) -> None:
    login("georg", PASSWORD)

    assert _code(_send(client, "POST", USERS, body)) == expected
    assert "bernd" not in _users(client)


@pytest.mark.usefixtures("team")
def test_a_taken_name_writes_no_database_error_to_the_log(
    login: Login, client: FlaskClient, caplog: pytest.LogCaptureFixture
) -> None:
    login("georg", PASSWORD)

    _send(client, "POST", USERS, {"username": "Alice", "password": NEW_PASSWORD, "roles": []})

    assert "alice" not in caplog.text.lower()


@pytest.mark.usefixtures("team")
def test_a_user_manager_creates_only_users_without_a_role(login: Login, client: FlaskClient) -> None:
    login("mona", PASSWORD)

    with_role = _send(client, "POST", USERS, {"username": "bernd", "password": NEW_PASSWORD, "roles": ["user_manager"]})
    without = _send(client, "POST", USERS, {"username": "bernd", "password": NEW_PASSWORD, "roles": []})

    assert _code(with_role) == (403, "forbidden")
    assert without.status_code == 201


@pytest.mark.usefixtures("team")
def test_change_the_roles(login: Login, client: FlaskClient) -> None:
    login("georg", PASSWORD)
    alice = _id(client, "alice")
    roles = f"{USERS}/{alice}"

    both = ["queue_manager", "user_manager"]
    assert _send(client, "PATCH", roles, {"roles": ["user_manager", "queue_manager"]}).get_json()["roles"] == both
    assert _send(client, "PATCH", roles, {"roles": ["queue_manager", "queue_manager"]}).get_json()["roles"] == ["queue_manager"]
    assert _send(client, "PATCH", roles, {"roles": []}).get_json()["roles"] == []
    assert _code(_send(client, "PATCH", roles, {"roles": ["queue_manager", "admin"]})) == (403, "forbidden")
    for body in ({}, {"roles": None}, {"roles": "user_manager"}, {"role": "user_manager"}):
        assert _code(_send(client, "PATCH", roles, body)) == (400, "invalid_parameter")


@pytest.mark.usefixtures("team")
def test_a_user_manager_leaves_queue_managers_alone(login: Login, client: FlaskClient) -> None:
    login("georg", PASSWORD)
    alice = _id(client, "alice")
    _send(client, "PATCH", f"{USERS}/{alice}", {"roles": ["queue_manager"]})
    logout(client)
    login("mona", PASSWORD)

    assert _users(client)["alice"]["not_manageable"] == "has_role"
    assert _code(_send(client, "PATCH", f"{USERS}/{alice}", {"active": False})) == (403, "forbidden")
    assert _code(_send(client, "PATCH", f"{USERS}/{alice}", {"roles": []})) == (403, "forbidden")


@pytest.mark.usefixtures("team")
def test_deactivating_ends_every_session(app: Flask, login: Login, client: FlaskClient) -> None:
    alice_elsewhere = _logged_in_elsewhere(app, "alice")
    login("georg", PASSWORD)
    alice = _id(client, "alice")

    assert _send(client, "PATCH", f"{USERS}/{alice}", {"active": False}).get_json()["active"] is False

    assert alice_elsewhere.get("/api/me").status_code == 401
    assert _send(client, "PATCH", f"{USERS}/{alice}", {"active": True}).get_json()["active"] is True


@pytest.mark.usefixtures("team")
def test_a_new_start_password_ends_sessions_and_the_lock(
    app: Flask, login: Login, client: FlaskClient, connection: Connection
) -> None:
    alice_elsewhere = _logged_in_elsewhere(app, "alice")
    _lock(connection, "alice")
    login("georg", PASSWORD)
    alice = _id(client, "alice")
    assert _users(client)["alice"]["locked_until"] is not None

    answer = _send(client, "PUT", f"{USERS}/{alice}/password", {"password": NEW_PASSWORD}).get_json()

    assert answer["locked_until"] is None
    assert alice_elsewhere.get("/api/me").status_code == 401
    _logged_in_elsewhere(app, "alice", NEW_PASSWORD)


@pytest.mark.usefixtures("team")
def test_lift_the_lock(login: Login, client: FlaskClient, connection: Connection) -> None:
    _lock(connection, "alice")
    login("georg", PASSWORD)

    answer = _send(client, "DELETE", f"{USERS}/{_id(client, 'alice')}/lock").get_json()

    assert answer["locked_until"] is None


@pytest.mark.usefixtures("team")
def test_delete_takes_the_groups_along(login: Login, client: FlaskClient, connection: Connection) -> None:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        alice = session.scalars(select(WebUser.id).where(WebUser.username == "alice")).one()
        session.add(AccountGroup(name="Koop", created_by=alice))
        session.commit()
    login("georg", PASSWORD)

    deleted = _send(client, "DELETE", f"{USERS}/{alice}")
    assert (deleted.status_code, deleted.data) == (204, b"")

    assert "alice" not in _users(client)
    assert connection.scalar(select(AccountGroup.id).where(AccountGroup.name == "Koop")) is None


@pytest.mark.usefixtures("team")
@pytest.mark.parametrize("user_id", [999_999, 2**40])
def test_unknown_user(login: Login, client: FlaskClient, user_id: int) -> None:
    login("georg", PASSWORD)

    assert _code(_send(client, "DELETE", f"{USERS}/{user_id}")) == (404, "not_found")


@pytest.mark.usefixtures("team")
def test_changes_need_a_fresh_login_looking_does_not(login: Login, client: FlaskClient) -> None:
    login("georg", PASSWORD)
    alice = _id(client, "alice")
    with client.session_transaction() as session:
        session["fs_paa"] = time.time() - 3600

    assert client.get(USERS).status_code == 200
    assert _code(_send(client, "PATCH", f"{USERS}/{alice}", {"active": False})) == (403, "reauth_required")
    assert _users(client)["alice"]["active"] is True
