"""The security headers on every response."""

from flask import Flask
from msgspec.structs import replace
from sqlalchemy.orm import sessionmaker

from achievements_analyser.web.app import create_app
from achievements_analyser.web.views.admin_queue_views import QueueBackends
from tests.settings_testing import TEST_CONFIG, TEST_WEB_ENV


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
