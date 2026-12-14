"""GET /api/me, the linked accounts under /api/me/accounts, change username and password.

Tests marked db run against the PostgreSQL test container.
"""

from typing import Any, Final

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore
from sqlalchemy import Connection
from sqlalchemy.orm import Session
from werkzeug.test import TestResponse

from achievements_analyser.core.game_enums import Platform
from achievements_analyser.database.models.game_models import PlayerAccount
from achievements_analyser.database.models.user_models import RoleName
from achievements_analyser.web.auth.security import AUTH_URL_PREFIX
from tests.web.web_testing import LOGIN_URL, PASSWORD, AddUser, Login, csrf_token, logout

CHANGE_USERNAME_URL: Final = f"{AUTH_URL_PREFIX}/change-username"
CHANGE_PASSWORD_URL: Final = f"{AUTH_URL_PREFIX}/change"


def test_me_needs_a_login(offline_app: Flask) -> None:
    assert offline_app.test_client().get("/api/me").status_code == 401


@pytest.mark.db
def test_me_shows_the_logged_in_user(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user("Alice")
    login("alice", PASSWORD)

    response = client.get("/api/me")

    assert response.status_code == 200
    # The stored spelling, not the one typed at login
    assert response.get_json() == {"username": "Alice", "roles": [], "accounts": []}


@pytest.mark.db
def test_me_shows_the_roles(
    app: Flask, datastore: SQLAlchemySessionUserDatastore, add_user: AddUser, login: Login, client: FlaskClient
) -> None:
    add_user()
    with app.app_context():
        user = datastore.find_user(username="alice")
        assert user is not None
        datastore.add_role_to_user(user, RoleName.ADMIN)
        datastore.commit()
    login("alice", PASSWORD)

    assert client.get("/api/me").get_json() == {"username": "alice", "roles": ["admin"], "accounts": []}


# ---------- Linked player accounts (/api/me/accounts) ----------

ACCOUNTS_URL: Final = "/api/me/accounts"


def _add_accounts(connection: Connection, count: int = 2) -> list[int]:
    """Player accounts written through the test's connection, so the app sees them. Returns their ids."""
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        accounts = [
            PlayerAccount(
                platform=Platform.STEAM,
                external_id=f"7656119800000000{number}",
                name=f"Player {number}",
                display_name=f"player_{number}",
                is_public=True,
                avatar_url=None,
            )
            for number in range(1, count + 1)
        ]
        session.add_all(accounts)
        session.commit()
        return [account.id for account in accounts]


def _headers(client: FlaskClient) -> dict[str, str]:
    return {"X-XSRF-Token": csrf_token(client)}


def _link(client: FlaskClient, account_id: object) -> TestResponse:
    return client.post(ACCOUNTS_URL, json={"account_id": account_id}, headers=_headers(client))


def _main_ids(answer: list[dict[str, object]]) -> list[object]:
    return [account["account_id"] for account in answer if account["is_main"]]


@pytest.fixture
def logged_in(add_user: AddUser, login: Login) -> None:
    add_user()
    login("alice", PASSWORD)


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", ACCOUNTS_URL), ("patch", f"{ACCOUNTS_URL}/1"), ("delete", f"{ACCOUNTS_URL}/1")],
)
def test_linking_needs_a_login(offline_app: Flask, method: str, path: str) -> None:
    assert offline_app.test_client().open(path, method=method).status_code == 401


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_link_answers_with_the_linked_accounts(client: FlaskClient, connection: Connection) -> None:
    first, second = _add_accounts(connection)

    created = _link(client, first)
    assert created.status_code == 201
    assert created.get_json() == [
        {
            "account_id": first,
            "platform": "steam",
            "external_id": "76561198000000001",
            "name": "Player 1",
            "display_name": "player_1",
            "avatar_url": None,
            "is_main": True,
            "visibility": "unknown",
        }
    ]

    # The first one stays the main account
    assert _main_ids(_link(client, second).get_json()) == [first]
    # Linking again is no error and changes nothing
    again = _link(client, second)
    assert again.status_code == 200
    assert [account["account_id"] for account in again.get_json()] == [first, second]
    assert client.get("/api/me").get_json()["accounts"] == again.get_json()


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_set_main_and_unlink(client: FlaskClient, connection: Connection) -> None:
    first, second = _add_accounts(connection)
    _link(client, first)
    _link(client, second)

    response = client.patch(f"{ACCOUNTS_URL}/{second}", json={"is_main": True}, headers=_headers(client))
    assert response.status_code == 200
    assert _main_ids(response.get_json()) == [second]

    # Unlinking the main account makes no other one the main account (decided 2026-11-27)
    response = client.delete(f"{ACCOUNTS_URL}/{second}", headers=_headers(client))
    assert response.status_code == 200
    assert [(account["account_id"], account["is_main"]) for account in response.get_json()] == [(first, False)]

    response = client.patch(f"{ACCOUNTS_URL}/{first}", json={"is_main": False}, headers=_headers(client))
    assert response.status_code == 200
    assert _main_ids(response.get_json()) == []


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_writing_needs_the_csrf_token(client: FlaskClient, connection: Connection) -> None:
    [account] = _add_accounts(connection, 1)

    assert client.post(ACCOUNTS_URL, json={"account_id": account}).status_code == 400
    _link(client, account)
    assert client.patch(f"{ACCOUNTS_URL}/{account}", json={"is_main": False}).status_code == 400
    assert client.delete(f"{ACCOUNTS_URL}/{account}").status_code == 400

    assert _main_ids(client.get("/api/me").get_json()["accounts"]) == [account]


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("body", [None, {}, {"account_id": "1"}, {"account_id": True}, {"account_id": 0}, {"account_id": 2**31}, [1]])
def test_link_with_an_invalid_account_id(client: FlaskClient, body: object) -> None:
    response = client.post(ACCOUNTS_URL, json=body, headers=_headers(client))

    assert response.status_code == 400
    assert response.get_json()["response"]["code"] == "invalid_parameter"
    assert response.get_json()["response"]["details"] == {"parameter": "account_id"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_link_an_unknown_account(client: FlaskClient, connection: Connection) -> None:
    [account] = _add_accounts(connection, 1)

    response = _link(client, account + 1)

    assert response.status_code == 404
    assert response.get_json()["response"]["code"] == "not_found"
    assert response.get_json()["response"]["details"] == {"parameter": "account_id"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("body", [None, {}, {"is_main": 1}, {"is_main": "true"}])
def test_set_main_with_an_invalid_value(client: FlaskClient, connection: Connection, body: object) -> None:
    [account] = _add_accounts(connection, 1)
    _link(client, account)

    response = client.patch(f"{ACCOUNTS_URL}/{account}", json=body, headers=_headers(client))

    assert response.status_code == 400
    assert response.get_json()["response"]["details"] == {"parameter": "is_main"}


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("method", ["patch", "delete"])
def test_an_unlinked_account_answers_404(client: FlaskClient, connection: Connection, method: str) -> None:
    [account] = _add_accounts(connection, 1)

    for account_id in (account, 2**31):
        response = client.open(f"{ACCOUNTS_URL}/{account_id}", method=method, json={"is_main": True}, headers=_headers(client))
        assert response.status_code == 404
        assert response.get_json()["response"]["code"] == "not_found"


@pytest.mark.db
def test_links_belong_to_their_web_user(app: Flask, add_user: AddUser, login: Login, client: FlaskClient, connection: Connection) -> None:
    """Both may link the same account; neither sees nor changes the other's links."""
    [account] = _add_accounts(connection, 1)
    add_user("alice")
    # At least 4 characters: Flask-Security checks the username rules at login too
    add_user("carol")
    other = app.test_client()
    assert other.post(LOGIN_URL, json={"username": "carol", "password": PASSWORD}, headers=_headers(other)).status_code == 200
    login("alice", PASSWORD)

    _link(client, account)
    assert other.get("/api/me").get_json()["accounts"] == []
    assert other.delete(f"{ACCOUNTS_URL}/{account}", headers=_headers(other)).status_code == 404

    assert _main_ids(_link(other, account).get_json()) == [account]
    assert _main_ids(client.get("/api/me").get_json()["accounts"]) == [account]


# ---------- Flask-Security's change username and change password ----------


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_change_username(client: FlaskClient, add_user: AddUser) -> None:
    add_user("carol")

    # Taken in another spelling: names are unique regardless of upper and lower case
    taken = client.post(CHANGE_USERNAME_URL, json={"username": "CAROL"}, headers=_headers(client))
    assert taken.status_code == 400
    assert list(taken.get_json()["response"]["field_errors"]) == ["username"]

    changed = client.post(CHANGE_USERNAME_URL, json={"username": "Alice2"}, headers=_headers(client))
    assert changed.status_code == 200
    # Still logged in, under the new name
    assert client.get("/api/me").get_json()["username"] == "Alice2"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_a_name_taken_meanwhile_gives_409(
    client: FlaskClient,
    add_user: AddUser,
    datastore: SQLAlchemySessionUserDatastore,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    add_user("carol")
    find_user = datastore.find_user

    def not_finding_names(case_insensitive: bool = False, **kwargs: Any) -> object:
        # As if carol took the name after Flask-Security checked that it is free
        return None if "username" in kwargs else find_user(case_insensitive, **kwargs)

    monkeypatch.setattr(datastore, "find_user", not_finding_names)

    response = client.post(CHANGE_USERNAME_URL, json={"username": "CAROL"}, headers=_headers(client))

    assert response.status_code == 409
    assert response.get_json()["response"]["code"] == "name_taken"
    assert "carol" not in caplog.text.lower()
    monkeypatch.undo()
    assert client.get("/api/me").get_json()["username"] == "alice"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
@pytest.mark.parametrize("username", ["abc", "a" * 33, "with space", "émoji🙂", "_alice2", "Дмитрий"])
def test_change_username_checks_the_name(client: FlaskClient, username: str) -> None:
    response = client.post(CHANGE_USERNAME_URL, json={"username": username}, headers=_headers(client))

    assert response.status_code == 400
    assert list(response.get_json()["response"]["field_errors"]) == ["username"]
    assert client.get("/api/me").get_json()["username"] == "alice"


@pytest.mark.db
@pytest.mark.usefixtures("logged_in")
def test_change_password_keeps_the_session(client: FlaskClient, login: Login) -> None:
    new_password = "another horse battery staple"
    body = {"password": "wrong" * 4, "new_password": new_password, "new_password_confirm": new_password}

    wrong = client.post(CHANGE_PASSWORD_URL, json=body, headers=_headers(client))
    assert wrong.status_code == 400
    assert list(wrong.get_json()["response"]["field_errors"]) == ["password"]

    changed = client.post(CHANGE_PASSWORD_URL, json={**body, "password": PASSWORD}, headers=_headers(client))
    assert changed.status_code == 200
    assert client.get("/api/me").status_code == 200
    # The new password works for the next login
    logout(client)
    assert login("alice", new_password).status_code == 200
