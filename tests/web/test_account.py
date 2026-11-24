"""GET /api/me. Tests marked db run against the PostgreSQL test container."""

import pytest
from flask import Flask
from flask.testing import FlaskClient
from flask_security import SQLAlchemySessionUserDatastore

from achievements_analyser.database.user_models import RoleName
from tests.web.web_testing import PASSWORD, AddUser, Login


def test_me_needs_a_login(offline_app: Flask) -> None:
    assert offline_app.test_client().get("/api/me").status_code == 401


@pytest.mark.db
def test_me_shows_the_logged_in_user(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user("Georg")
    login("georg", PASSWORD)

    response = client.get("/api/me")

    assert response.status_code == 200
    # The stored spelling, not the one typed at login
    assert response.get_json() == {"username": "Georg", "roles": []}


@pytest.mark.db
def test_me_shows_the_roles(
    app: Flask, datastore: SQLAlchemySessionUserDatastore, add_user: AddUser, login: Login, client: FlaskClient
) -> None:
    add_user()
    with app.app_context():
        user = datastore.find_user(username="georg")
        assert user is not None
        datastore.add_role_to_user(user, RoleName.ADMIN)
        datastore.commit()
    login("georg", PASSWORD)

    assert client.get("/api/me").get_json() == {"username": "georg", "roles": ["admin"]}
