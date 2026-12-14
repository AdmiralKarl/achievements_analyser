"""Login gate, security headers and JSON errors. Tests marked db run against the PostgreSQL test container."""

import re
from typing import Optional

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore
from msgspec.structs import replace
from sqlalchemy import Connection
from sqlalchemy.orm import sessionmaker
from werkzeug.test import TestResponse

from achievements_analyser.database.models.user_models import RoleName
from achievements_analyser.web.app import create_app
from achievements_analyser.web.auth.access import Access, endpoint_access, route_access
from achievements_analyser.web.errors import ApiError, ErrorCode, code_for_status
from achievements_analyser.web.views.admin_queue_views import QueueBackends
from tests.web.web_testing import LOGIN_URL, PASSWORD, TEST_CONFIG, TEST_WEB_ENV, AddUser, Login, csrf_token

WRITING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _assert_error(response: TestResponse, status: int, name: str, code: ErrorCode) -> None:
    """Same shape as Flask-Security's errors, with the generic status name and a machine-readable code."""
    assert response.status_code == status
    assert response.get_json() == {"meta": {"code": status}, "response": {"errors": [name], "code": code, "details": {}}}


@pytest.mark.parametrize("path", ["/api", "/api/me", "/api/does-not-exist", "/api/auth/change", "/api/auth/verify"])
def test_without_login_every_api_path_answers_401(offline_app: Flask, path: str) -> None:
    _assert_error(offline_app.test_client().get(path), 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


def test_without_login_wrong_methods_answer_401_too(offline_app: Flask) -> None:
    """Not 405: that would tell that the path exists."""
    _assert_error(offline_app.test_client().delete("/api/auth/login"), 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


def test_logout_needs_a_login(offline_app: Flask) -> None:
    _assert_error(offline_app.test_client().post("/api/auth/logout"), 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


def test_security_headers_are_on_every_response(offline_app: Flask) -> None:
    client = offline_app.test_client()

    for response in (client.get("/api/auth/login"), client.get("/api/me")):
        assert response.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "same-origin"
        assert response.headers["Cache-Control"] == "no-store"
        # Plain HTTP in the test settings: no HSTS
        assert "Strict-Transport-Security" not in response.headers


def test_hsts_only_with_secure_cookies(queue_backends: QueueBackends) -> None:
    web_env = replace(TEST_WEB_ENV, secure_cookies=True)
    response = create_app(web_env, sessionmaker(), TEST_CONFIG, queue_backends).test_client().get("/api/auth/login")

    assert response.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"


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

    _assert_error(response, 401, "Unauthorized", ErrorCode.UNAUTHORIZED)


@pytest.mark.db
def test_logged_in_unknown_path_answers_404_as_json(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("alice", PASSWORD)

    _assert_error(client.get("/api/does-not-exist"), 404, "Not Found", ErrorCode.NOT_FOUND)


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
        ("queue.overview", Access.QUEUE_MANAGER),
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
        ("queue", (), 403),
        ("queue", (RoleName.QUEUE_MANAGER,), 200),
        ("queue", (RoleName.ADMIN,), 200),
        ("queue", (RoleName.USER_MANAGER,), 403),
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
        _assert_error(response, 403, "Forbidden", ErrorCode.FORBIDDEN)


@pytest.mark.db
def test_internal_error_reveals_nothing(app: Flask, add_user: AddUser, login: Login, client: FlaskClient) -> None:
    def broken() -> str:
        raise RuntimeError("secret detail")

    app.add_url_rule("/api/broken", view_func=broken)
    # Like production: no exception propagation into the test, the error handler answers
    app.config["PROPAGATE_EXCEPTIONS"] = False
    add_user()
    login("alice", PASSWORD)

    response = client.get("/api/broken")

    _assert_error(response, 500, "Internal Server Error", ErrorCode.INTERNAL_ERROR)
    assert b"secret detail" not in response.data


def test_api_error_of_a_view_keeps_its_code_and_details(offline_app: Flask) -> None:
    """What a view raises for an expected error, e.g. an unknown ?lang= value."""
    with offline_app.test_request_context():
        error = ApiError(400, ErrorCode.INVALID_PARAMETER, {"parameter": "lang"})
        response = offline_app.make_response(offline_app.handle_user_exception(error))

    assert response.status_code == 400
    assert response.get_json() == {
        "meta": {"code": 400},
        "response": {"errors": ["Bad Request"], "code": "invalid_parameter", "details": {"parameter": "lang"}},
    }


@pytest.mark.parametrize(
    ("status", "code"),
    [(400, ErrorCode.BAD_REQUEST), (405, ErrorCode.BAD_REQUEST), (403, ErrorCode.FORBIDDEN), (502, ErrorCode.INTERNAL_ERROR)],
)
def test_every_status_gets_a_general_code(status: int, code: ErrorCode) -> None:
    assert code_for_status(status) is code
