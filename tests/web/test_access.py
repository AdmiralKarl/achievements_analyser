"""Login gate, security headers and JSON errors. Tests marked db run against the PostgreSQL test container."""

from collections.abc import Callable

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore
from sqlalchemy.orm import sessionmaker
from werkzeug.test import TestResponse

from achievements_analyser.settings import WebSettings
from achievements_analyser.web.app import create_app

PASSWORD = "correct horse battery staple"

type AddUser = Callable[..., None]
type Login = Callable[..., TestResponse]


def _assert_error(response: TestResponse, code: int, name: str) -> None:
    """Same shape as Flask-Security's errors, with nothing but the generic status name."""
    assert response.status_code == code
    assert response.get_json() == {"meta": {"code": code}, "response": {"errors": [name]}}


@pytest.mark.parametrize("path", ["/", "/api/me", "/api/does-not-exist", "/api/auth/change", "/api/auth/verify"])
def test_without_login_every_path_answers_401(offline_app: Flask, path: str) -> None:
    _assert_error(offline_app.test_client().get(path), 401, "Unauthorized")


def test_without_login_wrong_methods_answer_401_too(offline_app: Flask) -> None:
    """Not 405: that would tell that the path exists."""
    _assert_error(offline_app.test_client().delete("/api/auth/login"), 401, "Unauthorized")


def test_logout_needs_a_login(offline_app: Flask) -> None:
    _assert_error(offline_app.test_client().post("/api/auth/logout"), 401, "Unauthorized")


def test_security_headers_are_on_every_response(offline_app: Flask) -> None:
    client = offline_app.test_client()

    for response in (client.get("/api/auth/login"), client.get("/api/me")):
        assert response.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "no-referrer"
        assert response.headers["Cache-Control"] == "no-store"
        # Plain HTTP in the test settings: no HSTS
        assert "Strict-Transport-Security" not in response.headers


def test_hsts_only_with_secure_cookies() -> None:
    settings = WebSettings(secret_key="k" * 32, password_salt="s" * 32, secure_cookies=True)
    response = create_app(settings, sessionmaker()).test_client().get("/api/auth/login")

    assert response.headers["Strict-Transport-Security"] == "max-age=31536000; includeSubDomains"


@pytest.mark.db
def test_auth_token_is_not_accepted(app: Flask, add_user: AddUser, datastore: SQLAlchemySessionUserDatastore) -> None:
    """Flask-Security would log a user in from a valid token in the header; only sessions count."""
    add_user()
    with app.test_request_context():
        user = datastore.find_user(username="georg")
        assert user is not None
        token = user.get_auth_token()

    response = app.test_client().get("/api/auth/change", headers={"Authentication-Token": token})

    _assert_error(response, 401, "Unauthorized")


@pytest.mark.db
def test_logged_in_unknown_path_answers_404_as_json(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("georg", PASSWORD)

    _assert_error(client.get("/api/does-not-exist"), 404, "Not Found")


@pytest.mark.db
def test_internal_error_reveals_nothing(app: Flask, add_user: AddUser, login: Login, client: FlaskClient) -> None:
    def broken() -> str:
        raise RuntimeError("secret detail")

    app.add_url_rule("/api/broken", view_func=broken)
    # Like production: no exception propagation into the test, the error handler answers
    app.config["PROPAGATE_EXCEPTIONS"] = False
    add_user()
    login("georg", PASSWORD)

    response = client.get("/api/broken")

    _assert_error(response, 500, "Internal Server Error")
    assert b"secret detail" not in response.data
