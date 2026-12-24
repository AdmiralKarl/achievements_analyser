"""Login gate, CSRF check and access by role. Tests marked db run against the PostgreSQL test container."""

import re
from typing import Optional

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore
from msgspec.structs import replace
from sqlalchemy import Connection
from sqlalchemy.orm import sessionmaker

from achievements_analyser.core.user_enums import RoleName
from achievements_analyser.web.app import create_app
from achievements_analyser.web.auth.access import Access, endpoint_access, route_access
from achievements_analyser.web.errors import ErrorCode
from achievements_analyser.web.views.admin_queue_views import QueueBackends
from tests.settings_testing import TEST_CONFIG, TEST_WEB_ENV
from tests.web.web_testing import LOGIN_URL, PASSWORD, AddUser, Login, assert_error, csrf_token

WRITING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@pytest.mark.parametrize("path", ["/api", "/api/me", "/api/does-not-exist", "/api/auth/change", "/api/auth/verify"])
def test_without_login_every_api_path_answers_401(offline_app: Flask, path: str) -> None:
    assert_error(offline_app.test_client().get(path), 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


def test_without_login_wrong_methods_answer_401_too(offline_app: Flask) -> None:
    """Not 405: that would tell that the path exists."""
    assert_error(offline_app.test_client().delete("/api/auth/login"), 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


def test_logout_needs_a_login(offline_app: Flask) -> None:
    assert_error(offline_app.test_client().post("/api/auth/logout"), 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


@pytest.mark.db
def test_login_over_https(connection: Connection, add_user: AddUser, queue_backends: QueueBackends) -> None:
    """Over HTTPS the CSRF check also wants a referrer, and our own header decides whether the browser sends one."""
    add_user()
    https_app = create_app(
        replace(TEST_WEB_ENV, secure_cookies=True),
        sessionmaker(bind=connection, join_transaction_mode="create_savepoint"),
        TEST_CONFIG,
        queue_backends,
    )
    client, site = https_app.test_client(), "https://localhost"
    login_page = client.get(LOGIN_URL, base_url=site)
    headers = {"X-XSRF-Token": login_page.get_json()["response"]["csrf_token"]}
    if login_page.headers["Referrer-Policy"] != "no-referrer":
        headers["Referer"] = f"{site}/login"

    response = client.post(LOGIN_URL, json={"username": "alice", "password": PASSWORD}, headers=headers, base_url=site)

    assert response.status_code == 200
    assert client.get("/api/me", base_url=site).status_code == 200


def test_over_https_requests_from_other_sites_are_rejected(offline_app: Flask) -> None:
    client, site = offline_app.test_client(), "https://localhost"
    token = client.get(LOGIN_URL, base_url=site).get_json()["response"]["csrf_token"]

    response = client.post(LOGIN_URL, json={}, headers={"X-XSRF-Token": token, "Referer": "https://evil.example/"}, base_url=site)

    assert response.status_code == 400
    assert "referrer" in response.get_json()["response"]["errors"][0]


@pytest.mark.db
def test_auth_token_is_not_accepted(app: Flask, add_user: AddUser, datastore: SQLAlchemySessionUserDatastore) -> None:
    """Flask-Security would log a user in from a valid token in the header; only sessions count."""
    add_user()
    with app.test_request_context():
        user = datastore.find_user(username="alice")
        assert user is not None
        token = user.get_auth_token()

    response = app.test_client().get("/api/auth/change", headers={"Authentication-Token": token})

    assert_error(response, 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


@pytest.mark.db
def test_every_writing_route_needs_the_csrf_token(app: Flask, add_user: AddUser, login: Login, client: FlaskClient) -> None:
    """Checked before the view runs, so any id in the path will do. The login checks its own token (test_app.py)."""
    add_user(roles=[RoleName.ADMIN])  # passes every role check, so each route gets to the token check
    login("alice", PASSWORD)
    writing = [route for route in route_access(app) if route.method in WRITING_METHODS and route.access is not Access.PUBLIC]
    assert writing

    for route in writing:
        path = re.sub(r"<[^>]+>", "1", route.rule)
        response = client.open(path, method=route.method, json={})
        assert response.status_code == 400, f"{route.method} {route.rule}"
        assert response.get_json()["response"]["code"] == ErrorCode.BAD_REQUEST

    # Still logged in: logout was refused too
    assert client.get("/api/me").status_code == 200


@pytest.mark.db
def test_csrf_token_is_checked_without_any_decorator(app: Flask, add_user: AddUser, login: Login, client: FlaskClient) -> None:
    """A new writing endpoint is protected even if it forgets @auth_required."""
    app.add_url_rule("/api/plain", view_func=lambda: {"done": True}, methods=["POST"])
    add_user()
    login("alice", PASSWORD)

    assert client.post("/api/plain").status_code == 400
    assert client.post("/api/plain", headers={"X-XSRF-Token": csrf_token(client)}).get_json() == {"done": True}


@pytest.mark.parametrize(
    ("endpoint", "access"),
    [
        ("security.login", Access.PUBLIC),
        ("groups.create", Access.USER),
        (None, Access.USER),
        ("admin_users.users", Access.USER_MANAGER),
        ("admin_queue.overview", Access.QUEUE_MANAGER),
    ],
)
def test_access_of_an_endpoint(endpoint: Optional[str], access: Access) -> None:
    assert endpoint_access(endpoint) is access


@pytest.mark.parametrize(
    ("roles", "allowed"), [((), False), (("user_manager",), True), (("admin",), True), (("other",), False)]
)
def test_user_manager_endpoints_also_let_admins_in(roles: tuple[str, ...], allowed: bool) -> None:
    assert Access.USER_MANAGER.allows(roles) is allowed
    assert Access.USER.allows(roles)


@pytest.mark.parametrize(
    ("roles", "allowed"),
    [((), False), (("queue_manager",), True), (("admin",), True), (("user_manager",), False)],
)
def test_queue_manager_endpoints_also_let_admins_in(roles: tuple[str, ...], allowed: bool) -> None:
    assert Access.QUEUE_MANAGER.allows(roles) is allowed


@pytest.mark.db
@pytest.mark.parametrize(
    ("blueprint", "roles", "status"),
    [
        ("admin_users", (), 403),
        ("admin_users", (RoleName.USER_MANAGER,), 200),
        ("admin_users", (RoleName.ADMIN,), 200),
        ("admin_users", (RoleName.QUEUE_MANAGER,), 403),
        ("admin_queue", (), 403),
        ("admin_queue", (RoleName.QUEUE_MANAGER,), 200),
        ("admin_queue", (RoleName.ADMIN,), 200),
        ("admin_queue", (RoleName.USER_MANAGER,), 403),
        ("admin_available_since", (), 403),
        ("admin_available_since", (RoleName.QUEUE_MANAGER,), 200),
    ],
)
def test_role_is_checked_for_the_whole_blueprint(
    app: Flask,
    add_user: AddUser,
    login: Login,
    client: FlaskClient,
    blueprint: str,
    roles: tuple[RoleName, ...],
    status: int,
) -> None:
    """The view itself checks nothing: the login gate finds the role by the blueprint of the endpoint."""
    app.add_url_rule(f"/api/probe/{blueprint}", endpoint=f"{blueprint}.probe", view_func=lambda: {"done": True})
    add_user(roles=roles)
    login("alice", PASSWORD)

    response = client.get(f"/api/probe/{blueprint}")

    assert response.status_code == status
    if status == 403:
        assert_error(response, 403, "Forbidden", ErrorCode.FORBIDDEN)






