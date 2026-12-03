"""The app factory and the Flask-Security setup. Tests marked db run against the PostgreSQL test container."""

import pytest
from flask import Flask
from flask.testing import FlaskClient
from werkzeug.test import TestResponse

from tests.web.web_testing import LOGIN_URL, PASSWORD, AddUser, Login, csrf_token, logout


def _set_cookies(response: TestResponse) -> dict[str, str]:
    """Cookie name → the whole Set-Cookie header, to check its attributes."""
    return {header.split("=", 1)[0]: header for header in response.headers.getlist("Set-Cookie")}


def test_only_the_expected_endpoints_exist(offline_app: Flask) -> None:
    """No static routes of Flask's own, no registration, no password reset."""
    rules = {rule.rule for rule in offline_app.url_map.iter_rules()}

    api = {
        "/api/auth/login",
        "/api/auth/logout",
        "/api/auth/change",
        "/api/auth/change-username",
        "/api/auth/verify",
        "/api/me",
        "/api/me/accounts",
        "/api/me/accounts/<int:account_id>",
        "/api/stats/overview",
        "/api/stats/achievements/global-percentage-distribution",
        "/api/stats/games/global-percentage-summary",
        "/api/stats/achievements/missed",
        "/api/stats/achievements/rarest",
        "/api/stats/accounts/progress",
        "/api/stats/accounts/rare-unlocks",
        "/api/stats/unlocks/recent",
        "/api/stats/unlocks/summary",
        "/api/accounts",
        "/api/accounts/<int:account_id>",
        "/api/accounts/<int:account_id>/stats/overview",
        "/api/accounts/<int:account_id>/games",
        "/api/accounts/<int:account_id>/stats/achievements/open",
        "/api/accounts/<int:account_id>/stats/achievements/rarest",
        "/api/accounts/<int:account_id>/stats/achievements/global-percentage-distribution",
        "/api/accounts/<int:account_id>/stats/unlocks/recent",
        "/api/accounts/<int:account_id>/stats/unlocks/per-day",
        "/api/accounts/<int:account_id>/stats/unlocks/undated",
        "/api/games",
        "/api/games/<int:app_id>",
        "/api/games/<int:app_id>/achievements",
        "/api/games/<int:app_id>/accounts",
        "/api/games/<int:app_id>/achievements/<path:api_name>/accounts",
        "/api/groups",
        "/api/groups/<int:group_id>",
        "/api/groups/<int:group_id>/stats/overview",
        "/api/groups/<int:group_id>/games",
        "/api/groups/compare",
        "/api/groups/compare/stats/overview",
        "/api/groups/compare/games",
    }
    frontend = {"/", "/<path:path>", "/assets/<path:filename>"}
    assert rules == api | frontend


def test_login_page_answers_with_json_and_a_csrf_token(offline_app: Flask) -> None:
    response = offline_app.test_client().get(LOGIN_URL, headers={"Accept": "text/html"})

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json()["response"]["identity_attributes"] == ["username"]
    assert "XSRF-TOKEN" in _set_cookies(response)


def test_login_without_csrf_token_is_rejected(offline_app: Flask) -> None:
    response = offline_app.test_client().post(LOGIN_URL, json={"username": "alice", "password": PASSWORD})

    assert response.status_code == 400


@pytest.mark.parametrize(("size", "status"), [(64 * 1024, 400), (64 * 1024 + 1, 413)])
def test_large_bodies_are_rejected_even_at_the_login(offline_app: Flask, size: int, status: int) -> None:
    client = offline_app.test_client()
    body = b'{"username": "", "password": ""}'.ljust(size)

    response = client.post(LOGIN_URL, data=body, content_type="application/json", headers={"X-XSRF-Token": csrf_token(client)})

    assert response.status_code == status


def test_auth_tokens_are_switched_off(offline_app: Flask) -> None:
    assert offline_app.config["SECURITY_API_ENABLED_METHODS"] == ["session"]
    assert offline_app.config["SECURITY_RETURN_GENERIC_RESPONSES"] is True


@pytest.mark.db
def test_login_with_username_sets_a_strict_http_only_session_cookie(add_user: AddUser, login: Login) -> None:
    add_user()

    response = login("alice", PASSWORD)

    assert response.status_code == 200
    session_cookie = _set_cookies(response)["session"]
    assert "HttpOnly" in session_cookie
    assert "SameSite=Strict" in session_cookie


@pytest.mark.db
def test_username_is_case_insensitive(add_user: AddUser, login: Login) -> None:
    add_user("Alice")

    assert login("alice", PASSWORD).status_code == 200


@pytest.mark.db
def test_remember_me_is_ignored(add_user: AddUser, login: Login) -> None:
    add_user()

    response = login("alice", PASSWORD, remember=True)

    assert response.status_code == 200
    assert "remember_token" not in _set_cookies(response)


@pytest.mark.db
def test_failed_logins_all_get_the_same_answer(add_user: AddUser, login: Login) -> None:
    """Wrong password, unknown user and deactivated user must not be told apart."""
    add_user()
    add_user("erin", active=False)

    answers = [
        login("alice", "wrong password, long enough"),
        login("nobody", PASSWORD),
        login("erin", PASSWORD),
    ]

    assert {response.status_code for response in answers} == {400}
    assert len({str(response.get_json()["response"]) for response in answers}) == 1


@pytest.mark.db
def test_logout_ends_the_session(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("alice", PASSWORD)

    assert logout(client).status_code == 200
    # Logged out: the change-password endpoint needs a login again
    assert client.get("/api/auth/change").status_code == 401
