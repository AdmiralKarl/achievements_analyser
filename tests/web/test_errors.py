"""The JSON error answers. Tests marked db run against the PostgreSQL test container."""

import pytest
from flask import Flask
from flask.testing import FlaskClient

from achievements_analyser.web.errors import ApiError, ErrorCode, code_for_status
from tests.web.web_testing import PASSWORD, AddUser, Login, assert_error


@pytest.mark.db
def test_logged_in_unknown_path_answers_404_as_json(add_user: AddUser, login: Login, client: FlaskClient) -> None:
    add_user()
    login("alice", PASSWORD)

    assert_error(client.get("/api/does-not-exist"), 404, "Not Found", ErrorCode.NOT_FOUND)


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

    assert_error(response, 500, "Internal Server Error", ErrorCode.INTERNAL_ERROR)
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
