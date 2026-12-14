"""Fixtures for the web app: an app on the test database and helpers to add users and log in."""

from collections.abc import Iterator, Sequence

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore, hash_password
from sqlalchemy import Connection, Engine
from sqlalchemy.orm import sessionmaker
from werkzeug.test import TestResponse

from achievements_analyser.web.app import create_app
from achievements_analyser.web.views.admin_queue_views import QueueBackends
from tests.fakes import FakeQueueControl, FakeRateLimitMonitor
from tests.settings_testing import TEST_CONFIG, TEST_WEB_ENV
from tests.web.web_testing import LOGIN_URL, PASSWORD, AddUser, Login, csrf_token


@pytest.fixture
def queue_control() -> FakeQueueControl:
    return FakeQueueControl()


@pytest.fixture
def rate_limits() -> FakeRateLimitMonitor:
    return FakeRateLimitMonitor()


@pytest.fixture
def queue_backends(queue_control: FakeQueueControl, rate_limits: FakeRateLimitMonitor) -> QueueBackends:
    """A test changes what the queue answers through queue_control and rate_limits."""
    return QueueBackends(queue_control, rate_limits)


@pytest.fixture
def offline_app(queue_backends: QueueBackends) -> Flask:
    """An app without a database, for everything that never touches it."""
    return create_app(TEST_WEB_ENV, sessionmaker(), TEST_CONFIG, queue_backends)


@pytest.fixture
def connection(engine: Engine) -> Iterator[Connection]:
    """Like the session fixture in tests/conftest.py: everything a test writes is rolled back afterwards."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def app(connection: Connection, queue_backends: QueueBackends) -> Flask:
    # A commit by the app only releases a savepoint, the outer transaction stays open
    return create_app(
        TEST_WEB_ENV, sessionmaker(bind=connection, join_transaction_mode="create_savepoint"), TEST_CONFIG, queue_backends
    )


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def datastore(app: Flask) -> SQLAlchemySessionUserDatastore:
    return app.extensions["security"].datastore


@pytest.fixture
def add_user(app: Flask, datastore: SQLAlchemySessionUserDatastore) -> AddUser:
    def _add(username: str = "alice", password: str = PASSWORD, active: bool = True, roles: Sequence[str] = ()) -> None:
        with app.app_context():
            datastore.create_user(username=username, password=hash_password(password), active=active, roles=list(roles))
            datastore.commit()

    return _add


@pytest.fixture
def login(client: FlaskClient) -> Login:
    """Log in the way the frontend does: fetch the CSRF token first, then send it in the header."""

    def _login(username: str, password: str, **extra: object) -> TestResponse:
        json = {"username": username, "password": password, **extra}
        return client.post(LOGIN_URL, json=json, headers={"X-XSRF-Token": csrf_token(client)})

    return _login


