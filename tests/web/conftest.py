"""Fixtures for the web app: an app on the test database and helpers to add users and log in."""

from collections.abc import Iterator
from typing import Final, Protocol

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore, hash_password
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import sessionmaker
from werkzeug.test import TestResponse

from achievements_analyser.settings import WebSettings
from achievements_analyser.web.app import create_app
from achievements_analyser.web.security import AUTH_URL_PREFIX

# Plain HTTP in tests, so the cookies must work without Secure
TEST_SETTINGS: Final = WebSettings(secret_key="k" * 32, password_salt="s" * 32, secure_cookies=False)
LOGIN_URL: Final = f"{AUTH_URL_PREFIX}/login"
PASSWORD: Final = "correct horse battery staple"


class AddUser(Protocol):
    def __call__(self, username: str = "georg", password: str = PASSWORD, active: bool = True) -> None: ...


class Login(Protocol):
    def __call__(self, username: str, password: str, **extra: object) -> TestResponse: ...


@pytest.fixture
def offline_app() -> Flask:
    """An app without a database, for everything that never touches it."""
    return create_app(TEST_SETTINGS, sessionmaker())


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Like the session fixture in tests/conftest.py: everything a test writes is rolled back afterwards."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def app(connection: Connection) -> Flask:
    # A commit by the app only releases a savepoint, the outer transaction stays open
    return create_app(TEST_SETTINGS, sessionmaker(bind=connection, join_transaction_mode="create_savepoint"))


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def datastore(app: Flask) -> SQLAlchemySessionUserDatastore:
    return app.extensions["security"].datastore


@pytest.fixture
def add_user(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> AddUser:
    def _add(username: str = "georg", password: str = PASSWORD, active: bool = True) -> None:
        with app.app_context():
            datastore.create_user(username=username, password=hash_password(password), active=active)
            datastore.commit()

    return _add


@pytest.fixture
def login(client: FlaskClient) -> Login:
    """Log in the way the frontend does: fetch the CSRF token first, then send it in the header."""

    def _login(username: str, password: str, **extra: object) -> TestResponse:
        token = client.get(LOGIN_URL).get_json()["response"]["csrf_token"]
        return client.post(LOGIN_URL, json={"username": username, "password": password, **extra}, headers={"X-XSRF-Token": token})

    return _login


